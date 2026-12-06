
import os
import secrets
import sqlite3

from decimal import Decimal
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Header, Depends
from pydantic import BaseModel, Field

load_dotenv(interpolate=False)

# Keep local SQLite development intact; cloud opts in explicitly.
BACKEND = os.getenv("BUDGET_DB_BACKEND", "sqlite").lower()
if BACKEND == "postgresql":
    import psycopg
    import database_postgres as db
    DatabaseError = psycopg.Error
    IntegrityError = psycopg.IntegrityError
elif BACKEND == "sqlite":
    import database as db
    DatabaseError = sqlite3.Error
    IntegrityError = sqlite3.IntegrityError
else:
    raise RuntimeError("Unknown BUDGET_DB_BACKEND")

API_KEY = os.getenv("BUDGET_API_KEY")

if not API_KEY:
    raise RuntimeError("BUDGET_API_KEY is missing in .env")


db.initialize_database()


# =====================================
# API SECURITY
# =====================================

def verify_api_key(x_api_key: str = Header(default="")):

    if not secrets.compare_digest(
        x_api_key.encode(),
        API_KEY.encode()
    ):
        raise HTTPException(
            status_code=401,
            detail="Invalid API key"
        )


app = FastAPI(
    title="AI Budget Buddy API",
    version="0.1",
    dependencies=[Depends(verify_api_key)],
    telemetry={
        "tracing": False,
        "metrics": False,
        "logs": False,
        "auto_configure": False
    }
)


# =====================================
# HELPER FUNCTIONS
# =====================================

def money(paise):

    return f"₹{Decimal(paise) / 100:,.2f}"


def get_summary():

    if BACKEND == "postgresql":
        return db.get_summary()

    income = db.get_income() or 0

    expense = db.get_group_summary("Expense")
    investment = db.get_group_summary("Investment")

    return {

        "income": income,

        "unallocated": db.get_unallocated(),

        "total_allocated": db.get_total_allocated(),

        "total_spent": expense["used"],

        "total_invested": investment["used"],

        "expense_balance": expense["remaining"],

        "investment_balance": investment["remaining"],

        "remaining_income": (
            income
            - expense["used"]
            - investment["used"]
        )
    }


# =====================================
# REQUEST MODEL
# =====================================

class TransactionRequest(BaseModel):

    category_id: int = Field(gt=0)

    amount: Decimal = Field(
        gt=0,
        max_digits=14,
        decimal_places=2
    )

    description: str = Field(
        default="",
        max_length=500
    )


# =====================================
# 1. HOME ENDPOINT
# =====================================

@app.get("/")
def home():

    return {
        "message": "AI Budget Buddy API is running!"
    }


# =====================================
# 2. GET FINANCIAL SUMMARY
# =====================================

@app.get("/summary")
def summary():

    return get_summary()


# =====================================
# 3. GET ALL CATEGORIES
# =====================================

@app.get("/categories")
def categories():

    return [
        dict(category)
        for category in db.get_categories()
    ]


# =====================================
# 4. GET INDIVIDUAL CATEGORY
# =====================================

@app.get("/categories/{category_id}")
def category_details(category_id: int):

    category = db.get_category(category_id)

    if category is None:

        raise HTTPException(
            status_code=404,
            detail="Category not found"
        )

    return dict(category)


# =====================================
# 5. RECORD EXPENSE OR INVESTMENT
# =====================================

@app.post("/transactions")
def record_transaction(data: TransactionRequest):

    amount_paise = int(data.amount * 100)

    try:

        db.add_transaction(
            data.category_id,
            amount_paise,
            data.description
        )

    except ValueError as error:

        raise HTTPException(
            status_code=400,
            detail=str(error)
        )

    except DatabaseError:

        raise HTTPException(
            status_code=500,
            detail="Database error"
        )

    category = db.get_category(
        data.category_id
    )

    allocated = category["allocated"]
    used = category["used"]

    percentage = (
        used / allocated * 100
        if allocated > 0
        else 0
    )

    alert = None

    is_expense = (
        category["group_name"] == "Expense"
    )

    if is_expense:

        if used >= allocated:

            alert = "Budget fully spent!"

        elif used * 100 >= allocated * 80:

            alert = (
                f"Warning: {percentage:.1f}% "
                "of category budget spent!"
            )

    elif percentage >= 100:

        alert = "Investment target achieved!"

    return {

        "message": (
            "Expense recorded successfully!"
            if is_expense
            else "Investment recorded successfully!"
        ),

        "amount": amount_paise,

        "category": dict(category),

        "percentage": round(percentage, 2),

        "alert": alert,

        "summary": get_summary()
    }


