"""PostgreSQL backend for the existing single-household Budget Buddy app."""
import os
from pathlib import Path
from contextlib import contextmanager
import psycopg
from psycopg.rows import dict_row
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent / ".env", override=False, interpolate=False)

@contextmanager
def connect(*, env=None):
    settings = os.environ if env is None else env
    kwargs = dict(
        host=settings["DB_HOST"], port=settings.get("DB_PORT", "5432"),
        dbname=settings.get("DB_NAME", "postgres"), user=settings["DB_USER"],
        password=settings["DB_PASSWORD"],
        sslmode=settings.get("DB_SSLMODE", "require"), connect_timeout=15,
        row_factory=dict_row,
    )
    if kwargs["sslmode"] not in ("require", "verify-ca", "verify-full"):
        raise ValueError("Encrypted PostgreSQL connection required")
    if settings.get("DB_SSLROOTCERT"):
        kwargs["sslrootcert"] = settings["DB_SSLROOTCERT"]
    with psycopg.connect(**kwargs) as conn:
        conn.execute("SET TRANSACTION ISOLATION LEVEL READ COMMITTED")
        conn.execute("SET LOCAL search_path TO budget_buddy, pg_catalog")
        conn.execute("SET LOCAL TIME ZONE 'UTC'")
        yield conn


def initialize_database():
    # Schema creation is deliberately restricted to the migration script.
    with connect() as conn:
        for table in ("income", "categories", "transactions"):
            conn.execute(f"SELECT 1 FROM budget_buddy.{table} LIMIT 1")


def get_summary():
    # One SQL statement means all balances come from the same snapshot.
    with connect() as conn:
        row = conn.execute("""
            WITH per_category AS (
                SELECT c.id, c.group_name, c.allocated,
                       COALESCE(SUM(t.amount), 0)::bigint AS used
                FROM categories c LEFT JOIN transactions t ON t.category_id = c.id
                GROUP BY c.id
            )
            SELECT COALESCE((SELECT amount FROM income WHERE id=1), 0) AS income,
                   COALESCE(SUM(allocated),0)::bigint AS total_allocated,
                   COALESCE(SUM(used) FILTER (WHERE group_name='Expense'),0)::bigint AS total_spent,
                   COALESCE(SUM(used) FILTER (WHERE group_name='Investment'),0)::bigint AS total_invested,
                   COALESCE(SUM(allocated-used) FILTER (WHERE group_name='Expense'),0)::bigint AS expense_balance,
                   COALESCE(SUM(allocated-used) FILTER (WHERE group_name='Investment'),0)::bigint AS investment_balance
            FROM per_category
        """).fetchone()
    row["unallocated"] = row["income"] - row["total_allocated"]
    row["remaining_income"] = row["income"] - row["total_spent"] - row["total_invested"]
    return row


# =====================================
# INCOME
# =====================================

def get_income():

    with connect() as conn:
        row = conn.execute(
            "SELECT amount FROM income WHERE id = 1"
        ).fetchone()

        return row["amount"] if row else None


def set_income(amount):

    if amount <= 0:
        raise ValueError("Income must be positive.")

    with connect() as conn:

        conn.execute("SELECT pg_advisory_xact_lock(721947, 1)")

        allocated = conn.execute("""
            SELECT COALESCE(SUM(allocated), 0)::bigint AS total
            FROM categories
        """).fetchone()["total"]

        if amount < allocated:
            raise ValueError(
                "Income cannot be lower than allocated money."
            )

        conn.execute("""
            INSERT INTO income (id, amount)
            VALUES (1, %s)
            ON CONFLICT(id)
            DO UPDATE SET amount = excluded.amount
        """, (amount,))


# =====================================
# BALANCE CALCULATIONS
# =====================================

def get_total_allocated():

    with connect() as conn:

        return conn.execute("""
            SELECT COALESCE(SUM(allocated), 0)::bigint AS total
            FROM categories
        """).fetchone()["total"]


def get_unallocated():

    with connect() as conn:
        return conn.execute("""
            SELECT COALESCE((SELECT amount FROM income WHERE id = 1), 0)
              - COALESCE((SELECT SUM(allocated) FROM categories), 0)::bigint AS balance
        """).fetchone()["balance"]


