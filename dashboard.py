import streamlit as st
import database as db
import sqlite3
from decimal import Decimal, InvalidOperation

# =====================================
# PAGE CONFIG
# =====================================

st.set_page_config(
    page_title="AI Budget Buddy",
    page_icon="💰",
    layout="wide"
)

db.initialize_database()

# =====================================
# STYLES
# =====================================

st.markdown("""
<style>
    .main {
        background-color: #f7f8fc;
    }

    .block-container {
        padding-top: 2rem;
        padding-bottom: 2rem;
    }

    .app-title {
        font-size: 2.4rem;
        font-weight: 800;
        margin-bottom: 0.2rem;
    }

    .app-subtitle {
        color: #6b7280;
        margin-bottom: 1.5rem;
    }

    .metric-card {
        background: white;
        border-radius: 18px;
        padding: 18px 18px 14px 18px;
        box-shadow: 0 1px 8px rgba(0,0,0,0.05);
        border: 1px solid #eceef5;
        margin-bottom: 12px;
    }

    .metric-label {
        color: #6b7280;
        font-size: 0.95rem;
        margin-bottom: 6px;
    }

    .metric-value {
        font-size: 2rem;
        font-weight: 700;
        color: #111827;
    }

    .section-card {
        background: white;
        border-radius: 18px;
        padding: 20px;
        border: 1px solid #eceef5;
        box-shadow: 0 1px 8px rgba(0,0,0,0.05);
        margin-bottom: 16px;
    }

    .category-card {
        background: white;
        border-radius: 16px;
        padding: 16px;
        border: 1px solid #eceef5;
        box-shadow: 0 1px 6px rgba(0,0,0,0.05);
        margin-bottom: 14px;
    }

    .category-title {
        font-size: 1.25rem;
        font-weight: 700;
        color: #111827;
        margin-bottom: 10px;
    }

    .small-muted {
        color: #6b7280;
        font-size: 0.9rem;
    }

    .pill {
        display: inline-block;
        padding: 4px 10px;
        border-radius: 999px;
        font-size: 0.8rem;
        font-weight: 600;
        margin-bottom: 10px;
    }

    .pill-expense {
        background: #fff7ed;
        color: #c2410c;
    }

    .pill-investment {
        background: #ecfdf5;
        color: #047857;
    }

    .status-ok {
        color: #15803d;
        font-weight: 600;
    }

    .status-warn {
        color: #d97706;
        font-weight: 600;
    }

    .status-danger {
        color: #dc2626;
        font-weight: 700;
    }

    .compact-divider {
        margin-top: 8px;
        margin-bottom: 8px;
    }

    .sidebar-metric {
        background: #ffffff;
        padding: 12px;
        border-radius: 14px;
        border: 1px solid #eceef5;
        margin-bottom: 10px;
    }
</style>
""", unsafe_allow_html=True)

# =====================================
# HELPERS
# =====================================

def money(paise):
    return f"₹{Decimal(paise) / 100:,.2f}"

def to_paise(value):
    try:
        amount = Decimal(str(value).strip())

        if not amount.is_finite():
            raise ValueError("Enter a valid amount.")

        if amount <= 0:
            raise ValueError("Amount must be positive.")

        if amount > Decimal("1000000000000"):
            raise ValueError("Amount is too large.")

        paise = amount * 100

        if paise != paise.to_integral_value():
            raise ValueError("Use a maximum of two decimal places.")

        return int(paise)

    except InvalidOperation:
        raise ValueError("Enter a valid number.")

def refresh(message):
    st.session_state["notification"] = message
    st.rerun()

def metric_card(label, value):
    st.markdown(
        f"""
        <div class="metric-card">
            <div class="metric-label">{label}</div>
            <div class="metric-value">{value}</div>
        </div>
        """,
        unsafe_allow_html=True
    )

def get_progress_color(percentage):
    if percentage >= 100:
        return "#dc2626"   # red
    elif percentage >= 80:
        return "#f59e0b"   # orange
    else:
        return "#16a34a"   # green

def progress_bar(used, allocated):
    if allocated <= 0:
        percent = 0
    else:
        percent = float((Decimal(used) / Decimal(allocated)) * 100)

    percent = min(percent, 100.0)
    color = get_progress_color(percent)

    st.markdown(
        f"""
        <div style="margin-top:8px;">
            <div style="
                width:100%;
                background:#e5e7eb;
                border-radius:999px;
                height:10px;
                overflow:hidden;">
                <div style="
                    width:{percent}%;
                    background:{color};
                    height:10px;
                    border-radius:999px;">
                </div>
            </div>
            <div style="margin-top:6px; color:#6b7280; font-size:0.9rem;">
                {percent:.1f}% used
            </div>
        </div>
        """,
        unsafe_allow_html=True
    )

