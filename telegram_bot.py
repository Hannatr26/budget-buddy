
import os
import re
from decimal import Decimal

import httpx
from dotenv import load_dotenv

from ai_agent import (
    understand_message,
    validate_action
)

from decimal import Decimal
from time import monotonic

from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters
)


# =====================================
# CONFIGURATION
# =====================================

load_dotenv()

TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
API_KEY = os.getenv("BUDGET_API_KEY")

ALLOWED_USERS = {

    int(user_id.strip())

    for user_id in os.getenv(
        "TELEGRAM_ALLOWED_USER_IDS", ""
    ).split(",")

    if user_id.strip()
}

API_URL = "http://127.0.0.1:8000"

if not TOKEN or not API_KEY:

    raise RuntimeError(
        "Bot token or API key missing in .env"
    )


# =====================================
# HELPER FUNCTIONS
# =====================================

def money(paise):

    return f"₹{Decimal(paise) / 100:,.2f}"


async def authorized(update):

    if (
        update.effective_chat.type != "private"
        or update.effective_user.id not in ALLOWED_USERS
    ):

        await update.effective_message.reply_text(
            "Access denied. "
            "Use /id to find your Telegram user ID."
        )

        return False

    return True


async def api_request(method, endpoint, data=None):

    async with httpx.AsyncClient(
        timeout=10
    ) as client:

        response = await client.request(

            method,

            API_URL + endpoint,

            json=data,

            headers={
                "x-api-key": API_KEY
            }
        )

        if response.is_error:

            try:

                detail = response.json().get(
                    "detail",
                    "API request failed"
                )

            except ValueError:

                detail = "API request failed"

            raise ValueError(str(detail))

        return response.json()


async def show_error(update, error):

    if isinstance(error, httpx.RequestError):

        message = (
            "Could not reach Budget Buddy API.\n"
            "Check your FastAPI terminal.\n"
            "If you were saving a transaction, "
            "check /history before trying again."
        )

    else:

        message = f"Error: {error}"

    await update.effective_message.reply_text(
        message
    )


# =====================================
# /id COMMAND
# =====================================

async def user_id(update, context):

    if update.effective_chat.type != "private":
        return

    await update.message.reply_text(

        f"Your Telegram user ID is:\n"
        f"{update.effective_user.id}"
    )


# =====================================
# /start COMMAND
# =====================================

async def start(update, context):

    if not await authorized(update):
        return

    await update.message.reply_text(

        "Welcome to AI Budget Buddy! 💰\n\n"

        "Manage your expenses and investments "
        "directly through Telegram.\n\n"

        "/balance - Financial summary\n"
        "/categories - Category balances\n"
        "/history - Recent transactions\n"
        "/confirm - Save pending transaction\n"
        "/cancel - Cancel pending transaction\n\n"

        "Example messages:\n"
        "Groceries 250\n"
        "Petrol 1000\n"
        "SIP 5000\n"
        "Ordered food 250 rs"
    )


# =====================================
# /balance COMMAND
# =====================================

async def balance(update, context):

    if not await authorized(update):
        return

    try:

        summary = await api_request(
            "GET", "/summary"
        )

        message = (

            "💰 YOUR FINANCIAL SUMMARY\n\n"

            f"Income: "
            f"{money(summary['income'])}\n"

            f"Unallocated: "
            f"{money(summary['unallocated'])}\n"

            f"Total allocated: "
            f"{money(summary['total_allocated'])}\n\n"

            f"Total spent: "
            f"{money(summary['total_spent'])}\n"

            f"Total invested: "
            f"{money(summary['total_invested'])}\n\n"

            f"Remaining expense budget: "
            f"{money(summary['expense_balance'])}\n"

            f"Remaining to invest: "
            f"{money(summary['investment_balance'])}\n"

            f"Remaining income: "
            f"{money(summary['remaining_income'])}"
        )

        await update.message.reply_text(message)

    except (ValueError, httpx.RequestError) as error:

        await show_error(update, error)