# =====================================
# CREATE CATEGORY
# =====================================

def create_category(name, group_name, amount):

    name = name.strip()

    if not name:
        raise ValueError("Category name cannot be empty.")

    if amount <= 0:
        raise ValueError("Allocation must be positive.")

    with connect() as conn:

        conn.execute("SELECT pg_advisory_xact_lock(721947, 1)")

        income = conn.execute(
            "SELECT amount FROM income WHERE id = 1"
        ).fetchone()

        allocated = conn.execute("""
            SELECT COALESCE(SUM(allocated), 0)::bigint AS total
            FROM categories
        """).fetchone()["total"]

        if income is None or amount > income["amount"] - allocated:
            raise ValueError(
                "Insufficient unallocated balance."
            )

        conn.execute("""
            INSERT INTO categories
                (name, group_name, allocated)
            VALUES (%s, %s, %s)
        """, (name, group_name, amount))


# =====================================
# GET CATEGORY DETAILS
# =====================================

def get_categories():

    with connect() as conn:

        return conn.execute("""
            SELECT
                c.id,
                c.name,
                c.group_name,
                c.allocated,
                COALESCE(SUM(t.amount), 0)::bigint AS used,
                c.allocated -
                    COALESCE(SUM(t.amount), 0)::bigint AS remaining

            FROM categories c

            LEFT JOIN transactions t
                ON c.id = t.category_id

            GROUP BY c.id

            ORDER BY c.group_name, c.name
        """).fetchall()


def get_category(category_id):

    for category in get_categories():

        if category["id"] == category_id:
            return category

    return None


# =====================================
# MODIFY ALLOCATION
# =====================================

def modify_allocation(category_id, change):

    with connect() as conn:

        conn.execute("SELECT pg_advisory_xact_lock(721947, 1)")

        category = conn.execute("""
            SELECT allocated
            FROM categories
            WHERE id = %s
        """, (category_id,)).fetchone()

        if category is None:
            raise ValueError("Category not found.")

        used = conn.execute("""
            SELECT COALESCE(SUM(amount), 0)::bigint AS total
            FROM transactions
            WHERE category_id = %s
        """, (category_id,)).fetchone()["total"]

        income = conn.execute(
            "SELECT amount FROM income WHERE id = 1"
        ).fetchone()["amount"]

        allocated = conn.execute("""
            SELECT COALESCE(SUM(allocated), 0)::bigint AS total
            FROM categories
        """).fetchone()["total"]

        new_amount = category["allocated"] + change

        if new_amount < used:
            raise ValueError(
                "Allocation cannot be lower than money already used."
            )

        if change > income - allocated:
            raise ValueError(
                "Insufficient unallocated balance."
            )

        conn.execute("""
            UPDATE categories
            SET allocated = %s
            WHERE id = %s
        """, (new_amount, category_id))


# =====================================
# RECORD TRANSACTION
# =====================================

def add_transaction(category_id, amount, description):

    if amount <= 0:
        raise ValueError("Amount must be positive.")

    with connect() as conn:

        conn.execute("SELECT pg_advisory_xact_lock(721947, 1)")

        category = conn.execute("""
            SELECT allocated
            FROM categories
            WHERE id = %s
        """, (category_id,)).fetchone()

        if category is None:
            raise ValueError("Category not found.")

        used = conn.execute("""
            SELECT COALESCE(SUM(amount), 0)::bigint AS total
            FROM transactions
            WHERE category_id = %s
        """, (category_id,)).fetchone()["total"]

        remaining = category["allocated"] - used

        if amount > remaining:
            raise ValueError(
                "Transaction exceeds category limit."
            )

        conn.execute("""
            INSERT INTO transactions
                (category_id, amount, description)
            VALUES (%s, %s, %s)
        """, (category_id, amount, description))


# =====================================
# TRANSACTION HISTORY
# =====================================

def get_transactions():

    with connect() as conn:

        return conn.execute("""
            SELECT
                t.id,
                t.category_id,
                c.name,
                c.group_name,
                t.amount,
                t.description,
                to_char(t.created_at AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS') AS created_at

            FROM transactions t

            JOIN categories c
                ON t.category_id = c.id

            ORDER BY t.id DESC
        """).fetchall()