def select_category(key, group_filter=None):
    categories = db.get_categories()

    if group_filter:
        categories = [
            c for c in categories
            if c["group_name"] == group_filter
        ]

    if not categories:
        st.info("No categories available yet.")
        return None

    category_map = {c["id"]: c for c in categories}

    selected_id = st.selectbox(
        "Select category",
        options=list(category_map.keys()),
        format_func=lambda cid: (
            f"{category_map[cid]['name']} "
            f"({category_map[cid]['group_name']})"
        ),
        key=key
    )

    return category_map[selected_id]

def render_category_card(category):
    allocated = category["allocated"]
    used = category["used"]
    remaining = category["remaining"]
    is_expense = category["group_name"] == "Expense"

    label_used = "Spent" if is_expense else "Invested"
    label_remaining = "Remaining budget" if is_expense else "Remaining to invest"
    pill_class = "pill-expense" if is_expense else "pill-investment"
    pill_text = "Expense" if is_expense else "Investment"

    percentage = float((Decimal(used) / Decimal(allocated)) * 100) if allocated > 0 else 0

    if percentage >= 100:
        status_text = "Fully used" if is_expense else "Target achieved"
        status_class = "status-danger" if is_expense else "status-ok"
    elif percentage >= 80 and is_expense:
        status_text = "Warning: 80% reached"
        status_class = "status-warn"
    else:
        status_text = "On track"
        status_class = "status-ok"

    st.markdown(f'<div class="category-card">', unsafe_allow_html=True)
    st.markdown(f'<div class="pill {pill_class}">{pill_text}</div>', unsafe_allow_html=True)
    st.markdown(f'<div class="category-title">{category["name"]}</div>', unsafe_allow_html=True)

    c1, c2, c3 = st.columns(3)
    with c1:
        st.markdown("**Allocated**")
        st.write(money(allocated))
    with c2:
        st.markdown(f"**{label_used}**")
        st.write(money(used))
    with c3:
        st.markdown(f"**{label_remaining}**")
        st.write(money(remaining))

    progress_bar(used, allocated)

    st.markdown(
        f'<div class="{status_class}" style="margin-top:8px;">{status_text}</div>',
        unsafe_allow_html=True
    )
    st.markdown("</div>", unsafe_allow_html=True)

# =====================================
# PAGE: OVERVIEW
# =====================================

def overview_page():
    income = db.get_income() or 0
    total_allocated = db.get_total_allocated()
    unallocated = db.get_unallocated()

    expense = db.get_group_summary("Expense")
    investment = db.get_group_summary("Investment")

    total_spent = expense["used"]
    total_invested = investment["used"]
    remaining_income = income - total_spent - total_invested

    st.markdown('<div class="app-title">💰 AI Budget Buddy</div>', unsafe_allow_html=True)
    st.markdown(
        '<div class="app-subtitle">Don’t just track where your money went. Know how much you can spend next.</div>',
        unsafe_allow_html=True
    )

    row1 = st.columns(4)
    with row1[0]:
        metric_card("Income", money(income))
    with row1[1]:
        metric_card("Unallocated", money(unallocated))
    with row1[2]:
        metric_card("Spent", money(total_spent))
    with row1[3]:
        metric_card("Invested", money(total_invested))

    row2 = st.columns(3)
    with row2[0]:
        metric_card("Total Allocated", money(total_allocated))
    with row2[1]:
        metric_card("Remaining Income", money(remaining_income))
    with row2[2]:
        expense_percent = (
            float((Decimal(total_spent) / Decimal(expense["allocated"])) * 100)
            if expense["allocated"] > 0 else 0
        )
        metric_card("Expense Utilization", f"{expense_percent:.1f}%")

    st.markdown("## Quick Summary")

    col1, col2 = st.columns(2)
    with col1:
        st.markdown('<div class="section-card">', unsafe_allow_html=True)
        st.subheader("🛒 Expenses")
        st.write(f"**Allocation:** {money(expense['allocated'])}")
        st.write(f"**Spent:** {money(expense['used'])}")
        st.write(f"**Remaining:** {money(expense['remaining'])}")
        progress_bar(expense["used"], expense["allocated"])
        st.markdown("</div>", unsafe_allow_html=True)

    with col2:
        st.markdown('<div class="section-card">', unsafe_allow_html=True)
        st.subheader("🏦 Investments")
        st.write(f"**Allocation:** {money(investment['allocated'])}")
        st.write(f"**Invested:** {money(investment['used'])}")
        st.write(f"**Remaining to invest:** {money(investment['remaining'])}")
        progress_bar(investment["used"], investment["allocated"])
        st.markdown("</div>", unsafe_allow_html=True)

    categories = db.get_categories()

    exp_tab, inv_tab = st.tabs(["Expense Categories", "Investment Categories"])

    with exp_tab:
        expense_categories = [
            c for c in categories
            if c["group_name"] == "Expense"
        ]

        if not expense_categories:
            st.info("No expense categories created yet.")
        else:
            for category in expense_categories:
                render_category_card(category)

    with inv_tab:
        investment_categories = [
            c for c in categories
            if c["group_name"] == "Investment"
        ]

        if not investment_categories:
            st.info("No investment categories created yet.")
        else:
            for category in investment_categories:
                render_category_card(category)

