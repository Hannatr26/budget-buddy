
from decimal import Decimal, InvalidOperation
import sqlite3
import database as db


# =====================================
# MONEY CONVERSION
# =====================================

def money(paise):

    return f"Rs. {Decimal(paise) / 100:,.2f}"


def get_amount(message):

    while True:

        try:
            amount = Decimal(input(message).strip())

            if not amount.is_finite() or amount <= 0:
                print("Enter a positive amount.")
                continue

            if amount > Decimal("1000000000000"):
                print("Amount is too large.")
                continue

            paise = amount * 100

            if paise != paise.to_integral_value():
                print("Use a maximum of two decimal places.")
                continue

            return int(paise)

        except InvalidOperation:
            print("Enter a valid number.")


# =====================================
# SELECT GROUP
# =====================================

def select_group():

    print("\n1. Investment")
    print("2. Expense")

    choice = input("Select group: ")

    if choice == "1":
        return "Investment"

    elif choice == "2":
        return "Expense"

    print("Invalid group.")
    return None


# =====================================
# SELECT CATEGORY
# =====================================

def select_category():

    group = select_group()

    if group is None:
        return None

    categories = [
        c for c in db.get_categories()
        if c["group_name"] == group
    ]

    if not categories:
        print("No categories available.")
        return None

    print("\nAvailable categories:")

    for category in categories:

        print(
            f"{category['id']}. "
            f"{category['name']} | "
            f"Remaining: {money(category['remaining'])}"
        )

    try:

        category_id = int(
            input("Enter category ID: ")
        )

        for category in categories:

            if category["id"] == category_id:
                return category

        print("Category not found.")

    except ValueError:
        print("Invalid category ID.")

    return None


# =====================================
# SET INCOME
# =====================================

def set_income():

    amount = get_amount("Enter total income: Rs. ")

    db.set_income(amount)

    print(f"Income: {money(amount)}")
    print(f"Unallocated: {money(db.get_unallocated())}")


# =====================================
# CREATE CATEGORY
# =====================================

def create_category():

    group = select_group()

    if group is None:
        return

    name = input("Enter category name: ").strip()

    print(
        f"Unallocated: {money(db.get_unallocated())}"
    )

    amount = get_amount("Enter allocation: Rs. ")

    db.create_category(name, group, amount)

    print("\nCategory created successfully!")
    print(f"Category: {name}")
    print(f"Allocated: {money(amount)}")
    print(f"Unallocated: {money(db.get_unallocated())}")


# =====================================
# MODIFY ALLOCATION
# =====================================

def modify_allocation():

    category = select_category()

    if category is None:
        return

    print(f"\nCategory: {category['name']}")
    print(f"Allocated: {money(category['allocated'])}")
    if category["group_name"] == "Expense":
        print(f"Spent: {money(category['used'])}")
    else:
        print(f"Invested: {money(category['used'])}")

    print("\n1. Increase allocation")
    print("2. Reduce allocation")

    choice = input("Enter choice: ")

    if choice not in ("1", "2"):
        print("Invalid choice.")
        return

    amount = get_amount("Enter amount: Rs. ")

    if choice == "2":
        amount = -amount

    db.modify_allocation(category["id"], amount)

    updated = db.get_category(category["id"])

    print("\nAllocation updated!")
    print(f"New limit: {money(updated['allocated'])}")
    print(f"Remaining: {money(updated['remaining'])}")
    print(f"Unallocated: {money(db.get_unallocated())}")


# =====================================
# RECORD TRANSACTION
# =====================================


def record_transaction():

    category = select_category()

    if category is None:
        return

    is_expense = category["group_name"] == "Expense"

    if is_expense:
        action = "Expense"
        amount_label = "spent"
        remaining_label = "Remaining budget"
    else:
        action = "Investment"
        amount_label = "invested"
        remaining_label = "Remaining to invest"

    amount = get_amount(
        f"Enter {action.lower()} amount: Rs. "
    )

    description = input("Description: ").strip()

    db.add_transaction(
        category["id"],
        amount,
        description
    )

    updated = db.get_category(category["id"])

    percentage = (
        Decimal(updated["used"])
        / Decimal(updated["allocated"])
    ) * 100

    print(f"\n{action} recorded successfully!")

    print(f"Category: {updated['name']}")
    print(f"Amount: {money(amount)}")

    print(
        f"Total {amount_label}: "
        f"{money(updated['used'])}"
    )

    print(
        f"{remaining_label}: "
        f"{money(updated['remaining'])}"
    )

    # Expense and investment progress

    if is_expense:

        print(f"Budget spent: {percentage:.2f}%")

        if percentage >= 100:
            print(
                f"\nALERT: {updated['name']} "
                "budget is fully spent!"
            )

        elif percentage >= 80:
            print(
                f"\nWARNING: You have spent "
                f"{percentage:.2f}% of your "
                f"{updated['name']} budget!"
            )

    else:

        print(
            f"Investment completed: "
            f"{percentage:.2f}%"
        )

        if percentage >= 100:
            print(
                "\nCongratulations! "
                "Investment target achieved!"
            )

    # Overall balances

    expense = db.get_group_summary("Expense")
    investment = db.get_group_summary("Investment")

    total_spent = expense["used"]
    total_invested = investment["used"]

    remaining_income = (
        db.get_income()
        - total_spent
        - total_invested
    )

    print("\n========== UPDATED BALANCES ==========")

    print(f"Total spent: {money(total_spent)}")

    print(f"Total invested: {money(total_invested)}")

    print(
        f"Remaining expense budget: "
        f"{money(expense['remaining'])}"
    )

    print(
        f"Remaining to invest: "
        f"{money(investment['remaining'])}"
    )

    print(
        f"Unallocated balance: "
        f"{money(db.get_unallocated())}"
    )

    print(
        f"Remaining income: "
        f"{money(remaining_income)}"
    )