# =====================================
# /categories COMMAND
# =====================================

async def categories(update, context):

    if not await authorized(update):
        return

    try:

        items = await api_request(
            "GET", "/categories"
        )

        if not items:

            await update.message.reply_text(
                "No categories created yet."
            )

            return

        for group in ["Expense", "Investment"]:

            message = f"📋 {group.upper()}\n\n"

            label = (
                "Spent"
                if group == "Expense"
                else "Invested"
            )

            for item in items:

                if item["group_name"] != group:
                    continue

                message += (

                    f"{item['name']}\n"

                    f"Allocated: "
                    f"{money(item['allocated'])}\n"

                    f"{label}: "
                    f"{money(item['used'])}\n"

                    f"Remaining: "
                    f"{money(item['remaining'])}\n\n"
                )

                if len(message) > 3000:

                    await update.message.reply_text(
                        message
                    )

                    message = f"{group.upper()} continued\n\n"

            await update.message.reply_text(message)

    except (ValueError, httpx.RequestError) as error:

        await show_error(update, error)


# =====================================
# /history COMMAND
# =====================================

async def history(update, context):

    if not await authorized(update):
        return

    try:

        items = await api_request(
            "GET", "/transactions"
        )

        if not items:

            await update.message.reply_text(
                "No transactions recorded."
            )

            return

        message = "📜 RECENT TRANSACTIONS\n\n"

        for item in items[:5]:

            label = (
                "Expense"
                if item["group_name"] == "Expense"
                else "Investment"
            )

            message += (

                f"#{item['id']} | {label}\n"

                f"{item['name']}: "
                f"{money(item['amount'])}\n"

                f"{item['description'] or ''}\n\n"
            )

        await update.message.reply_text(message)

    except (ValueError, httpx.RequestError) as error:

        await show_error(update, error)

# =====================================
# MEMORY
# =====================================

MEMORY_TIMEOUT = 300
MAX_HISTORY = 8


def clear_conversation_history(context):

    context.user_data.pop("conversation_history", None)
    context.user_data.pop("last_activity", None)


def get_conversation_history(context):

    last = context.user_data.get("last_activity")

    if last is not None:

        if monotonic() - last > MEMORY_TIMEOUT:

            clear_conversation_history(context)

    return context.user_data.get(
        "conversation_history", []
    )


def remember_exchange(context, text, reply):

    history = list(
        get_conversation_history(context)
    )

    history.extend([

        {
            "role": "user",
            "content": text
        },

        {
            "role": "assistant",
            "content": reply
        }
    ])

    context.user_data["conversation_history"] = (
        history[-MAX_HISTORY:]
    )

    context.user_data["last_activity"] = monotonic()

# =====================================
# HANDLE NORMAL MESSAGES
# =====================================