# =====================================
# PAGE: MANAGE BUDGET
# =====================================

def budget_page():
    st.title("🧾 Manage Budget")

    c1, c2 = st.columns(2)
    with c1:
        metric_card("Income", money(db.get_income() or 0))
    with c2:
        metric_card("Unallocated Balance", money(db.get_unallocated()))

    create_tab, modify_tab = st.tabs(["Create Category", "Modify Allocation"])

    with create_tab:
        st.markdown("### Create a new category")

        with st.form("create_category_form"):
            group = st.selectbox(
                "Category group",
                ["Investment", "Expense"]
            )
            name = st.text_input("Category name")
            amount = st.text_input("Allocation amount (₹)")
            submitted = st.form_submit_button("Create Category")

        if submitted:
            try:
                db.create_category(name, group, to_paise(amount))
                refresh(f"{name} created successfully.")
            except (ValueError, sqlite3.Error) as error:
                st.error(str(error))

    with modify_tab:
        st.markdown("### Modify an existing category allocation")

        category = select_category("modify_category")

        if category is not None:
            render_category_card(category)

            with st.form("modify_allocation_form"):
                action = st.radio(
                    "Action",
                    ["Increase allocation", "Reduce allocation"]
                )
                amount = st.text_input("Amount (₹)")
                submitted = st.form_submit_button("Update Allocation")

            if submitted:
                try:
                    change = to_paise(amount)
                    if action == "Reduce allocation":
                        change = -change

                    db.modify_allocation(category["id"], change)
                    refresh(f"{category['name']} allocation updated.")
                except (ValueError, sqlite3.Error) as error:
                    st.error(str(error))

# =====================================
# PAGE: RECORD TRANSACTION
# =====================================

def record_page():
    st.title("➕ Record Transaction")

    trans_type = st.radio(
        "What do you want to record?",
        ["Expense", "Investment"],
        horizontal=True
    )

    group = "Expense" if trans_type == "Expense" else "Investment"
    category = select_category("record_category", group_filter=group)

    if category is None:
        return

    render_category_card(category)

    with st.form("record_transaction_form"):
        amount = st.text_input(f"{trans_type} amount (₹)")
        description = st.text_input("Description")
        submitted = st.form_submit_button(f"Record {trans_type}")

    if submitted:
        try:
            paise = to_paise(amount)
            db.add_transaction(category["id"], paise, description)

            updated = db.get_category(category["id"])

            if trans_type == "Expense":
                msg = (
                    f"Expense recorded successfully. "
                    f"Remaining budget in {updated['name']}: {money(updated['remaining'])}"
                )
            else:
                msg = (
                    f"Investment recorded successfully. "
                    f"Remaining to invest in {updated['name']}: {money(updated['remaining'])}"
                )

            refresh(msg)

        except (ValueError, sqlite3.Error) as error:
            st.error(str(error))

# =====================================
# PAGE: TRANSACTION HISTORY
# =====================================

