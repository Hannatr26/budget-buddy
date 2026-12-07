import TelegramLink from "./TelegramLink";

import { useState, useEffect, useCallback, useMemo } from "react";
import { createApi } from "./api";
import { AuthGate } from "./AuthGate";
import "./App.css";


// =====================================
// FORMAT MONEY
// =====================================

function money(paise) {
  return (paise / 100).toLocaleString("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 2,
    minimumFractionDigits: 0,
  });
}

function rupees(paise) {
  return (paise / 100).toFixed(2);
}


// =====================================
// METRIC CARD
// =====================================

function MetricCard({ label, value, subtitle }) {
  return (
    <div className="metric-card">
      <p className="muted">{label}</p>
      <h2>{value}</h2>
      <small>{subtitle}</small>
    </div>
  );
}


// =====================================
// CATEGORY CARD
// =====================================

function CategoryCard({ category, onAction }) {

  const {
    name,
    allocated,
    used,
    remaining,
    group_name
  } = category;

  const isExpense = group_name === "Expense";

  const percentage =
    allocated > 0 ? used / allocated * 100 : 0;

  let color = "#398566";

  if (isExpense && percentage >= 100) {
    color = "#dc2626";
  } else if (isExpense && percentage >= 80) {
    color = "#d97706";
  }

  return (
    <div className="category-card">

      <div className="category-top">

        <div className="category-icon">
          {isExpense ? "💳" : "🏦"}
        </div>

        <div className="category-name">
          <h3>{name}</h3>

          <p className="muted">
            {money(used)}{" "}
            {isExpense ? "spent" : "invested"}
            {" of "}
            {money(allocated)}
          </p>
        </div>

        <div className="category-balance">
          <strong style={{ color }}>
            {money(remaining)}
          </strong>

          <small>
            {isExpense ? "Remaining" : "To invest"}
          </small>
        </div>
      </div>

      <div className="progress-track">

        <div
          className="progress-fill"
          style={{
            width: `${Math.min(percentage, 100)}%`,
            background: color
          }}
        />

      </div>

      <div className="category-footer">

        <small>
          {percentage.toFixed(1)}%{" "}
          {isExpense ? "spent" : "invested"}
        </small>

        {isExpense && percentage >= 80 && (
          <span style={{ color }}>
            {percentage >= 100
              ? "Budget fully spent"
              : "80% threshold reached"}
          </span>
        )}

        {!isExpense && percentage >= 100 && (
          <span className="success">
            Target achieved
          </span>
        )}

      </div>

      <div className="card-actions">

        <button
          className="secondary-button"
          onClick={() =>
            onAction("allocation", category)
          }
        >
          Edit allocation
        </button>

        <button
          className="primary-button"
          onClick={() =>
            onAction("record", category)
          }
        >
          + {isExpense ? "Expense" : "Investment"}
        </button>

      </div>

    </div>
  );
}


// =====================================
// OVERVIEW PAGE
// =====================================