# =====================================
# 6. TRANSACTION HISTORY
# =====================================

@app.get("/transactions")
def transaction_history():

    return [
        dict(transaction)
        for transaction in db.get_transactions()
    ]


# =====================================
# 7. REVERSE TRANSACTION
# =====================================

@app.delete("/transactions/{transaction_id}")
def reverse_transaction(transaction_id: int):

    transaction = db.get_transaction(
        transaction_id
    )

    if transaction is None:

        raise HTTPException(
            status_code=404,
            detail="Transaction not found"
        )

    try:

        restored = db.delete_transaction(transaction_id)
        if BACKEND == "sqlite":
            restored = transaction["amount"]

    except ValueError as error:

        raise HTTPException(
            status_code=400,
            detail=str(error)
        )

    return {

        "message": "Transaction reversed successfully",

        "restored": restored,

        "summary": get_summary()
    }


class AllocationRequest(BaseModel):

    amount: Decimal = Field(
        gt=0,
        max_digits=14,
        decimal_places=2
    )

    action: str


@app.patch("/categories/{category_id}/allocation")
def update_allocation(
    category_id: int,
    data: AllocationRequest
):

    change = int(data.amount * 100)

    if data.action == "reduce":
        change = -change

    elif data.action != "increase":

        raise HTTPException(
            status_code=400,
            detail="Invalid allocation action"
        )

    try:

        db.modify_allocation(
            category_id,
            change
        )

    except ValueError as error:

        raise HTTPException(
            status_code=400,
            detail=str(error)
        )

    except DatabaseError:

        raise HTTPException(
            status_code=500,
            detail="Database error"
        )

    category = db.get_category(category_id)

    return {

        "message": "Allocation updated successfully!",

        "category": dict(category),

        "summary": get_summary()
    }


@app.get("/transactions/latest")
def latest_transaction():

    transaction = db.get_last_transaction()

    if transaction is None:

        raise HTTPException(
            status_code=404,
            detail="No transactions available"
        )

    return dict(transaction)



from typing import Literal


# =====================================
# CREATE CATEGORY
# =====================================

class CategoryRequest(BaseModel):

    name: str = Field(
        min_length=1,
        max_length=80
    )

    group_name: Literal["Expense", "Investment"]

    amount: Decimal = Field(
        gt=0,
        max_digits=14,
        decimal_places=2
    )


@app.post("/categories")
def create_new_category(data: CategoryRequest):

    try:

        db.create_category(
            data.name,
            data.group_name,
            int(data.amount * 100)
        )

    except ValueError as error:

        raise HTTPException(
            status_code=400,
            detail=str(error)
        )

    except IntegrityError:

        raise HTTPException(
            status_code=400,
            detail="Category already exists or is invalid."
        )

    except DatabaseError:

        raise HTTPException(
            status_code=500,
            detail="Database error"
        )

    return {
        "message": "Category created successfully!",
        "name": data.name,
        "group_name": data.group_name,
        "summary": get_summary()
    }


# =====================================
# INCOME MANAGEMENT
# =====================================

class IncomeRequest(BaseModel):

    amount: Decimal = Field(
        gt=0,
        max_digits=14,
        decimal_places=2
    )

    action: Literal["add", "set"]


@app.post("/income")
def manage_income(data: IncomeRequest):

    amount = int(data.amount * 100)

    try:

        if data.action == "add":

            db.add_income(amount)

        else:

            db.set_income(amount)

    except ValueError as error:

        raise HTTPException(
            status_code=400,
            detail=str(error)
        )

    except DatabaseError:

        raise HTTPException(
            status_code=500,
            detail="Database error"
        )

    return {

        "message": (
            "Income added successfully!"
            if data.action == "add"
            else "Income updated successfully!"
        ),

        "summary": get_summary()
    }


# =====================================
# EDIT TRANSACTION
# =====================================

@app.patch("/transactions/{transaction_id}")
def update_transaction(
    transaction_id: int,
    data: TransactionRequest
):

    try:

        db.edit_transaction(
            transaction_id,
            data.category_id,
            int(data.amount * 100),
            data.description
        )

    except ValueError as error:

        raise HTTPException(
            status_code=400,
            detail=str(error)
        )

    except DatabaseError:

        raise HTTPException(
            status_code=500,
            detail="Database error"
        )

    return {

        "message": "Transaction updated successfully!",

        "transaction": dict(
            db.get_transaction(transaction_id)
        ),

        "summary": get_summary()
    }