# =====================================
# GROUP SUMMARY
# =====================================

def get_group_summary(group_name):

    items = [
        category
        for category in get_categories()
        if category["group_name"] == group_name
    ]

    allocated = sum(c["allocated"] for c in items)
    used = sum(c["used"] for c in items)

    return {
        "allocated": allocated,
        "used": used,
        "remaining": allocated - used
    }

def get_transaction(transaction_id):

    with connect() as conn:

        return conn.execute("""
            SELECT
                t.id,
                t.category_id,
                t.amount,
                t.description,
                to_char(t.created_at AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS') AS created_at,
                c.name,
                c.group_name

            FROM transactions t

            JOIN categories c
                ON t.category_id = c.id

            WHERE t.id = %s
        """, (transaction_id,)).fetchone()

def edit_transaction(
    transaction_id,
    new_category_id,
    new_amount,
    new_description
):

    if new_amount <= 0:
        raise ValueError("Amount must be positive.")

    with connect() as conn:

        conn.execute("SELECT pg_advisory_xact_lock(721947, 1)")

        transaction = conn.execute("""
            SELECT *
            FROM transactions
            WHERE id = %s
        """, (transaction_id,)).fetchone()

        if transaction is None:
            raise ValueError("Transaction not found.")

        category = conn.execute("""
            SELECT allocated
            FROM categories
            WHERE id = %s
        """, (new_category_id,)).fetchone()

        if category is None:
            raise ValueError("Category not found.")

        other_transactions = conn.execute("""
            SELECT COALESCE(SUM(amount), 0)::bigint AS total
            FROM transactions
            WHERE category_id = %s
            AND id != %s
        """, (
            new_category_id,
            transaction_id
        )).fetchone()["total"]

        available = (
            category["allocated"] - other_transactions
        )

        if new_amount > available:
            raise ValueError(
                "Updated amount exceeds category limit."
            )

        conn.execute("""
            UPDATE transactions

            SET category_id = %s,
                amount = %s,
                description = %s

            WHERE id = %s
        """, (
            new_category_id,
            new_amount,
            new_description,
            transaction_id
        ))
        
def delete_transaction(transaction_id):

    with connect() as conn:

        conn.execute("SELECT pg_advisory_xact_lock(721947, 1)")

        transaction = conn.execute("""
            SELECT *
            FROM transactions
            WHERE id = %s
        """, (transaction_id,)).fetchone()

        if transaction is None:
            raise ValueError("Transaction not found.")

        conn.execute("""
            DELETE FROM transactions
            WHERE id = %s
        """, (transaction_id,))
        return transaction["amount"]
    
def get_last_transaction():

    with connect() as conn:

        return conn.execute("""
            SELECT
                t.id,
                t.category_id,
                t.amount,
                t.description,
                to_char(t.created_at AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS') AS created_at,
                c.name,
                c.group_name

            FROM transactions t

            JOIN categories c
                ON t.category_id = c.id

            ORDER BY t.id DESC
            LIMIT 1
        """).fetchone()
        
def search_transactions(keyword):

    search = f"%{keyword}%"

    with connect() as conn:

        return conn.execute("""
            SELECT
                t.id,
                t.category_id,
                c.name,
                c.group_name,
                t.amount,
                t.description,
                to_char(t.created_at AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS') AS created_at

            FROM transactions t

            JOIN categories c
                ON t.category_id = c.id

            WHERE c.name ILIKE %s
            OR t.description ILIKE %s

            ORDER BY t.id DESC
        """, (search, search)).fetchall()
        
def add_income(amount):

    if type(amount) is not int or amount <= 0:
        raise ValueError("Income must be positive integer paise.")

    with connect() as conn:

        conn.execute("SELECT pg_advisory_xact_lock(721947, 1)")

        conn.execute("""
            INSERT INTO income (id, amount)
            VALUES (1, %s)

            ON CONFLICT(id)
            DO UPDATE SET
                amount = income.amount + excluded.amount

        """, (amount,))

        new_income = conn.execute("""
            SELECT amount
            FROM income
            WHERE id = 1
        """).fetchone()["amount"]

        return new_income

if __name__ == "__main__":

    initialize_database()

    print("Database created successfully!")