function Overview({
  summary,
  categories,
  onAction
}) {

  const [activeTab, setActiveTab] =
    useState("Expense");

  const expenseAllocation =
    summary.total_spent +
    summary.expense_balance;

  const investmentAllocation =
    summary.total_invested +
    summary.investment_balance;

  const investmentPercent = summary.income
    ? investmentAllocation / summary.income * 100
    : 0;

  const expensePercent = summary.income
    ? expenseAllocation / summary.income * 100
    : 0;

  const donutStyle = {
    background: `conic-gradient(
      #174c3c 0% ${investmentPercent}%,
      #e4b76b ${investmentPercent}%
      ${investmentPercent + expensePercent}%,
      #dce1de ${investmentPercent + expensePercent}% 100%
    )`
  };

  return (
    <>

      <section className="hero-card">

        <p>Available expense budget</p>

        <h1>{money(summary.expense_balance)}</h1>

        <div className="hero-details">

          <div>
            <small>Total income</small>
            <h3>{money(summary.income)}</h3>
          </div>

          <div>
            <small>Unallocated</small>
            <h3>{money(summary.unallocated)}</h3>
          </div>

          <div>
            <small>Remaining income</small>
            <h3>{money(summary.remaining_income)}</h3>
          </div>

        </div>

      </section>

      <section className="metrics-grid">

        <MetricCard
          label="Total spent"
          value={money(summary.total_spent)}
          subtitle={`of ${money(expenseAllocation)} allocated`}
        />

        <MetricCard
          label="Total invested"
          value={money(summary.total_invested)}
          subtitle={`of ${money(investmentAllocation)} target`}
        />

        <MetricCard
          label="Remaining to invest"
          value={money(summary.investment_balance)}
          subtitle="Investment balance"
        />

      </section>

      <div className="quick-actions">

        <button
          className="primary-button"
          onClick={() =>
            onAction("record", { group_name: "Expense" })
          }
        >
          + Add expense
        </button>

        <button
          className="secondary-button"
          onClick={() =>
            onAction("record", { group_name: "Investment" })
          }
        >
          + Add investment
        </button>

        <button
          className="secondary-button"
          onClick={() => onAction("category")}
        >
          + Create category
        </button>

      </div>

      <section className="panel">

        <h2>Income distribution</h2>

        <div className="distribution">

          <div
            className="donut"
            style={donutStyle}
          >
            <div className="donut-center">
              <strong>{money(summary.income)}</strong>
              <small>Income</small>
            </div>
          </div>

          <div className="legend">

            <div className="legend-row">
              <span className="dot green" />
              <span>Investments</span>
              <strong>{money(investmentAllocation)}</strong>
            </div>

            <div className="legend-row">
              <span className="dot gold" />
              <span>Expenses</span>
              <strong>{money(expenseAllocation)}</strong>
            </div>

            <div className="legend-row">
              <span className="dot grey" />
              <span>Unallocated</span>
              <strong>{money(summary.unallocated)}</strong>
            </div>

          </div>

        </div>

      </section>

      <section className="wallet-section">

        <div className="section-header">

          <h2>Your wallets</h2>

          <div className="tabs">

            {["Expense", "Investment"].map(group => (

              <button
                key={group}
                className={
                  activeTab === group ? "selected" : ""
                }
                onClick={() => setActiveTab(group)}
              >
                {group}s
              </button>

            ))}

          </div>

        </div>

        <div className="category-grid">

          {categories
            .filter(c => c.group_name === activeTab)
            .map(category => (

              <CategoryCard
                key={category.id}
                category={category}
                onAction={onAction}
              />

            ))}

        </div>

      </section>

    </>
  );
}


// =====================================
// BUDGET MANAGEMENT PAGE
// =====================================

function BudgetPage({
  categories,
  summary,
  onAction
}) {

  return (
    <>

      <section className="hero-card">

        <p>Unallocated balance</p>

        <h1>{money(summary.unallocated)}</h1>

      </section>

      <div className="quick-actions">

        <button
          className="primary-button"
          onClick={() => onAction("category")}
        >
          + Create category
        </button>

      </div>

      {["Expense", "Investment"].map(group => (

        <section key={group} className="wallet-section">

          <h2 className="group-title">{group}s</h2>

          <div className="category-grid">

            {categories
              .filter(c => c.group_name === group)
              .map(category => (

                <CategoryCard
                  key={category.id}
                  category={category}
                  onAction={onAction}
                />

              ))}

          </div>

        </section>

      ))}

    </>
  );
}


// =====================================
// TRANSACTION HISTORY PAGE
// =====================================

function HistoryPage({
  transactions,
  onAction
}) {

  const [search, setSearch] = useState("");

  const filtered = transactions.filter(t =>
    `${t.name} ${t.description || ""}`
      .toLowerCase()
      .includes(search.toLowerCase())
  );

  return (
    <section className="panel">

      <div className="section-header">

        <h2>Transaction history</h2>

        <input
          className="search-input"
          placeholder="Search transactions..."
          value={search}
          onChange={e => setSearch(e.target.value)}
        />

      </div>

      {filtered.length === 0 && (
        <p className="muted">
          No transactions found.
        </p>
      )}

      {filtered.map(t => (

        <div
          className="transaction-row"
          key={t.id}
        >

          <div className="category-icon">
            {t.group_name === "Expense" ? "💳" : "🏦"}
          </div>

          <div className="transaction-info">

            <h3>{t.name}</h3>

            <p>{t.description || t.group_name}</p>

            <small>
              #{t.id} · {t.created_at} UTC
            </small>

          </div>

          <strong>{money(t.amount)}</strong>

          <div className="transaction-actions">

            <button
              className="secondary-button"
              onClick={() => onAction("edit", t)}
            >
              Edit
            </button>

            <button
              className="danger-button"
              onClick={() => onAction("reverse", t)}
            >
              Reverse
            </button>

          </div>

        </div>

      ))}

    </section>
  );
}


// =====================================
// INCOME PAGE
// =====================================