# =====================================
# BUDGET SUMMARY
# =====================================


def show_summary():

    income = db.get_income()
    categories = db.get_categories()

    expense = db.get_group_summary("Expense")
    investment = db.get_group_summary("Investment")

    print("\n" + "=" * 55)
    print("               AI BUDGET BUDDY")
    print("=" * 55)

    print(f"Total income: {money(income)}")

    print(
        f"Total allocated: "
        f"{money(db.get_total_allocated())}"
    )

    print(
        f"Unallocated balance: "
        f"{money(db.get_unallocated())}"
    )

    for group in ["Investment", "Expense"]:

        is_expense = group == "Expense"

        amount_label = (
            "Spent" if is_expense else "Invested"
        )

        remaining_label = (
            "Remaining budget"
            if is_expense
            else "Remaining to invest"
        )

        print("\n" + "-" * 55)
        print(group.upper())
        print("-" * 55)

        for category in categories:

            if category["group_name"] == group:

                print(f"\n{category['name']}")

                print(
                    f"  Allocated: "
                    f"{money(category['allocated'])}"
                )

                print(
                    f"  {amount_label}: "
                    f"{money(category['used'])}"
                )

                print(
                    f"  {remaining_label}: "
                    f"{money(category['remaining'])}"
                )

        summary = db.get_group_summary(group)

        print(f"\nTotal allocated: "
              f"{money(summary['allocated'])}")

        print(f"Total {amount_label.lower()}: "
              f"{money(summary['used'])}")

        print(f"{remaining_label}: "
              f"{money(summary['remaining'])}")

    print("\n" + "=" * 55)
    print("OVERALL FINANCIAL SUMMARY")
    print("=" * 55)

    total_spent = expense["used"]
    total_invested = investment["used"]

    print(f"Total income: {money(income)}")
    print(f"Total spent: {money(total_spent)}")
    print(f"Total invested: {money(total_invested)}")

    print(
        f"Remaining income: "
        f"{money(income - total_spent - total_invested)}"
    )

    print(
        f"Unallocated balance: "
        f"{money(db.get_unallocated())}"
    )

    print("=" * 55)



# =====================================
# TRANSACTION HISTORY
# =====================================

def show_transactions():

    transactions = db.get_transactions()

    print("\n========== TRANSACTION HISTORY ==========")

    if not transactions:
        print("No transactions recorded.")
        return

    for transaction in transactions:

        print("\nTransaction ID:", transaction["id"])
        print("Category:", transaction["name"])
        print("Group:", transaction["group_name"])
        print("Amount:", money(transaction["amount"]))
        print("Description:", transaction["description"])
        print("Date (UTC):", transaction["created_at"])
        print("-" * 40)

def display_transaction(transaction):

    transaction_type = (
        "Expense"
        if transaction["group_name"] == "Expense"
        else "Investment"
    )

    print("\n" + "-" * 40)

    print(f"Transaction ID: {transaction['id']}")
    print(f"Type: {transaction_type}")
    print(f"Category: {transaction['name']}")
    print(f"Amount: {money(transaction['amount'])}")
    print(f"Description: {transaction['description']}")
    print(f"Date (UTC): {transaction['created_at']}")

    print("-" * 40)
    
def select_transaction():

    show_transactions()

    try:

        transaction_id = int(
            input("\nEnter transaction ID: ")
        )

        transaction = db.get_transaction(
            transaction_id
        )

        if transaction is None:
            print("Transaction not found.")
            return None

        return transaction

    except ValueError:

        print("Invalid transaction ID.")
        return None
    
