
import sqlite3
from pathlib import Path
from contextlib import contextmanager

DB_NAME = Path(__file__).resolve().parent / "budget.db"


# =====================================
# DATABASE CONNECTION
# =====================================

@contextmanager
def connect():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")

    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# =====================================
# CREATE TABLES
# =====================================

def initialize_database():

    with connect() as conn:

        conn.executescript("""
            CREATE TABLE IF NOT EXISTS income (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                amount INTEGER NOT NULL CHECK (amount >= 0)
            );

            CREATE TABLE IF NOT EXISTS categories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL COLLATE NOCASE,
                group_name TEXT NOT NULL
                    CHECK (group_name IN ('Investment', 'Expense')),
                allocated INTEGER NOT NULL CHECK (allocated >= 0),
                UNIQUE (name, group_name)
            );

            CREATE TABLE IF NOT EXISTS transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                category_id INTEGER NOT NULL,
                amount INTEGER NOT NULL CHECK (amount > 0),
                description TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (category_id)
                    REFERENCES categories(id)
            );
        """)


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

        conn.execute("BEGIN IMMEDIATE")

        allocated = conn.execute("""
            SELECT COALESCE(SUM(allocated), 0)
            FROM categories
        """).fetchone()[0]

        if amount < allocated:
            raise ValueError(
                "Income cannot be lower than allocated money."
            )

        conn.execute("""
            INSERT INTO income (id, amount)
            VALUES (1, ?)
            ON CONFLICT(id)
            DO UPDATE SET amount = excluded.amount
        """, (amount,))


# =====================================
# BALANCE CALCULATIONS
# =====================================

def get_total_allocated():

    with connect() as conn:

        return conn.execute("""
            SELECT COALESCE(SUM(allocated), 0)
            FROM categories
        """).fetchone()[0]


def get_unallocated():

    return (get_income() or 0) - get_total_allocated()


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

        conn.execute("BEGIN IMMEDIATE")

        income = conn.execute(
            "SELECT amount FROM income WHERE id = 1"
        ).fetchone()

        allocated = conn.execute("""
            SELECT COALESCE(SUM(allocated), 0)
            FROM categories
        """).fetchone()[0]

        if income is None or amount > income[0] - allocated:
            raise ValueError(
                "Insufficient unallocated balance."
            )

        conn.execute("""
            INSERT INTO categories
                (name, group_name, allocated)
            VALUES (?, ?, ?)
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
                COALESCE(SUM(t.amount), 0) AS used,
                c.allocated -
                    COALESCE(SUM(t.amount), 0) AS remaining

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

        conn.execute("BEGIN IMMEDIATE")

        category = conn.execute("""
            SELECT allocated
            FROM categories
            WHERE id = ?
        """, (category_id,)).fetchone()

        if category is None:
            raise ValueError("Category not found.")

        used = conn.execute("""
            SELECT COALESCE(SUM(amount), 0)
            FROM transactions
            WHERE category_id = ?
        """, (category_id,)).fetchone()[0]

        income = conn.execute(
            "SELECT amount FROM income WHERE id = 1"
        ).fetchone()[0]

        allocated = conn.execute("""
            SELECT COALESCE(SUM(allocated), 0)
            FROM categories
        """).fetchone()[0]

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
            SET allocated = ?
            WHERE id = ?
        """, (new_amount, category_id))


# =====================================
# RECORD TRANSACTION
# =====================================

def add_transaction(category_id, amount, description):

    if amount <= 0:
        raise ValueError("Amount must be positive.")

    with connect() as conn:

        conn.execute("BEGIN IMMEDIATE")

        category = conn.execute("""
            SELECT allocated
            FROM categories
            WHERE id = ?
        """, (category_id,)).fetchone()

        if category is None:
            raise ValueError("Category not found.")

        used = conn.execute("""
            SELECT COALESCE(SUM(amount), 0)
            FROM transactions
            WHERE category_id = ?
        """, (category_id,)).fetchone()[0]

        remaining = category["allocated"] - used

        if amount > remaining:
            raise ValueError(
                "Transaction exceeds category limit."
            )

        conn.execute("""
            INSERT INTO transactions
                (category_id, amount, description)
            VALUES (?, ?, ?)
        """, (category_id, amount, description))


# =====================================
# TRANSACTION HISTORY
# =====================================

def get_transactions():

    with connect() as conn:

        return conn.execute("""
            SELECT
                t.id,
                c.name,
                c.group_name,
                t.amount,
                t.description,
                t.created_at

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
                t.created_at,
                c.name,
                c.group_name

            FROM transactions t

            JOIN categories c
                ON t.category_id = c.id

            WHERE t.id = ?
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

        conn.execute("BEGIN IMMEDIATE")

        transaction = conn.execute("""
            SELECT *
            FROM transactions
            WHERE id = ?
        """, (transaction_id,)).fetchone()

        if transaction is None:
            raise ValueError("Transaction not found.")

        category = conn.execute("""
            SELECT allocated
            FROM categories
            WHERE id = ?
        """, (new_category_id,)).fetchone()

        if category is None:
            raise ValueError("Category not found.")

        other_transactions = conn.execute("""
            SELECT COALESCE(SUM(amount), 0)
            FROM transactions
            WHERE category_id = ?
            AND id != ?
        """, (
            new_category_id,
            transaction_id
        )).fetchone()[0]

        available = (
            category["allocated"] - other_transactions
        )

        if new_amount > available:
            raise ValueError(
                "Updated amount exceeds category limit."
            )

        conn.execute("""
            UPDATE transactions

            SET category_id = ?,
                amount = ?,
                description = ?

            WHERE id = ?
        """, (
            new_category_id,
            new_amount,
            new_description,
            transaction_id
        ))
        
def delete_transaction(transaction_id):

    with connect() as conn:

        conn.execute("BEGIN IMMEDIATE")

        transaction = conn.execute("""
            SELECT *
            FROM transactions
            WHERE id = ?
        """, (transaction_id,)).fetchone()

        if transaction is None:
            raise ValueError("Transaction not found.")

        conn.execute("""
            DELETE FROM transactions
            WHERE id = ?
        """, (transaction_id,))
    
def get_last_transaction():

    with connect() as conn:

        return conn.execute("""
            SELECT
                t.id,
                t.category_id,
                t.amount,
                t.description,
                t.created_at,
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
                c.name,
                c.group_name,
                t.amount,
                t.description,
                t.created_at

            FROM transactions t

            JOIN categories c
                ON t.category_id = c.id

            WHERE c.name LIKE ?
            OR t.description LIKE ?

            ORDER BY t.id DESC
        """, (search, search)).fetchall()
        
def add_income(amount):

    if type(amount) is not int or amount <= 0:
        raise ValueError("Income must be positive integer paise.")

    with connect() as conn:

        conn.execute("BEGIN IMMEDIATE")

        conn.execute("""
            INSERT INTO income (id, amount)
            VALUES (1, ?)

            ON CONFLICT(id)
            DO UPDATE SET
                amount = income.amount + excluded.amount

        """, (amount,))

        new_income = conn.execute("""
            SELECT amount
            FROM income
            WHERE id = 1
        """).fetchone()[0]

        return new_income

if __name__ == "__main__":

    initialize_database()

    print("Database created successfully!")