function IncomePage({ summary, incomeEntries, onAction }) {

  return (
    <>

      <section className="hero-card">

        <p>Total income</p>

        <h1>{money(summary.income)}</h1>

        <div className="hero-details">

          <div>
            <small>Allocated</small>
            <h3>{money(summary.total_allocated)}</h3>
          </div>

          <div>
            <small>Unallocated</small>
            <h3>{money(summary.unallocated)}</h3>
          </div>

        </div>

      </section>

      <div className="quick-actions">

        <button
          className="primary-button"
          onClick={() =>
            onAction("income", { action: "add" })
          }
        >
          + Add income
        </button>

      </div>
      <section className="panel">
        <h2>Income history</h2>
        {!incomeEntries.length && <p className="muted">No income recorded yet.</p>}
        {incomeEntries.map(entry => (
          <div className="transaction-row" key={entry.id}>
            <div className="category-icon">₹</div>
            <div className="transaction-info">
              <h3>{entry.source}</h3>
              <small>{entry.received_on || "Original receipt date unknown"}</small>
            </div>
            <strong className="success">+{money(entry.amount)}</strong>
            <div className="transaction-actions">
              <button className="secondary-button" onClick={() => onAction("incomeEdit", entry)}>Edit</button>
              <button className="danger-button" onClick={() => onAction("incomeReverse", entry)}>Reverse</button>
            </div>
          </div>
        ))}
      </section>

    </>
  );
}


// =====================================
// FINANCIAL ACTION FORM
// =====================================