def edit_transaction():

    transaction = select_transaction()

    if transaction is None:
        return

    print("\nCURRENT TRANSACTION")
    display_transaction(transaction)

    new_amount = transaction["amount"]
    new_description = transaction["description"]
    new_category_id = transaction["category_id"]

    print("\n1. Edit amount")
    print("2. Edit description")
    print("3. Change category")
    print("4. Edit all details")
    print("5. Cancel")

    choice = input("Enter your choice: ")

    if choice in ("1", "4"):

        new_amount = get_amount(
            "Enter corrected amount: Rs. "
        )

    if choice in ("2", "4"):

        new_description = input(
            "Enter corrected description: "
        ).strip()

    if choice in ("3", "4"):

        category = select_category()

        if category is None:
            return

        new_category_id = category["id"]

    if choice == "5":
        print("Edit cancelled.")
        return

    if choice not in ("1", "2", "3", "4"):
        print("Invalid choice.")
        return

    print("\nNew amount:", money(new_amount))
    print("New description:", new_description)

    destination = db.get_category(new_category_id)

    print("New category:", destination["name"])
    print("Group:", destination["group_name"])

    confirm = input(
        "Save changes? (y/n): "
    ).strip().lower()

    if confirm != "y":
        print("Edit cancelled.")
        return

    db.edit_transaction(
        transaction["id"],
        new_category_id,
        new_amount,
        new_description
    )

    print("\nTransaction updated successfully!")

    updated = db.get_transaction(
        transaction["id"]
    )

    display_transaction(updated)

    # Show updated budget

    show_summary()
    
def delete_transaction():

    transaction = select_transaction()

    if transaction is None:
        return

    display_transaction(transaction)

    print("\nDeleting this transaction will restore")
    print("the amount to the category balance.")

    confirm = input(
        "Confirm deletion? (y/n): "
    ).strip().lower()

    if confirm != "y":
        print("Deletion cancelled.")
        return

    db.delete_transaction(transaction["id"])

    print("\nTransaction reversed successfully!")

    print(
        f"Amount restored: "
        f"{money(transaction['amount'])}"
    )

    category = db.get_category(
        transaction["category_id"]
    )

    print(f"Category: {category['name']}")

    print(
        f"Updated category balance: "
        f"{money(category['remaining'])}"
    )

    show_summary()
    
def undo_last_transaction():

    transaction = db.get_last_transaction()

    if transaction is None:
        print("No transactions to undo.")
        return

    print("\nLATEST TRANSACTION")

    display_transaction(transaction)

    confirm = input(
        "Undo this transaction? (y/n): "
    ).strip().lower()

    if confirm != "y":
        print("Undo cancelled.")
        return

    db.delete_transaction(transaction["id"])

    print("\nLast transaction successfully reversed.")

    print(
        f"Amount restored: "
        f"{money(transaction['amount'])}"
    )

    show_summary()
    

def search_transactions():

    keyword = input(
        "Search category or description: "
    ).strip()

    if not keyword:
        print("Enter a search keyword.")
        return

    transactions = db.search_transactions(keyword)

    if not transactions:
        print("No matching transactions found.")
        return

    print(
        f"\n{len(transactions)} transaction(s) found."
    )

    for transaction in transactions:
        display_transaction(transaction)
        
def manage_transactions():

    while True:

        print("\n===== TRANSACTION MANAGEMENT =====")

        print("1. View all transactions")
        print("2. Search transactions")
        print("3. Edit transaction")
        print("4. Delete / Reverse transaction")
        print("5. Undo last transaction")
        print("6. Return to main menu")

        choice = input("\nEnter your choice: ")

        if choice == "1":
            show_transactions()

        elif choice == "2":
            search_transactions()

        elif choice == "3":
            edit_transaction()

        elif choice == "4":
            delete_transaction()

        elif choice == "5":
            undo_last_transaction()

        elif choice == "6":
            break

        else:
            print("Invalid choice.")
            


# =====================================
# MAIN MENU
# =====================================

def main():

    db.initialize_database()

    print("\nWELCOME TO AI BUDGET BUDDY")

    if db.get_income() is None:
        set_income()

    else:
        print("Existing budget loaded successfully!")
        print(f"Income: {money(db.get_income())}")
        print(
            f"Unallocated: {money(db.get_unallocated())}"
        )

    while True:

        print("\n========== MAIN MENU ==========")
        print("1. Create category")
        print("2. Modify allocation")
        print("3. Record transaction")
        print("4. Budget summary")
        print("5. Unallocated balance")
        print("6. Manage transactions")
        print("7. Update total income")
        print("8. Exit")

        choice = input("\nEnter your choice: ")

        try:

            if choice == "1":
                create_category()

            elif choice == "2":
                modify_allocation()

            elif choice == "3":
                record_transaction()

            elif choice == "4":
                show_summary()

            elif choice == "5":
                print(
                    f"Unallocated: "
                    f"{money(db.get_unallocated())}"
                )

            elif choice == "6":
                manage_transactions()

            elif choice == "7":
                set_income()

            elif choice == "8":
                print("Your data has been saved. Goodbye!")
                break

            else:
                print("Invalid choice.")

        except ValueError as error:
            print(f"\nError: {error}")

        except sqlite3.IntegrityError:
            print(
                "\nDatabase constraint failed. "
                "Check for duplicate categories or invalid values."
            )

        except sqlite3.Error as error:
            print(f"\nDatabase error: {error}")


if __name__ == "__main__":
    main()