async def handle_message(update, context):

    if not await authorized(update):
        return

    text = update.message.text.strip()

    # Handle basic greetings without Gemini.

    if text.lower().strip(" !?.") in (
        "hi", "hello", "hey", "hii", "hai",
        "good morning", "good evening",
        "good afternoon"
    ):

        await update.message.reply_text(
            "Hey! 👋 I'm your AI Budget Buddy.\n\n"
            "You can record expenses, manage income, "
            "create categories, update allocations "
            "or check your balances.\n\n"
            "How can I help?"
        )

        return

    # Do not silently replace a pending confirmation.

    if context.user_data.get("pending"):

        pending = context.user_data["pending"]

        if monotonic() - pending["created"] > 300:

            context.user_data.pop("pending", None)
            clear_conversation_history(context)

        else:

            await update.message.reply_text(
                "You have an action awaiting confirmation.\n"
                "Use /confirm or /cancel first."
            )

            return

    try:

        await update.message.chat.send_action(
            action="typing"
        )

        items = await api_request(
            "GET", "/categories"
        )

        result = await understand_message(

            text,

            items,

            get_conversation_history(context)
        )

        result = validate_action(result, items)

        action = result.action

        category_map = {
            c["id"]: c for c in items
        }

        # =================================
        # CONVERSATION
        # =================================

        if action in ("greeting", "conversation"):

            await update.message.reply_text(
                "You're welcome! 😊"
                if "thank" in text.lower()
                else "Happy to help! What would you like "
                     "to do with your budget?"
            )

            return

        # =================================
        # CLARIFICATION
        # =================================

        if action == "clarify":

            reply = (
                result.message
                or "Could you provide more details?"
            )

            remember_exchange(
                context, text, reply
            )

            await update.message.reply_text(reply)

            return

        if action == "unsupported":

            clear_conversation_history(context)

            await update.message.reply_text(
                "I cannot perform that operation yet. "
                "You can use the dashboard for it."
            )

            return

        # =================================
        # READ-ONLY OPERATIONS
        # =================================

        if action == "get_balance":

            clear_conversation_history(context)

            await balance(update, context)
            return

        if action == "get_categories":

            clear_conversation_history(context)

            await categories(update, context)
            return

        if action == "get_history":

            clear_conversation_history(context)

            await history(update, context)
            return

        if action == "get_category_balance":

            category = category_map[
                result.category_id
            ]

            label = (
                "Spent"
                if category["group_name"] == "Expense"
                else "Invested"
            )

            await update.message.reply_text(

                f"📋 {category['name']}\n\n"

                f"Allocated: "
                f"{money(category['allocated'])}\n"

                f"{label}: "
                f"{money(category['used'])}\n"

                f"Remaining: "
                f"{money(category['remaining'])}"
            )

            clear_conversation_history(context)
            return

        # =================================
        # UNDO LATEST TRANSACTION
        # =================================

        if action == "undo_last":

            transaction = await api_request(
                "GET", "/transactions/latest"
            )

            context.user_data["pending"] = {

                "action": "undo_last",

                "transaction_id": transaction["id"],

                "created": monotonic()
            }

            clear_conversation_history(context)

            await update.message.reply_text(

                "Reverse this transaction?\n\n"

                f"ID: #{transaction['id']}\n"

                f"Category: {transaction['name']}\n"

                f"Amount: "
                f"{money(transaction['amount'])}\n"

                f"Description: "
                f"{transaction['description'] or '-'}\n\n"

                "/confirm to reverse\n"
                "/cancel to cancel"
            )

            return

        # =================================
        # PREPARE FINANCIAL ACTIONS
        # =================================

        amount = Decimal(result.amount)
        paise = int(amount * 100)

        summary = await api_request(
            "GET", "/summary"
        )

        pending = {

            "action": action,

            "amount": str(amount),

            "created": monotonic()
        }

        # =================================
        # CREATE CATEGORY
        # =================================

        if action == "create_category":

            if paise > summary["unallocated"]:

                raise ValueError(
                    "Insufficient unallocated income. "
                    f"Available: "
                    f"{money(summary['unallocated'])}"
                )

            pending["category_name"] = (
                result.category_name
            )

            pending["group_name"] = (
                result.group_name
            )

            reply = (

                "Create a new category?\n\n"

                f"Category: {result.category_name}\n"

                f"Group: {result.group_name}\n"

                f"Allocation: {money(paise)}\n"

                f"Unallocated after creation: "
                f"{money(summary['unallocated'] - paise)}"
            )

        # =================================
        # ADD OR SET INCOME
        # =================================

        elif action in ("add_income", "set_income"):

            old_income = summary["income"]

            if action == "add_income":

                new_income = old_income + paise

                title = "Add income?"

            else:

                new_income = paise

                title = "Replace total income?"

            if new_income < summary["total_allocated"]:

                raise ValueError(
                    "Income cannot be lower than "
                    "your existing allocations."
                )

            reply = (

                f"{title}\n\n"

                f"Current income: "
                f"{money(old_income)}\n"

                f"Entered amount: "
                f"{money(paise)}\n"

                f"New total income: "
                f"{money(new_income)}\n"

                f"New unallocated balance: "
                f"{money(new_income - summary['total_allocated'])}"
            )

        # =================================
        # EXISTING CATEGORY ACTIONS
        # =================================

        elif action in (

            "record_expense",

            "record_investment",

            "increase_allocation",

            "reduce_allocation"
        ):

            category = category_map[
                result.category_id
            ]

            remaining = category["remaining"]

            pending["category_id"] = category["id"]

            pending["description"] = (
                result.description or text
            )[:500]

            if action in (
                "record_expense",
                "record_investment"
            ):

                if paise > remaining:

                    shortage = paise - remaining

                    reply = (

                        "⚠️ Insufficient category balance.\n\n"

                        f"Category: {category['name']}\n"

                        f"Amount: {money(paise)}\n"

                        f"Available: {money(remaining)}\n"

                        f"Shortage: {money(shortage)}\n"

                        f"Unallocated income: "
                        f"{money(summary['unallocated'])}\n\n"

                        "You can increase the allocation "
                        "or choose another category. "
                        "No transaction has been recorded."
                    )

                    remember_exchange(
                        context, text, reply
                    )

                    await update.message.reply_text(reply)
                    return

                new_remaining = remaining - paise

                title = (
                    "Record expense?"
                    if action == "record_expense"
                    else "Record investment?"
                )

            elif action == "increase_allocation":

                if paise > summary["unallocated"]:

                    raise ValueError(
                        "Insufficient unallocated income."
                    )

                new_remaining = remaining + paise

                title = "Increase allocation?"

            else:

                if paise > remaining:

                    raise ValueError(
                        "Cannot reduce money already "
                        "spent or invested."
                    )

                new_remaining = remaining - paise

                title = "Reduce allocation?"

            reply = (

                f"{title}\n\n"

                f"Category: {category['name']}\n"

                f"Description: {pending['description']}\n"

                f"Amount: {money(paise)}\n"

                f"Current balance: {money(remaining)}\n"

                f"Balance after action: "
                f"{money(new_remaining)}"
            )

        else:

            raise ValueError("Unsupported action.")

        # Save the action temporarily.

        context.user_data["pending"] = pending

        clear_conversation_history(context)

        await update.message.reply_text(

            reply

            + "\n\n/confirm to execute"

            + "\n/cancel to cancel"
        )

    except (ValueError, httpx.RequestError) as error:

        await show_error(update, error)

    except Exception as error:

        print(
            "Agent error:",
            type(error).__name__
        )

        await update.message.reply_text(
            "I couldn't process that request. "
            "No financial operation was executed "
            "by this message."
        )


