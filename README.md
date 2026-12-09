# 📊 Sales & Revenue Analysis Dashboard

An interactive business intelligence web application built with **Python**, **Streamlit**, **Pandas**, and **Plotly**.

## Features

- **Two Interactive Views (`Overview` & `Deep Dive` Tabs)**:
  - **Overview**: Top KPI row with period deltas & formula tooltips, Monthly Revenue/Profit trend toggle, Top 10 Products by Revenue, Revenue by Region, Category Revenue Share donut, Discount vs. Profit scatter plot, 5 automated plain-English insights, and a sortable/downloadable orders table.
  - **Deep Dive**: Month-over-Month (MoM %) and Year-over-Year (YoY %) revenue growth charts, Top 10 Customers by Revenue, Category-by-Month Revenue Heatmap, and a **3-Month Revenue Forecast** powered by linear regression.
- **Appearance & Responsive Design**:
  - Sidebar **Dark / Light Mode** toggle that updates both UI surfaces and Plotly chart templates.
  - Header showing **Data last updated** date, latest order date, active source, and filtered row count.
  - Responsive layout tailored for desktop and mobile viewports.
- **Flexible Data Sources & Reliability**:
  - Automatically loads `sales.csv` or `sales.xlsx` from the project directory if present, or auto-generates a **5,000-row, 2-year sample dataset** (`sales.csv` + `sales.db`, falling back to in-memory/temp storage on read-only deployments).
  - Sidebar **File Uploader** (`.csv`, `.xlsx`, `.xls`) with automatic schema detection, mixed date format parsing (`YYYY-MM-DD`, `DD/MM/YYYY`, Excel serial dates), and interactive **Column Mapping** overrides.
  - Sidebar **SQLite Query Mode** (`Load from SQLite (sales.db)`) supporting read-only SQL queries.
  - Friendly error banners and empty-filter states so invalid uploads or zero-match filters never crash the app.

---

## Project Structure

- `app.py` — Complete Streamlit dashboard application
- `requirements.txt` — Pinned Python dependencies for reproducible deployment
- `tests/test_kpis.py` — `pytest` unit tests for KPI formulas, cleaning/mapping, growth, and forecast helpers
- `sales.csv` & `sales.db` — Auto-generated sample dataset and SQLite database
- `README.md` — Setup and usage guide

---

## How to Run Locally

### 1. Create and activate a virtual environment

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

*(On macOS/Linux: `source .venv/bin/activate`)*

### 2. Install dependencies

```powershell
pip install -r requirements.txt
```

### 3. Launch the dashboard

```powershell
streamlit run app.py
```

Then open the URL printed in your terminal (typically `http://localhost:8501`).

### 4. Run unit tests

```powershell
python -m pytest -v
```

---

## Using Your Own Data

Connect custom sales datasets in three ways:

1. **Local file**: Place your own `sales.csv` or `sales.xlsx` in the project directory alongside `app.py` (`sales.csv` takes priority over `sales.xlsx`).
2. **Sidebar upload**: Use **Upload your own CSV or Excel file** in the left sidebar.
3. **SQLite database**: Toggle on **Load from SQLite (`sales.db`)**, set the database path, and enter a read-only `SELECT` query (e.g., `SELECT * FROM sales WHERE Region = 'North America'`).

### Expected Columns & Schema Adaptation

The dashboard automatically maps standard column names and common aliases (case-insensitive, spaces or underscores):

| Canonical Column | Accepted Aliases / Fallback Behavior |
| --- | --- |
| `Order ID` | `order_id`, `invoice`, `transaction_id`, `ref` *(auto-generated if omitted)* |
| `Order Date` | `order_date`, `date`, `sale_date`, `invoice_date` *(required; supports mixed/EU dates)* |
| `Region` | `territory`, `area`, `market`, `country`, `location`, `geo` |
| `Product` | `product_name`, `item`, `item_name`, `sku`, `product_title` |
| `Category` | `product_category`, `department`, `segment`, `line`, `dept` |
| `Customer` | `customer_name`, `client`, `account`, `buyer`, `company` |
| `Quantity` | `qty`, `units`, `units_sold`, `count` *(defaults to `1` if omitted)* |
| `Unit Price` | `price`, `selling_price`, `rate` *(or derived from `Revenue`/`Sales`)* |
| `Discount` | `discount_pct`, `disc` *(auto-normalizes `0–100` percentages to `0–1`)* |
| `Cost` | `unit_cost`, `cogs` *(or derived from `Profit`; defaults to `0.0` if omitted)* |

If your file uses non-standard headers, open **Column Mapping** in the sidebar (it expands automatically when required Date or Price columns are not recognized) and assign your columns interactively.

### KPI Formulas

- `Revenue = Quantity * Unit Price * (1 - Discount)`
- `Profit = Revenue - Quantity * Cost`
- `Profit Margin % = (Total Profit / Total Revenue) * 100`
- `Total Orders = Count of distinct Order IDs`
- `Average Order Value = Total Revenue / Total Orders`