def history_page():
    st.title("📜 Transaction History")

    keyword = st.text_input(
        "Search by category or description",
        placeholder="Example: food, swiggy, SIP"
    )

    if keyword.strip():
        transactions = db.search_transactions(keyword.strip())
    else:
        transactions = db.get_transactions()

    if not transactions:
        st.info("No transactions found.")
        return

    table = []
    for transaction in transactions:
        table.append({
            "ID": transaction["id"],
            "Type": transaction["group_name"],
            "Category": transaction["name"],
            "Amount": money(transaction["amount"]),
            "Description": transaction["description"] or "",
            "Date (UTC)": transaction["created_at"]
        })

    st.dataframe(table, use_container_width=True, hide_index=True)

    st.markdown("### Manage a transaction")

    transaction_map = {t["id"]: t for t in transactions}

    selected_id = st.selectbox(
        "Select transaction",
        options=list(transaction_map.keys()),
        format_func=lambda tid: (
            f"#{tid} | {transaction_map[tid]['name']} | {money(transaction_map[tid]['amount'])}"
        )
    )

    transaction = db.get_transaction(selected_id)

    if transaction is None:
        st.warning("Transaction not found.")
        return

    edit_tab, reverse_tab, undo_tab = st.tabs(
        ["Edit Transaction", "Reverse Transaction", "Undo Latest"]
    )

    with edit_tab:
        st.markdown("#### Edit transaction")

        categories = db.get_categories()
        category_map = {c["id"]: c for c in categories}
        category_ids = list(category_map.keys())

        current_index = category_ids.index(transaction["category_id"])

        with st.form("edit_transaction_form"):
            new_category_id = st.selectbox(
                "Category",
                options=category_ids,
                index=current_index,
                format_func=lambda cid: (
                    f"{category_map[cid]['group_name']} - {category_map[cid]['name']}"
                )
            )

            new_amount = st.text_input(
                "Corrected amount (₹)",
                value=str(Decimal(transaction["amount"]) / 100)
            )

            new_description = st.text_input(
                "Description",
                value=transaction["description"] or ""
            )

            submitted = st.form_submit_button("Save Changes")

        if submitted:
            try:
                db.edit_transaction(
                    selected_id,
                    new_category_id,
                    to_paise(new_amount),
                    new_description
                )
                refresh("Transaction updated successfully.")
            except (ValueError, sqlite3.Error) as error:
                st.error(str(error))

    with reverse_tab:
        st.markdown("#### Reverse this transaction")
        st.warning("This will delete the transaction and restore the amount to the category balance.")

        st.write(f"**Category:** {transaction['name']}")
        st.write(f"**Amount:** {money(transaction['amount'])}")
        st.write(f"**Description:** {transaction['description'] or '-'}")

        with st.form("reverse_transaction_form"):
            confirm = st.checkbox("I confirm this transaction should be reversed.")
            submitted = st.form_submit_button("Reverse Transaction")

        if submitted:
            if not confirm:
                st.error("Please confirm reversal.")
            else:
                try:
                    db.delete_transaction(selected_id)
                    refresh("Transaction reversed successfully.")
                except (ValueError, sqlite3.Error) as error:
                    st.error(str(error))

    with undo_tab:
        latest = db.get_last_transaction()

        if latest is None:
            st.info("No transactions available.")
        else:
            st.write(f"**Latest transaction:** #{latest['id']} | {latest['name']} | {money(latest['amount'])}")
            st.write(f"**Description:** {latest['description'] or '-'}")

            with st.form("undo_latest_form"):
                confirm_undo = st.checkbox("I confirm undoing the latest transaction.")
                submitted = st.form_submit_button("Undo Latest Transaction")

            if submitted:
                if not confirm_undo:
                    st.error("Please confirm undo.")
                else:
                    try:
                        db.delete_transaction(latest["id"])
                        refresh("Latest transaction reversed successfully.")
                    except (ValueError, sqlite3.Error) as error:
                        st.error(str(error))

# =====================================
# PAGE: INCOME SETTINGS
# =====================================

def settings_page():
    st.title("⚙️ Income Settings")

    income = db.get_income() or 0
    allocated = db.get_total_allocated()

    c1, c2 = st.columns(2)
    with c1:
        metric_card("Current Income", money(income))
    with c2:
        metric_card("Already Allocated", money(allocated))

    with st.form("income_form"):
        amount = st.text_input(
            "Total income (₹)",
            value=str(Decimal(income) / 100) if income else ""
        )
        st.caption("Enter the total income, not just the additional income.")
        submitted = st.form_submit_button("Save Income")

    if submitted:
        try:
            db.set_income(to_paise(amount))
            refresh("Income updated successfully.")
        except (ValueError, sqlite3.Error) as error:
            st.error(str(error))

# =====================================
# MAIN APP
# =====================================

if "notification" in st.session_state:
    st.success(st.session_state.pop("notification"))

# Require income first
if db.get_income() is None:
    st.title("💰 AI Budget Buddy")
    st.info("Welcome! Set your total income to begin.")
    settings_page()
    st.stop()

# Sidebar
with st.sidebar:
    st.markdown("## AI Budget Buddy")
    st.markdown(f"**Income:** {money(db.get_income())}")
    st.markdown(f"**Unallocated:** {money(db.get_unallocated())}")
    st.divider()

    page = st.radio(
        "Navigation",
        [
            "Overview",
            "Manage Budget",
            "Record Transaction",
            "Transaction History",
            "Income Settings"
        ]
    )

    st.divider()
    st.caption("Version 0.5")

# Routing
if page == "Overview":
    overview_page()
elif page == "Manage Budget":
    budget_page()
elif page == "Record Transaction":
    record_page()
elif page == "Transaction History":
    history_page()
elif page == "Income Settings":
    settings_page()