function ActionModal({
  modal,
  api,
  categories,
  onClose,
  onSuccess
}) {

  const { type, item } = modal;

  const [amount, setAmount] = useState(
    ["edit", "incomeEdit"].includes(type) ? rupees(item.amount) : ""
  );

  const [name, setName] = useState("");

  const [description, setDescription] = useState(
    type === "edit" ? item.description || "" : ""
  );

  const [group, setGroup] = useState(
    item?.group_name || "Expense"
  );

  const [categoryId, setCategoryId] = useState(
    String(
      type === "edit"
        ? item.category_id ||
          categories.find(c =>
            c.name === item.name &&
            c.group_name === item.group_name
          )?.id || ""
        : item?.id || ""
    )
  );

  const [allocationAction, setAllocationAction] =
    useState("increase");

  const [source, setSource] = useState(item?.source || "");
  const [receivedOn, setReceivedOn] = useState(type === "incomeEdit" ? (item.received_on || "") : new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Kolkata", year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date()));
  const isReversal = type === "reverse" || type === "incomeReverse";

  const [busy, setBusy] = useState(false);

  const [error, setError] = useState("");

  const titles = {
    category: "Create category",
    allocation: "Modify allocation",
    record: "Record transaction",
    income: "Add income",
    incomeEdit: "Edit income",
    incomeReverse: "Reverse income",
    edit: "Edit transaction",
    reverse: "Reverse transaction"
  };

  const availableCategories = categories.filter(
    c => type === "edit" || c.group_name === group
  );

  const selectedCategory = categories.find(
    c => String(c.id) === categoryId
  );


  async function submit(event) {

    event.preventDefault();

    if (busy) return;

    setError("");

    // Validate monetary input.

    if (!isReversal) {

      if (
        !/^\d+(\.\d{1,2})?$/.test(amount.trim()) ||
        Number(amount) <= 0
      ) {

        setError(
          "Enter a positive amount with up to two decimal places."
        );

        return;
      }
    }

    setBusy(true);

    try {

      let result;

      if (type === "category") {

        result = await api.createCategory({
          name: name.trim(),
          group_name: group,
          amount: amount.trim()
        });

      } else if (type === "allocation") {

        result = await api.updateAllocation(item.id, {
          amount: amount.trim(),
          action: allocationAction
        });

      } else if (type === "record") {

        if (!selectedCategory) {
          throw new Error("Select a category.");
        }

        result = await api.recordTransaction({
          category_id: Number(categoryId),
          amount: amount.trim(),
          description
        });

      } else if (type === "income") {

        result = await api.addIncome({ amount: amount.trim(), source: source.trim(), received_on: receivedOn, action: "add" });
      } else if (type === "incomeEdit") {
        result = await api.editIncome(item.id, { amount: amount.trim(), source: source.trim(), received_on: receivedOn || null });
      } else if (type === "incomeReverse") {
        result = await api.reverseIncome(item.id);

      } else if (type === "edit") {

        if (!selectedCategory) {
          throw new Error("Select a category.");
        }

        result = await api.editTransaction(item.id, {
          category_id: Number(categoryId),
          amount: amount.trim(),
          description
        });

      } else if (type === "reverse") {

        result = await api.reverseTransaction(item.id);

      }

      onSuccess(
        result.message || "Changes saved successfully."
      );

    } catch (err) {

      setError(
        `${err.message}. If the request failed unexpectedly, check your latest balances before retrying.`
      );

    } finally {

      setBusy(false);

    }
  }


  return (

    <div className="modal-overlay">

      <div
        className="modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="modal-title"
      >

        <div className="section-header">

          <h2 id="modal-title">
            {titles[type]}
          </h2>

          <button
            className="close-button"
            onClick={onClose}
            disabled={busy}
            aria-label="Close"
          >
            ×
          </button>

        </div>

        <form onSubmit={submit}>

          {type === "category" && (

            <>

              <label>Category name</label>

              <input
                value={name}
                onChange={e => setName(e.target.value)}
                placeholder="Entertainment"
                required
                maxLength={80}
              />

            </>

          )}

          {(type === "category" || type === "record") && (

            <>

              <label>Group</label>

              <select
                value={group}
                onChange={e => {
                  setGroup(e.target.value);
                  setCategoryId("");
                }}
              >

                <option>Expense</option>
                <option>Investment</option>

              </select>

            </>

          )}

          {(type === "record" || type === "edit") && (

            <>

              <label>Category</label>

              <select
                value={categoryId}
                onChange={e => setCategoryId(e.target.value)}
                required
              >

                <option value="">
                  Select category
                </option>

                {availableCategories.map(c => (

                  <option key={c.id} value={c.id}>
                    {c.name} ({c.group_name})
                  </option>

                ))}

              </select>

              {selectedCategory && (

                <p className="muted">
                  Available: {money(selectedCategory.remaining)}
                </p>

              )}

            </>

          )}

          {type === "allocation" && (

            <>

              <p className="form-summary">
                {item.name} · Current allocation:
                {" "}{money(item.allocated)}
              </p>

              <label>Action</label>

              <select
                value={allocationAction}
                onChange={e =>
                  setAllocationAction(e.target.value)
                }
              >

                <option value="increase">
                  Increase allocation
                </option>

                <option value="reduce">
                  Reduce allocation
                </option>

              </select>

            </>

          )}

          {(type === "income" || type === "incomeEdit") && (
            <>
              <label htmlFor="income-source">Income source</label>
              <input id="income-source" value={source} onChange={e => setSource(e.target.value)} required maxLength={120} placeholder="Salary, freelance, bonus..." />
              <label htmlFor="income-date">Received date</label>
              <input id="income-date" type="date" value={receivedOn} onChange={e => setReceivedOn(e.target.value)} required={type === "income" || !!item.received_on} />
            </>
          )}
          {type === "incomeReverse" && <div className="warning-box">Reverse {item.source}: {money(item.amount)}? This permanently removes the entry. Existing allocations must remain covered.</div>}

          {!isReversal && (

            <>

              <label>Amount (₹)</label>

              <input
                value={amount}
                onChange={e => setAmount(e.target.value)}
                inputMode="decimal"
                placeholder="0.00"
                required
              />

            </>

          )}

          {(type === "record" || type === "edit") && (

            <>

              <label>Description</label>

              <input
                value={description}
                onChange={e =>
                  setDescription(e.target.value)
                }
                placeholder="What was this for?"
                maxLength={500}
              />

            </>

          )}

          {type === "reverse" && (

            <div className="warning-box">

              <p>
                Reverse transaction #{item.id}?
              </p>

              <p>
                {item.name}: {money(item.amount)}
              </p>

              <p>
                This restores the category balance
                and permanently deletes the transaction.
              </p>

            </div>

          )}

          {error && (

            <div className="error-box">
              {error}
            </div>

          )}

          <div className="card-actions">

            <button
              type="button"
              className="secondary-button"
              onClick={onClose}
              disabled={busy}
            >
              Cancel
            </button>

            <button
              type="submit"
              className={
                type === "reverse"
                  ? "danger-button"
                  : "primary-button"
              }
              disabled={busy}
            >
              {busy
                ? "Saving..."
                : isReversal
                  ? "Confirm reversal"
                  : "Save"}
            </button>

          </div>

        </form>

      </div>

    </div>
  );
}


// =====================================
// MAIN APPLICATION
// =====================================

function Dashboard({ session, signOut }) {
  const api = useMemo(() => createApi(session.user.id), [session.user.id]);

  const [page, setPage] = useState("Overview");

  const [data, setData] = useState(null);

  const [modal, setModal] = useState(null);

  const [notification, setNotification] =
    useState("");

  const [error, setError] = useState("");

  const [updatedAt, setUpdatedAt] = useState("");

  const loadData = useCallback(async () => {

    try {

      const [summary, categories, transactions, incomeEntries] =
        await Promise.all([
          api.getSummary(),
          api.getCategories(),
          api.getTransactions(),
          api.getIncome()
        ]);

      setData({
        summary,
        categories,
        transactions, incomeEntries
      });

      setUpdatedAt(
        new Date().toLocaleTimeString()
      );

      setError("");

    } catch (err) {

      setError(
        "Unable to connect to FastAPI: " + err.message
      );

    }

  }, [api]);


  useEffect(() => {

    loadData();

    // Refresh Telegram changes every 10 seconds.
    // Pause refreshing while editing a form.

    if (modal) return;

    const interval = setInterval(
      loadData,
      10000
    );

    return () => clearInterval(interval);

  }, [loadData, modal]);


  function openAction(type, item = {}) {

    setNotification("");
    setModal({ type, item });

  }


  function actionSuccess(message) {

    setModal(null);

    setNotification(message);

  }


  if (!data) {

    return (

      <div className="loading-page">
        <button className="secondary-button" onClick={signOut}>Sign out</button>

        <h1>Budget Buddy</h1>

        {error ? (

          <>

            <p className="error-box">{error}</p>

            <button
              className="primary-button"
              onClick={loadData}
            >
              Retry connection
            </button>

          </>

        ) : (

          <p>Loading your budget...</p>

        )}

      </div>
    );
  }


  const {
    summary,
    categories,
    transactions, incomeEntries
  } = data;


  return (

    <div className="app-layout">

      <aside className="sidebar">

        <div className="brand">
          budgetbuddy<span>.</span>
        </div>

        <p className="muted">
          Your money companion
        </p>

        <nav className="navigation">

          {[
            "Overview",
            "Manage Budget",
            "Transactions",
            "Income"
          ].map(item => (

            <button
              key={item}
              className={
                "nav-item " +
                (page === item ? "active" : "")
              }
              onClick={() => setPage(item)}
            >
              {item}
            </button>

          ))}

        </nav>

        <div className="account-controls"><small>{session.user.email}</small><button className="secondary-button" onClick={signOut}>Sign out</button></div>
        <div className="sidebar-balance">

          <small>Unallocated balance</small>

          <h2>{money(summary.unallocated)}</h2>

        </div>

        <p className="sidebar-note">
          Last synced: {updatedAt}
        </p>

      </aside>


      <main className="dashboard">

        <header className="page-header">

          <div>

            <p className="eyebrow">
              YOUR FINANCES
            </p>

            <h1>
              {page === "Overview"
                ? "Financial overview"
                : page}
            </h1>

            <p className="muted">
              Make every rupee count.
            </p>

          </div>

          <button
            className="secondary-button"
            onClick={loadData}
          >
            ↻ Refresh
          </button>

        </header>


        {error && (

          <div className="error-box">
            {error}
            {" Showing last retrieved data."}
          </div>

        )}


        {notification && (

          <div className="success-box">

            {notification}

            <button
              className="close-button"
              onClick={() => setNotification("")}
              aria-label="Dismiss notification"
            >
              ×
            </button>

          </div>

        )}


        {page === "Overview" && (

          <Overview
            summary={summary}
            categories={categories}
            onAction={openAction}
          />

        )}


        {page === "Manage Budget" && (

          <BudgetPage
            summary={summary}
            categories={categories}
            onAction={openAction}
          />

        )}


        {page === "Transactions" && (

          <HistoryPage
            transactions={transactions}
            onAction={openAction}
          />

        )}


        {page === "Income" && (

          <IncomePage
            incomeEntries={incomeEntries}
            summary={summary}
            onAction={openAction}
          />

        )}


        {page === "Overview" && <TelegramLink userId={session.user.id} />}

        <footer>
          Budget Buddy · Connected to FastAPI
        </footer>

      </main>


      {modal && (

        <ActionModal
          api={api}
          modal={modal}
          categories={categories}
          onClose={() => setModal(null)}
          onSuccess={actionSuccess}
        />

      )}

    </div>
  );
}

export default function App() {
  return <AuthGate>{(session, signOut) => <Dashboard key={session.user.id} session={session} signOut={signOut} />}</AuthGate>;
}