# =====================================
# /confirm COMMAND
# =====================================


async def confirm(update, context):

    if not await authorized(update):
        return

    pending = context.user_data.pop(
        "pending",
        None
    )

    if pending is None:

        await update.message.reply_text(
            "No pending action."
        )

        return

    # Confirmation expires after 5 minutes

    if monotonic() - pending["created"] > 300:

        await update.message.reply_text(

            "Confirmation expired. "
            "Please resend your instruction."
        )

        return

    action = pending["action"]

    try:

        # RECORD EXPENSE OR INVESTMENT

        if action in (
            "record_expense",
            "record_investment"
        ):

            result = await api_request(

                "POST",

                "/transactions",

                {

                    "category_id": pending["category_id"],

                    "amount": pending["amount"],

                    "description": pending["description"]
                }
            )

        # MODIFY ALLOCATION

        elif action in (
            "increase_allocation",
            "reduce_allocation"
        ):

            category_id = pending["category_id"]

            result = await api_request(

                "PATCH",

                f"/categories/{category_id}/allocation",

                {

                    "amount": pending["amount"],

                    "action": (

                        "increase"

                        if action == "increase_allocation"

                        else "reduce"
                    )
                }
            )
                # CREATE CATEGORY

        elif action == "create_category":

            result = await api_request(

                "POST",

                "/categories",

                {
                    "name": pending["category_name"],

                    "group_name": pending["group_name"],

                    "amount": pending["amount"]
                }
            )

        # INCOME MANAGEMENT

        elif action in ("add_income", "set_income"):

            result = await api_request(

                "POST",

                "/income",

                {

                    "amount": pending["amount"],

                    "action": (
                        "add"
                        if action == "add_income"
                        else "set"
                    )
                }
            )
        # REVERSE CONFIRMED TRANSACTION

        elif action == "undo_last":

            transaction_id = pending["transaction_id"]

            result = await api_request(

                "DELETE",

                f"/transactions/{transaction_id}"
            )

        else:

            raise ValueError("Unsupported action.")

        summary = result["summary"]

        message = f"✅ {result['message']}\n\n"

        if "category" in result:

            category = result["category"]

            is_expense = (
                category["group_name"] == "Expense"
            )

            label = (
                "Spent" if is_expense else "Invested"
            )

            message += (

                f"Category: {category['name']}\n"

                f"Allocated: "
                f"{money(category['allocated'])}\n"

                f"{label}: "
                f"{money(category['used'])}\n"

                f"Remaining: "
                f"{money(category['remaining'])}\n\n"
            )

            if is_expense and category["allocated"] > 0:

                if category["used"] >= category["allocated"]:

                    message += (
                        "⚠️ Budget fully spent!\n\n"
                    )

                elif (
                    category["used"] * 100
                    >= category["allocated"] * 80
                ):

                    message += (
                        "⚠️ At least 80% of this "
                        "budget has been spent!\n\n"
                    )

            elif (
                not is_expense
                and category["allocated"] > 0
                and category["used"] >= category["allocated"]
            ):

                message += (
                    "Investment target achieved!\n\n"
                )

        if "restored" in result:

            message += (

                f"Amount restored: "

                f"{money(result['restored'])}\n\n"
            )

        message += (

            "💰 Updated Financial Summary\n\n"
            
            f"Total income: "
            f"{money(summary['income'])}\n"

            f"Total spent: "
            f"{money(summary['total_spent'])}\n"

            f"Total invested: "
            f"{money(summary['total_invested'])}\n"

            f"Remaining expense budget: "
            f"{money(summary['expense_balance'])}\n"

            f"Remaining to invest: "
            f"{money(summary['investment_balance'])}\n"

            f"Remaining income: "
            f"{money(summary['remaining_income'])}\n"

            f"Unallocated: "
            f"{money(summary['unallocated'])}"
        )

        await update.message.reply_text(message)

    except (ValueError, httpx.RequestError) as error:

        await show_error(update, error)

    except Exception as error:

        print("Confirmation failed:", type(error).__name__)

        await update.message.reply_text(
            "Unable to confirm the result. "
            "Check /history and /balance before retrying."
        )


# =====================================
# /cancel COMMAND
# =====================================

async def cancel(update, context):

    if not await authorized(update):
        return

    context.user_data.pop("pending", None)

    clear_conversation_history(context)

    await update.message.reply_text(
        "Action cancelled. "
        "No pending financial change was executed."
    )


# =====================================
# START TELEGRAM BOT
# =====================================

def main():

    application = (
        Application.builder()
        .token(TOKEN)
        .build()
    )

    application.add_handler(
        CommandHandler("start", start)
    )

    application.add_handler(
        CommandHandler("id", user_id)
    )

    application.add_handler(
        CommandHandler("balance", balance)
    )

    application.add_handler(
        CommandHandler("categories", categories)
    )

    application.add_handler(
        CommandHandler("history", history)
    )

    application.add_handler(
        CommandHandler("confirm", confirm)
    )

    application.add_handler(
        CommandHandler("cancel", cancel)
    )

    application.add_handler(

        MessageHandler(
            filters.TEXT & ~filters.COMMAND,
            handle_message
        )
    )

    print("AI Budget Buddy Telegram bot is running!")

    application.run_polling(
        drop_pending_updates=True
    )


if __name__ == "__main__":

    main()
