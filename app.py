from __future__ import annotations

import hashlib
import re
import sqlite3
import tempfile
from datetime import date, datetime, timedelta
from io import BytesIO
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

# ---------------------------------------------------------------------------
# Constants & Schema Configuration
# ---------------------------------------------------------------------------
PALETTE = ["#2563EB", "#0EA5E9", "#10B981", "#F59E0B", "#8B5CF6", "#EC4899"]
PRIMARY_COLOR = "#2563EB"
PROFIT_COLOR = "#10B981"
DANGER_COLOR = "#EF4444"
FORECAST_COLOR = "#F59E0B"

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_CSV_PATH = BASE_DIR / "sales.csv"
DEFAULT_XLSX_PATH = BASE_DIR / "sales.xlsx"
DEFAULT_DB_PATH = BASE_DIR / "sales.db"

CANONICAL_COLUMNS = [
    "Order ID",
    "Order Date",
    "Region",
    "Product",
    "Category",
    "Customer",
    "Quantity",
    "Unit Price",
    "Discount",
    "Cost",
]

COLUMN_ALIASES: dict[str, list[str]] = {
    "Order ID": ["order id", "order_id", "orderid", "id", "invoice id", "invoice", "transaction id", "ref"],
    "Order Date": ["order date", "order_date", "orderdate", "date", "sale date", "transaction date", "invoice date", "purchased on"],
    "Region": ["region", "territory", "area", "market", "country", "state", "location", "geo"],
    "Product": ["product", "product name", "product_name", "item", "item name", "sku", "product title", "item title"],
    "Category": ["category", "product category", "product_category", "department", "segment", "sub-category", "line", "dept"],
    "Customer": ["customer", "customer name", "customer_name", "client", "account", "buyer", "company"],
    "Quantity": ["quantity", "qty", "units", "units sold", "units_sold", "count", "num units"],
    "Unit Price": ["unit price", "unit_price", "unitprice", "price", "selling price", "list price", "rate", "item price"],
    "Discount": ["discount", "discount pct", "discount_pct", "discount rate", "disc", "discount %"],
    "Cost": ["cost", "unit cost", "unit_cost", "unitcost", "cogs", "cost price", "item cost"],
}

THEME_CONFIGS: dict[str, dict[str, str]] = {
    "light": {
        "bg": "#F8FAFC",
        "sidebar_bg": "#F1F5F9",
        "card_bg": "#FFFFFF",
        "alert_bg": "#EFF6FF",
        "tag_bg": "#DBEAFE",
        "tag_text": "#1E3A8A",
        "border": "#CBD5E1",
        "text": "#0F172A",
        "muted": "#475569",
        "accent": "#2563EB",
        "plotly_template": "plotly_white",
        "grid": "rgba(15, 23, 42, 0.09)",
    },
    "dark": {
        "bg": "#0F172A",
        "sidebar_bg": "#1E293B",
        "card_bg": "#1E293B",
        "alert_bg": "#1E293B",
        "tag_bg": "#1D4ED8",
        "tag_text": "#F8FAFC",
        "border": "#334155",
        "text": "#F8FAFC",
        "muted": "#CBD5E1",
        "accent": "#60A5FA",
        "plotly_template": "plotly_dark",
        "grid": "rgba(248, 250, 252, 0.12)",
    },
}


# ---------------------------------------------------------------------------
# Theme & Responsive Styling
# ---------------------------------------------------------------------------
def build_theme_css(dark_mode: bool) -> str:
    """Return CSS variables and responsive rules for Light or Dark mode."""
    t = THEME_CONFIGS["dark" if dark_mode else "light"]
    scheme = "dark" if dark_mode else "light"
    delta_filter = "none" if dark_mode else "brightness(0.68) contrast(1.25)"
    delta_bg = "rgba(248, 250, 252, 0.08)" if dark_mode else "rgba(15, 23, 42, 0.05)"
    return f"""
    <style>
        :root, .stApp {{
            color-scheme: {scheme};
            --primary-color: {t["accent"]};
            --background-color: {t["bg"]};
            --secondary-background-color: {t["card_bg"]};
            --text-color: {t["text"]};
        }}
        .stApp, [data-testid="stAppViewContainer"], [data-testid="stMain"] {{
            background-color: {t["bg"]};
            color: {t["text"]};
        }}
        [data-testid="stHeader"] {{
            background-color: {t["bg"]};
        }}
        [data-testid="stSidebar"] {{
            background-color: {t["sidebar_bg"]};
            border-right: 1px solid {t["border"]};
        }}
        [data-testid="stSidebar"] h1,
        [data-testid="stSidebar"] h2,
        [data-testid="stSidebar"] h3,
        [data-testid="stSidebar"] label,
        [data-testid="stSidebar"] p,
        [data-testid="stSidebar"] li,
        [data-testid="stSidebar"] span,
        [data-testid="stMain"] h1,
        [data-testid="stMain"] h2,
        [data-testid="stMain"] h3,
        [data-testid="stMain"] [data-testid="stMarkdownContainer"] p,
        [data-testid="stMain"] [data-testid="stMarkdownContainer"] li,
        [data-testid="stMain"] [data-testid="stRadio"] label {{
            color: {t["text"]} !important;
        }}
        [data-testid="stCaptionContainer"] p,
        .header-meta {{
            color: {t["muted"]} !important;
            font-size: 0.9rem;
        }}
        .block-container {{
            padding-top: 1.35rem;
            padding-bottom: 2.5rem;
        }}
        [data-testid="stMetric"] {{
            background-color: {t["card_bg"]};
            border: 1px solid {t["border"]};
            border-radius: 12px;
            padding: 0.75rem 0.8rem;
            min-height: 114px;
            display: flex;
            flex-direction: column;
            justify-content: space-between;
        }}
        [data-testid="stMetricLabel"],
        [data-testid="stMetricLabel"] p {{
            font-size: clamp(0.71rem, 0.78vw, 0.82rem);
            font-weight: 600;
            color: {t["muted"]} !important;
            white-space: nowrap;
            overflow: visible;
            text-overflow: clip;
            line-height: 1.2;
        }}
        [data-testid="stMetricValue"],
        [data-testid="stMetricValue"] > div {{
            font-size: clamp(1.02rem, 1.32vw, 1.34rem);
            font-weight: 700;
            color: {t["text"]};
            overflow: visible;
            text-overflow: clip;
        }}
        [data-testid="stMetricDelta"] {{
            background-color: {delta_bg} !important;
            border-radius: 999px;
            padding: 0.12rem 0.45rem;
            font-size: 0.78rem !important;
            white-space: nowrap !important;
            width: fit-content;
            filter: {delta_filter};
        }}
        .insight-card {{
            background-color: {t["card_bg"]};
            border-left: 4px solid {t["accent"]};
            border-top: 1px solid {t["border"]};
            border-right: 1px solid {t["border"]};
            border-bottom: 1px solid {t["border"]};
            border-radius: 8px;
            padding: 0.72rem 0.95rem;
            margin-bottom: 0.6rem;
            font-size: 0.93rem;
            line-height: 1.45;
            color: {t["text"]};
        }}
        .insight-title {{
            font-weight: 700;
            margin-bottom: 0.15rem;
            color: {t["accent"]};
            font-size: 0.82rem;
            text-transform: uppercase;
            letter-spacing: 0.03em;
        }}
        [data-baseweb="tab-list"] {{
            gap: 0.5rem;
            border-bottom: 1px solid {t["border"]};
        }}
        [data-baseweb="tab"] {{
            color: {t["muted"]} !important;
            font-weight: 600;
        }}
        [data-baseweb="tab"][aria-selected="true"] {{
            color: {t["accent"]} !important;
        }}
        [data-testid="stExpander"],
        [data-testid="stExpander"] details,
        [data-testid="stExpander"] summary {{
            background-color: {t["card_bg"]} !important;
            color: {t["text"]} !important;
            border-color: {t["border"]} !important;
            border-radius: 10px;
        }}
        [data-testid="stExpander"] p,
        [data-testid="stExpander"] li,
        [data-testid="stExpander"] span,
        [data-testid="stExpander"] label {{
            color: {t["text"]} !important;
        }}
        [data-testid="stAlert"],
        [data-testid="stAlert"] > div {{
            background-color: {t["alert_bg"]} !important;
            color: {t["text"]} !important;
            border: 1px solid {t["border"]} !important;
            border-radius: 10px !important;
        }}
        [data-testid="stAlert"] p,
        [data-testid="stAlert"] span,
        [data-testid="stAlert"] div {{
            color: {t["text"]} !important;
        }}
        [data-testid="stDownloadButton"] button,
        [data-testid="stBaseButton-secondary"] {{
            background-color: {t["card_bg"]} !important;
            color: {t["text"]} !important;
            border: 1px solid {t["border"]} !important;
            font-size: 0.88rem !important;
            white-space: nowrap !important;
        }}
        section[data-testid="stSidebar"] [data-testid="stMultiSelect"] [data-baseweb="select"],
        section[data-testid="stSidebar"] [data-testid="stMultiSelect"] [data-baseweb="select"] > div,
        section[data-testid="stSidebar"] [data-testid="stMultiSelect"] [data-baseweb="select"] > div > div,
        section[data-testid="stSidebar"] [data-testid="stSelectbox"] [data-baseweb="select"],
        section[data-testid="stSidebar"] [data-testid="stSelectbox"] [data-baseweb="select"] > div,
        section[data-testid="stSidebar"] [data-testid="stSelectbox"] [data-baseweb="select"] > div > div,
        section[data-testid="stSidebar"] [data-testid="stExpander"] [data-baseweb="select"],
        section[data-testid="stSidebar"] [data-testid="stExpander"] [data-baseweb="select"] > div,
        section[data-testid="stSidebar"] [data-testid="stExpander"] [data-baseweb="select"] > div > div,
        section[data-testid="stSidebar"] [data-baseweb="select"] > div,
        section[data-testid="stSidebar"] [data-baseweb="select"] > div > div,
        section[data-testid="stSidebar"] [data-baseweb="input"],
        section[data-testid="stSidebar"] [data-baseweb="input"] > div,
        section[data-testid="stSidebar"] [data-baseweb="base-input"],
        section[data-testid="stSidebar"] [data-baseweb="base-input"] > input,
        section[data-testid="stSidebar"] [data-baseweb="base-input"] > textarea,
        section[data-testid="stSidebar"] [data-testid="stDateInput"] > div,
        section[data-testid="stSidebar"] [data-testid="stDateInput"] > div > div,
        section[data-testid="stSidebar"] [data-testid="stFileUploaderDropzone"],
        section[data-testid="stSidebar"] [data-testid="stFileUploaderDropzone"] > div,
        [data-baseweb="select"] > div,
        [data-baseweb="select"] > div > div,
        [data-baseweb="input"],
        [data-baseweb="input"] > div,
        [data-baseweb="base-input"],
        [data-baseweb="base-input"] > input,
        [data-baseweb="base-input"] > textarea {{
            background-color: {t["card_bg"]} !important;
            color: {t["text"]} !important;
            border-color: {t["border"]} !important;
        }}
        section[data-testid="stSidebar"] [data-testid="stFileUploaderDropzone"] button {{
            background-color: {t["card_bg"]} !important;
            color: {t["text"]} !important;
            border: 1px solid {t["border"]} !important;
        }}
        section[data-testid="stSidebar"] [data-testid="stFileUploaderDropzone"] small,
        section[data-testid="stSidebar"] [data-testid="stFileUploaderDropzone"] span {{
            color: {t["muted"]} !important;
        }}
        section[data-testid="stSidebar"] [data-testid="stMultiSelect"] [data-baseweb="select"] span,
        section[data-testid="stSidebar"] [data-testid="stMultiSelect"] [data-baseweb="select"] input,
        section[data-testid="stSidebar"] [data-testid="stSelectbox"] [data-baseweb="select"] span,
        section[data-testid="stSidebar"] [data-testid="stSelectbox"] [data-baseweb="select"] div,
        section[data-testid="stSidebar"] [data-testid="stExpander"] [data-baseweb="select"] div,
        section[data-testid="stSidebar"] [data-testid="stExpander"] [data-baseweb="select"] span,
        section[data-testid="stSidebar"] [data-baseweb="select"] span,
        section[data-testid="stSidebar"] [data-baseweb="select"] input,
        section[data-testid="stSidebar"] [data-baseweb="input"] input,
        section[data-testid="stSidebar"] [data-baseweb="base-input"] input,
        section[data-testid="stSidebar"] [data-baseweb="base-input"] textarea,
        [data-baseweb="select"] span,
        [data-baseweb="select"] input,
        [data-baseweb="input"] input,
        [data-baseweb="base-input"] input,
        [data-baseweb="base-input"] textarea {{
            color: {t["text"]} !important;
            -webkit-text-fill-color: {t["text"]} !important;
        }}
        section[data-testid="stSidebar"] [data-testid="stMultiSelect"] [data-baseweb="select"] svg,
        section[data-testid="stSidebar"] [data-testid="stSelectbox"] [data-baseweb="select"] svg,
        [data-baseweb="select"] svg {{
            fill: {t["muted"]} !important;
            color: {t["muted"]} !important;
        }}
        section[data-testid="stSidebar"] [data-testid="stMultiSelect"] [data-baseweb="tag"],
        section[data-testid="stSidebar"] [data-baseweb="tag"],
        [data-baseweb="tag"] {{
            background-color: {t["tag_bg"]} !important;
            color: {t["tag_text"]} !important;
        }}
        section[data-testid="stSidebar"] [data-testid="stMultiSelect"] [data-baseweb="tag"] span,
        section[data-testid="stSidebar"] [data-baseweb="tag"] span,
        [data-baseweb="tag"] span {{
            color: {t["tag_text"]} !important;
            -webkit-text-fill-color: {t["tag_text"]} !important;
        }}
        section[data-testid="stSidebar"] [data-testid="stMultiSelect"] [data-baseweb="tag"] svg,
        section[data-testid="stSidebar"] [data-baseweb="tag"] svg,
        [data-baseweb="tag"] svg {{
            fill: {t["tag_text"]} !important;
            color: {t["tag_text"]} !important;
        }}
        [data-baseweb="popover"],
        [data-baseweb="popover"] > div,
        [data-baseweb="popover"] ul,
        [data-baseweb="menu"],
        [role="listbox"],
        [role="option"],
        [data-baseweb="calendar"] {{
            background-color: {t["card_bg"]} !important;
            color: {t["text"]} !important;
        }}
        [role="option"]:hover {{
            background-color: {t["tag_bg"]} !important;
            color: {t["tag_text"]} !important;
        }}
        [data-testid="stDataFrame"] {{
            border: 1px solid {t["border"]};
            border-radius: 10px;
            overflow: hidden;
        }}
        /* Mobile layout adjustments: stack columns cleanly */
        @media (max-width: 768px) {{
            .block-container {{
                padding-left: 0.85rem;
                padding-right: 0.85rem;
                padding-top: 1rem;
            }}
            [data-testid="stHorizontalBlock"] {{
                flex-wrap: wrap !important;
                gap: 0.65rem !important;
            }}
            [data-testid="stHorizontalBlock"] > [data-testid="stColumn"],
            [data-testid="stHorizontalBlock"] > [data-testid="column"] {{
                min-width: 100% !important;
                flex: 1 1 100% !important;
            }}
            [data-testid="stMetric"] {{
                min-height: auto;
            }}
            [data-testid="stMetricLabel"],
            [data-testid="stMetricLabel"] p {{
                white-space: normal;
                font-size: 0.82rem;
            }}
            [data-testid="stMetricValue"],
            [data-testid="stMetricValue"] > div {{
                font-size: 1.25rem !important;
            }}
        }}
    </style>
    """


# ---------------------------------------------------------------------------
# Sample Data Generation & SQLite Seeding
# ---------------------------------------------------------------------------
def generate_sample_dataset(n_rows: int = 5000, seed: int = 42) -> pd.DataFrame:
    """Generate ~5,000 realistic sales rows across 2 full calendar years (2024-2025)."""
    rng = np.random.default_rng(seed)

    catalog: list[tuple[str, str, float, float]] = [
        ("Electronics", "ProBook Laptop 15\"", 1249.00, 860.00),
        ("Electronics", "UltraWide 34\" Monitor", 649.00, 420.00),
        ("Electronics", "Noise-Canceling Headphones", 279.00, 158.00),
        ("Electronics", "Wireless Docking Station", 219.00, 128.00),
        ("Electronics", "4K Studio Webcam", 169.00, 92.00),
        ("Electronics", "Ergonomic Mechanical Keyboard", 149.00, 79.00),
        ("Office Furniture", "Standing Desk Pro", 799.00, 515.00),
        ("Office Furniture", "Mesh Ergonomic Chair", 489.00, 305.00),
        ("Office Furniture", "Dual Monitor Arm", 159.00, 86.00),
        ("Office Furniture", "Executive Bookshelf", 349.00, 225.00),
        ("Office Furniture", "Acoustic Desk Divider", 129.00, 74.00),
        ("Office Furniture", "Locking Filing Cabinet", 259.00, 172.00),
        ("Software & Cloud", "Analytics Suite Annual", 960.00, 240.00),
        ("Software & Cloud", "Cloud Backup Enterprise", 540.00, 145.00),
        ("Software & Cloud", "Security Shield License", 320.00, 85.00),
        ("Software & Cloud", "Workflow Automator Plan", 420.00, 110.00),
        ("Software & Cloud", "Collaboration Pro Seat", 180.00, 45.00),
        ("Software & Cloud", "API Gateway Add-on", 290.00, 78.00),
        ("Accessories & Supplies", "Conference Speakerphone", 229.00, 132.00),
        ("Accessories & Supplies", "Thermal Label Printer", 189.00, 115.00),
        ("Accessories & Supplies", "USB-C Hub 8-in-1", 79.00, 38.00),
        ("Accessories & Supplies", "Surge Protector Tower", 54.00, 27.00),
        ("Accessories & Supplies", "Laptop Travel Sleeve", 45.00, 20.00),
        ("Accessories & Supplies", "Smart Whiteboard Pen", 95.00, 49.00),
    ]

    regions = ["North America", "Europe", "Asia-Pacific", "Latin America"]
    region_weights = [0.38, 0.28, 0.22, 0.12]
    region_discount_bias = {
        "North America": [0.42, 0.24, 0.16, 0.10, 0.05, 0.02, 0.01],
        "Europe": [0.35, 0.25, 0.18, 0.12, 0.06, 0.03, 0.01],
        "Asia-Pacific": [0.32, 0.22, 0.20, 0.13, 0.08, 0.03, 0.02],
        "Latin America": [0.16, 0.16, 0.18, 0.18, 0.15, 0.10, 0.07],
    }
    discount_levels = [0.00, 0.05, 0.10, 0.15, 0.20, 0.25, 0.30]

    months_2024 = [0.78, 0.80, 0.88, 0.90, 0.95, 1.00, 0.94, 0.96, 1.05, 1.12, 1.28, 1.38]
    months_2025 = [round(w * 1.16, 3) for w in months_2024]
    month_starts = pd.date_range("2024-01-01", "2025-12-01", freq="MS")
    month_probs = np.array(months_2024 + months_2025)
    month_probs = month_probs / month_probs.sum()

    prefixes = [
        "Apex", "Northstar", "BlueRidge", "Vertex", "Horizon", "Summit", "Beacon", "Vanguard",
        "Cobalt", "Redwood", "Pinnacle", "Silverline", "Stratos", "Keystone", "Meridian", "Cedar",
        "Atlas", "Harbor", "Pacific", "Evergreen", "Crescent", "Oakwood", "Sterling", "Quantum",
    ]
    suffixes = [
        "Systems", "Retail", "Logistics", "Solutions", "Health", "Holdings", "Labs", "Group",
        "Industries", "Partners", "Tech", "Ventures",
    ]
    customers = [f"{p} {s}" for p in prefixes for s in suffixes]

    chosen_month_indices = rng.choice(len(month_starts), size=n_rows, p=month_probs)
    order_dates = []
    for idx in chosen_month_indices:
        m_start = month_starts[idx]
        days_in_month = m_start.days_in_month
        day_offset = int(rng.integers(0, days_in_month))
        order_dates.append((m_start + pd.Timedelta(days=day_offset)).date())

    unique_order_count = int(n_rows * 0.84)
    base_ids = [f"ORD-{100001 + i}" for i in range(unique_order_count)]
    extra_ids = list(rng.choice(base_ids, size=n_rows - unique_order_count, replace=True))
    order_ids = base_ids + extra_ids
    rng.shuffle(order_ids)

    product_weights = np.array([
        0.055, 0.048, 0.052, 0.040, 0.036, 0.044,
        0.042, 0.048, 0.038, 0.025, 0.030, 0.026,
        0.050, 0.042, 0.046, 0.038, 0.054, 0.032,
        0.035, 0.032, 0.062, 0.050, 0.045, 0.030,
    ])
    product_weights = product_weights / product_weights.sum()

    rows: list[dict[str, Any]] = []
    chosen_regions = rng.choice(regions, size=n_rows, p=region_weights)
    chosen_products = rng.choice(len(catalog), size=n_rows, p=product_weights)
    chosen_customers = rng.choice(customers, size=n_rows)

    for i in range(n_rows):
        region = str(chosen_regions[i])
        category, product, base_price, base_cost = catalog[int(chosen_products[i])]
        discount = float(rng.choice(discount_levels, p=region_discount_bias[region]))
        qty = int(rng.choice([1, 2, 3, 4, 5, 6, 8, 10], p=[0.32, 0.26, 0.16, 0.10, 0.07, 0.04, 0.03, 0.02]))
        unit_price = round(base_price * float(rng.uniform(0.98, 1.02)), 2)
        cost_multiplier = 1.12 if region == "Latin America" else 1.00
        unit_cost = round(base_cost * cost_multiplier * float(rng.uniform(0.97, 1.03)), 2)

        rows.append(
            {
                "Order ID": order_ids[i],
                "Order Date": order_dates[i].isoformat(),
                "Region": region,
                "Product": product,
                "Category": category,
                "Customer": str(chosen_customers[i]),
                "Quantity": qty,
                "Unit Price": unit_price,
                "Discount": discount,
                "Cost": unit_cost,
            }
        )

    df = pd.DataFrame(rows)
    df = df.sort_values(["Order Date", "Order ID"]).reset_index(drop=True)
    return df


def seed_sqlite_from_df(df: pd.DataFrame, db_path: Path) -> Path:
    """Create/refresh a SQLite `sales` table, falling back to temp dir if target is read-only."""
    export_df = df.copy()
    if "Order Date" in export_df.columns:
        export_df["Order Date"] = pd.to_datetime(export_df["Order Date"], format="mixed", errors="coerce").dt.strftime("%Y-%m-%d")

    cols_to_export = [c for c in CANONICAL_COLUMNS if c in export_df.columns]
    try:
        with sqlite3.connect(db_path) as conn:
            export_df[cols_to_export].to_sql("sales", conn, if_exists="replace", index=False)
        return db_path
    except OSError:
        fallback_db = Path(tempfile.gettempdir()) / db_path.name
        with sqlite3.connect(fallback_db) as conn:
            export_df[cols_to_export].to_sql("sales", conn, if_exists="replace", index=False)
        return fallback_db


# ---------------------------------------------------------------------------
# Column Adaptation, Date Parsing & Data Cleaning
# ---------------------------------------------------------------------------
def _normalize_col_name(name: str) -> str:
    return re.sub(r"[_\-\s]+", " ", str(name).strip().lower())


def detect_column_mapping(columns: list[str]) -> dict[str, str]:
    """Inspect source columns and match them to the expected dashboard schema."""
    normalized_lookup = {_normalize_col_name(col): col for col in columns}
    mapping: dict[str, str] = {}
    used_sources: set[str] = set()

    for canonical in CANONICAL_COLUMNS:
        aliases = COLUMN_ALIASES.get(canonical, [canonical.lower()])
        for alias in aliases:
            norm_alias = _normalize_col_name(alias)
            if norm_alias in normalized_lookup:
                src_col = normalized_lookup[norm_alias]
                if src_col not in used_sources:
                    mapping[canonical] = src_col
                    used_sources.add(src_col)
                    break
    return mapping


def parse_order_dates(series: pd.Series) -> tuple[pd.Series, list[str]]:
    """
    Parse dates robustly across ISO, mixed US/EU strings, and Excel serial numbers.
    Returns parsed datetime Series and up to 3 sample unparseable string values.
    """
    if pd.api.types.is_datetime64_any_dtype(series):
        return series, []

    # Try mixed parsing first; also check dayfirst=True and keep whichever parses more rows
    parsed_default = pd.to_datetime(series, format="mixed", errors="coerce")
    parsed_dayfirst = pd.to_datetime(series, format="mixed", dayfirst=True, errors="coerce")
    best_parsed = parsed_dayfirst if parsed_dayfirst.notna().sum() > parsed_default.notna().sum() else parsed_default

    # Fallback for numeric Excel serial dates (e.g. 45321) when string parsing fails
    if best_parsed.notna().sum() == 0:
        numeric_vals = pd.to_numeric(series, errors="coerce")
        if numeric_vals.notna().any() and numeric_vals.dropna().between(20000, 80000).mean() > 0.8:
            best_parsed = pd.to_datetime(numeric_vals, unit="D", origin="1899-12-30", errors="coerce")

    failed_mask = best_parsed.isna() & series.notna()
    bad_samples = [str(v) for v in series[failed_mask].head(3).tolist()]
    return best_parsed, bad_samples


def adapt_and_clean_data(
    raw_df: pd.DataFrame,
    custom_mapping: dict[str, str] | None = None,
) -> tuple[pd.DataFrame, dict[str, Any], list[str]]:
    """
    Adapt arbitrary columns to canonical schema, clean dates/duplicates/missing values,
    and add calculated columns: Revenue, Profit, Month, Year.
    """
    if raw_df is None or raw_df.empty:
        raise ValueError("The loaded dataset has 0 rows.")

    notes: list[str] = []
    source_df = raw_df.copy()
    source_df.columns = [str(c).strip() for c in source_df.columns]
    raw_row_count = len(source_df)

    mapping = detect_column_mapping(list(source_df.columns))
    if custom_mapping:
        for k, v in custom_mapping.items():
            if v == "(Auto / Missing)":
                mapping.pop(k, None)
            elif v and v in source_df.columns:
                mapping[k] = v

    # Copy mapped columns cleanly by Series rather than renaming in-place to avoid duplicate-column collisions
    df = pd.DataFrame(index=source_df.index)
    for canon in CANONICAL_COLUMNS:
        src = mapping.get(canon)
        if src and src in source_df.columns:
            df[canon] = source_df[src].copy()

    # Keep unmapped source columns only for fallback derivation of Unit Price / Cost
    norm_source_cols = {_normalize_col_name(c): c for c in source_df.columns}

    if "Order Date" not in df.columns:
        raise ValueError(
            "Missing required date column (`Order Date`). "
            "Map your date column under **Column Mapping** in the sidebar."
        )

    if "Quantity" not in df.columns:
        df["Quantity"] = 1
        notes.append("Column `Quantity` missing — defaulted to `1`.")

    if "Discount" not in df.columns:
        df["Discount"] = 0.0
        notes.append("Column `Discount` missing — defaulted to `0.0`.")

    if "Unit Price" not in df.columns:
        rev_alias = next(
            (norm_source_cols[a] for a in ["revenue", "sales", "total", "total sales", "amount"] if a in norm_source_cols),
            None,
        )
        if rev_alias is not None:
            qty_tmp = pd.to_numeric(df["Quantity"], errors="coerce").replace(0, np.nan).fillna(1)
            disc_tmp = pd.to_numeric(df["Discount"], errors="coerce").fillna(0.0)
            disc_tmp = np.where((disc_tmp > 1) & (disc_tmp <= 100), disc_tmp / 100.0, disc_tmp)
            denom = np.clip(qty_tmp * (1.0 - np.clip(disc_tmp, 0.0, 0.99)), 1e-6, None)
            df["Unit Price"] = pd.to_numeric(source_df[rev_alias], errors="coerce") / denom
            notes.append(f"Derived `Unit Price` from `{rev_alias}`.")
        else:
            raise ValueError(
                "Missing required pricing column (`Unit Price`, or a `Revenue`/`Sales`/`Amount` column). "
                "Map your price column under **Column Mapping** in the sidebar."
            )

    if "Cost" not in df.columns:
        profit_alias = next(
            (norm_source_cols[a] for a in ["profit", "net profit", "margin"] if a in norm_source_cols),
            None,
        )
        if profit_alias is not None:
            qty_tmp = pd.to_numeric(df["Quantity"], errors="coerce").replace(0, np.nan).fillna(1)
            disc_tmp = pd.to_numeric(df["Discount"], errors="coerce").fillna(0.0)
            disc_tmp = np.where((disc_tmp > 1) & (disc_tmp <= 100), disc_tmp / 100.0, disc_tmp)
            est_rev = qty_tmp * pd.to_numeric(df["Unit Price"], errors="coerce") * (1.0 - np.clip(disc_tmp, 0.0, 0.99))
            df["Cost"] = (est_rev - pd.to_numeric(source_df[profit_alias], errors="coerce")) / qty_tmp
            notes.append(f"Derived `Cost` from `{profit_alias}`.")
        else:
            df["Cost"] = 0.0
            notes.append("Column `Cost` missing — defaulted to `0.0`.")

    for text_col in ["Region", "Product", "Category", "Customer"]:
        if text_col not in df.columns:
            df[text_col] = "Unspecified"
            notes.append(f"Column `{text_col}` missing — labeled `Unspecified`.")

    # 1) Parse dates and fail with clear feedback if none parse
    parsed_dates, bad_date_samples = parse_order_dates(df["Order Date"])
    df["Order Date"] = parsed_dates
    invalid_dates = int(df["Order Date"].isna().sum())
    df = df.dropna(subset=["Order Date"]).copy()
    if df.empty:
        sample_hint = f" Sample unparseable values: {bad_date_samples}" if bad_date_samples else ""
        raise ValueError(
            f"Could not parse any valid dates in `Order Date` ({invalid_dates:,} invalid rows).{sample_hint}"
        )

    # 2) Drop exact duplicates before synthesizing missing Order IDs
    before_dedup = len(df)
    df = df.drop_duplicates().copy()
    duplicates_removed = before_dedup - len(df)

    if "Order ID" not in df.columns:
        df["Order ID"] = [f"ORD-{i + 1:05d}" for i in range(len(df))]
        notes.append("Column `Order ID` missing — generated sequential IDs.")

    # 3) Handle missing values in text and numeric columns
    missing_filled = 0
    for text_col in ["Order ID", "Region", "Product", "Category", "Customer"]:
        orig_na = df[text_col].isna()
        cleaned = df[text_col].fillna("").astype(str).str.strip()
        empty_mask = orig_na | cleaned.str.lower().isin(["", "nan", "none", "null", "<na>"])
        missing_filled += int(empty_mask.sum())
        df[text_col] = cleaned
        if text_col == "Order ID":
            df.loc[empty_mask, text_col] = [f"ORD-AUTO-{idx}" for idx in df.index[empty_mask]]
        else:
            df.loc[empty_mask, text_col] = "Unknown"

    for num_col in ["Quantity", "Unit Price", "Discount", "Cost"]:
        df[num_col] = pd.to_numeric(df[num_col], errors="coerce")

    missing_filled += int(df[["Quantity", "Unit Price", "Discount", "Cost"]].isna().sum().sum())

    # Normalize percentage discounts (e.g. 15 -> 0.15) safely even if occasional outliers exist
    df["Discount"] = df["Discount"].fillna(0.0)
    pct_like = df["Discount"] > 1.0
    if pct_like.any() and (df.loc[pct_like, "Discount"] <= 100.0).mean() >= 0.8:
        df["Discount"] = np.where(df["Discount"] > 1.0, df["Discount"] / 100.0, df["Discount"])
        notes.append("Normalized `Discount` from percentage (0–100) to decimal (0–1).")
    df["Discount"] = df["Discount"].clip(lower=0.0, upper=0.99)

    df["Quantity"] = df["Quantity"].fillna(1).clip(lower=1)
    unit_price_median = df["Unit Price"].median(skipna=True)
    df["Unit Price"] = df["Unit Price"].fillna(0.0 if pd.isna(unit_price_median) else unit_price_median).clip(lower=0.0)
    cost_median = df["Cost"].median(skipna=True)
    df["Cost"] = df["Cost"].fillna(0.0 if pd.isna(cost_median) else cost_median).clip(lower=0.0)

    # 4) Calculated columns
    df["Revenue"] = df["Quantity"] * df["Unit Price"] * (1.0 - df["Discount"])
    df["Profit"] = df["Revenue"] - df["Quantity"] * df["Cost"]
    df["Month"] = df["Order Date"].dt.to_period("M").astype(str)
    df["Year"] = df["Order Date"].dt.year.astype(int)

    df = df.sort_values("Order Date").reset_index(drop=True)

    stats = {
        "raw_rows": raw_row_count,
        "invalid_dates_dropped": invalid_dates,
        "duplicates_removed": duplicates_removed,
        "missing_values_handled": missing_filled,
        "final_rows": len(df),
    }
    return df, stats, notes


# ---------------------------------------------------------------------------
# Cached Data Loaders & SQLite Runner
# ---------------------------------------------------------------------------
@st.cache_data(show_spinner=False)
def load_csv_or_excel(file_bytes: bytes | None, file_name: str, local_path: str | None = None) -> pd.DataFrame:
    if file_bytes is not None:
        ext = Path(file_name).suffix.lower()
        buf = BytesIO(file_bytes)
        if ext in [".xlsx", ".xls"]:
            return pd.read_excel(buf)
        return pd.read_csv(buf)

    assert local_path is not None
    ext = Path(local_path).suffix.lower()
    if ext in [".xlsx", ".xls"]:
        return pd.read_excel(local_path)
    return pd.read_csv(local_path)


def run_sqlite_query(db_path: Path, query: str) -> pd.DataFrame:
    clean_sql = query.strip().rstrip(";")
    if not clean_sql:
        raise ValueError("SQL query cannot be empty.")
    first_keyword = clean_sql.split(None, 1)[0].upper()
    if first_keyword not in {"SELECT", "WITH", "PRAGMA"}:
        raise ValueError("Only read-only SELECT, WITH, or PRAGMA queries are permitted.")
    if ";" in clean_sql:
        raise ValueError("Multiple SQL statements are not allowed.")
    if not db_path.exists():
        raise FileNotFoundError(f"SQLite database not found at `{db_path}`.")

    uri = f"file:{db_path.as_posix()}?mode=ro"
    with sqlite3.connect(uri, uri=True) as conn:
        return pd.read_sql_query(clean_sql, conn)


# ---------------------------------------------------------------------------
# KPI, Period Comparison & Deep Dive Calculations
# ---------------------------------------------------------------------------
def compute_kpis(df: pd.DataFrame) -> dict[str, float]:
    """Calculate core revenue, profit, margin, order count, and average order value."""
    if df.empty:
        return {
            "total_revenue": 0.0,
            "total_profit": 0.0,
            "profit_margin_pct": 0.0,
            "total_orders": 0,
            "aov": 0.0,
        }

    # KPI 1: Total Revenue = Sum of line-item Revenue (Quantity * Unit Price * (1 - Discount))
    total_revenue = float(df["Revenue"].sum())

    # KPI 2: Total Profit = Sum of line-item Profit (Revenue - Quantity * Cost)
    total_profit = float(df["Profit"].sum())

    # KPI 3: Profit Margin % = (Total Profit / Total Revenue) * 100
    profit_margin_pct = (total_profit / total_revenue * 100.0) if total_revenue != 0 else 0.0

    # KPI 4: Total Orders = Count of distinct Order IDs across filtered rows
    total_orders = int(df["Order ID"].nunique())

    # KPI 5: Average Order Value (AOV) = Total Revenue / Total Orders
    aov = (total_revenue / total_orders) if total_orders > 0 else 0.0

    return {
        "total_revenue": total_revenue,
        "total_profit": total_profit,
        "profit_margin_pct": profit_margin_pct,
        "total_orders": total_orders,
        "aov": aov,
    }


def _pct_delta(current: float, previous: float) -> float | None:
    if previous == 0:
        return None
    return (current - previous) / abs(previous) * 100.0


def format_delta(val: float | None, suffix: str = "%") -> str | None:
    if val is None or pd.isna(val):
        return None
    return f"{val:+.1f}{suffix}"


def _build_kpi_deltas(after_kpis: dict[str, float], before_kpis: dict[str, float]) -> dict[str, str | None]:
    return {
        "total_revenue": format_delta(_pct_delta(after_kpis["total_revenue"], before_kpis["total_revenue"]), "%"),
        "total_profit": format_delta(_pct_delta(after_kpis["total_profit"], before_kpis["total_profit"]), "%"),
        "profit_margin_pct": format_delta(after_kpis["profit_margin_pct"] - before_kpis["profit_margin_pct"], " pp"),
        "total_orders": format_delta(_pct_delta(float(after_kpis["total_orders"]), float(before_kpis["total_orders"])), "%"),
        "aov": format_delta(_pct_delta(after_kpis["aov"], before_kpis["aov"]), "%"),
    }


def compute_period_comparison(
    full_df: pd.DataFrame,
    start_date: date,
    end_date: date,
    regions: list[str],
    categories: list[str],
    products: list[str],
) -> tuple[dict[str, float], dict[str, str | None], str]:
    """
    Compute filtered KPIs and deltas vs. the immediately preceding equal-length period.
    Falls back to comparing the 2nd half vs. 1st half when no prior history precedes start_date.
    """
    dim_mask = (
        full_df["Region"].isin(regions)
        & full_df["Category"].isin(categories)
        & full_df["Product"].isin(products)
    )
    dim_df = full_df[dim_mask]
    cur_df = dim_df[(dim_df["Order Date"].dt.date >= start_date) & (dim_df["Order Date"].dt.date <= end_date)]
    cur_kpis = compute_kpis(cur_df)

    empty_deltas: dict[str, str | None] = {
        k: None for k in ["total_revenue", "total_profit", "profit_margin_pct", "total_orders", "aov"]
    }
    if cur_df.empty:
        return cur_kpis, empty_deltas, "No matching orders in selected range"

    span_days = (end_date - start_date).days + 1
    prev_end = start_date - timedelta(days=1)
    prev_start = prev_end - timedelta(days=span_days - 1)
    prev_df = dim_df[(dim_df["Order Date"].dt.date >= prev_start) & (dim_df["Order Date"].dt.date <= prev_end)]

    if not prev_df.empty:
        return (
            cur_kpis,
            _build_kpi_deltas(cur_kpis, compute_kpis(prev_df)),
            f"Deltas vs. prior {span_days}-day window ({prev_start:%b %d, %Y} – {prev_end:%b %d, %Y})",
        )

    if span_days >= 2:
        half_days = span_days // 2
        first_end = start_date + timedelta(days=half_days - 1)
        second_start = first_end + timedelta(days=1)
        first_half = cur_df[cur_df["Order Date"].dt.date <= first_end]
        second_half = cur_df[cur_df["Order Date"].dt.date >= second_start]
        if not first_half.empty and not second_half.empty:
            return (
                cur_kpis,
                _build_kpi_deltas(compute_kpis(second_half), compute_kpis(first_half)),
                f"2nd half ({second_start:%b %d, %Y} – {end_date:%b %d, %Y}) vs. 1st half ({start_date:%b %d, %Y} – {first_end:%b %d, %Y}) — no prior history before {start_date:%b %d, %Y}",
            )

    return cur_kpis, empty_deltas, "No prior period data available for comparison"


def compute_growth_series(df: pd.DataFrame) -> pd.DataFrame:
    """Compute monthly Revenue along with Month-over-Month % and Year-over-Year % growth."""
    if df.empty:
        return pd.DataFrame(columns=["Month", "Revenue", "Profit", "MoM %", "YoY %"])

    monthly = (
        df.groupby("Month", as_index=False)
        .agg(Revenue=("Revenue", "sum"), Profit=("Profit", "sum"))
        .sort_values("Month")
        .reset_index(drop=True)
    )
    monthly["MoM %"] = monthly["Revenue"].pct_change() * 100.0

    # Match each YYYY-MM to the exact same calendar month in Year - 1
    rev_lookup = dict(zip(monthly["Month"], monthly["Revenue"]))
    yoy_vals: list[float] = []
    for _, row in monthly.iterrows():
        yr_str, mo_str = row["Month"].split("-")
        prev_key = f"{int(yr_str) - 1}-{mo_str}"
        prev_rev = rev_lookup.get(prev_key)
        if prev_rev and prev_rev > 0:
            yoy_vals.append((row["Revenue"] - prev_rev) / prev_rev * 100.0)
        else:
            yoy_vals.append(np.nan)
    monthly["YoY %"] = yoy_vals
    return monthly


def compute_top_customers(df: pd.DataFrame, top_n: int = 10) -> pd.DataFrame:
    """Return top N customers ranked by filtered Revenue."""
    if df.empty:
        return pd.DataFrame(columns=["Customer", "Revenue", "Profit", "Orders", "Margin %"])

    cust = (
        df.groupby("Customer", as_index=False)
        .agg(Revenue=("Revenue", "sum"), Profit=("Profit", "sum"), Orders=("Order ID", "nunique"))
        .sort_values("Revenue", ascending=False)
        .head(top_n)
        .sort_values("Revenue", ascending=True)
    )
    cust["Margin %"] = np.where(cust["Revenue"] != 0, cust["Profit"] / cust["Revenue"] * 100.0, 0.0)
    return cust


def compute_category_month_matrix(df: pd.DataFrame) -> pd.DataFrame:
    """Pivot filtered revenue into a Category x Month matrix sorted chronologically."""
    if df.empty:
        return pd.DataFrame()
    pivot = df.pivot_table(
        index="Category",
        columns="Month",
        values="Revenue",
        aggfunc="sum",
        fill_value=0.0,
    )
    pivot = pivot.reindex(sorted(pivot.columns), axis=1)
    return pivot


def compute_revenue_forecast(df: pd.DataFrame, horizon: int = 3) -> tuple[pd.DataFrame, pd.DataFrame, float | None]:
    """
    Fit a linear regression trend on monthly historical Revenue and project `horizon` future months.
    Returns (historical_df, forecast_df, monthly_slope).
    """
    if df.empty:
        return pd.DataFrame(columns=["Month", "Revenue"]), pd.DataFrame(columns=["Month", "Revenue"]), None

    hist = (
        df.groupby("Month", as_index=False)["Revenue"]
        .sum()
        .sort_values("Month")
        .reset_index(drop=True)
    )
    if len(hist) < 2:
        return hist, pd.DataFrame(columns=["Month", "Revenue"]), None

    x_idx = np.arange(len(hist), dtype=float)
    y_vals = hist["Revenue"].to_numpy(dtype=float)
    slope, intercept = np.polyfit(x_idx, y_vals, 1)

    last_period = pd.Period(hist["Month"].iloc[-1], freq="M")
    future_rows: list[dict[str, Any]] = []
    for step in range(1, horizon + 1):
        fut_month = str(last_period + step)
        pred_rev = max(0.0, float(slope * (len(hist) - 1 + step) + intercept))
        future_rows.append({"Month": fut_month, "Revenue": pred_rev})

    forecast_df = pd.DataFrame(future_rows)
    return hist, forecast_df, float(slope)


# ---------------------------------------------------------------------------
# Automated Business Insights
# ---------------------------------------------------------------------------
def generate_business_insights(df: pd.DataFrame) -> list[tuple[str, str]]:
    """Produce 5 plain-English insights dynamically from the filtered dataset."""
    if df.empty:
        return [("No Data", "Adjust your sidebar filters to display business insights.")]

    insights: list[tuple[str, str]] = []

    monthly = (
        df.groupby("Month", as_index=False)
        .agg(Revenue=("Revenue", "sum"), Profit=("Profit", "sum"))
        .sort_values("Month")
    )
    if len(monthly) >= 2:
        best_m = monthly.loc[monthly["Revenue"].idxmax()]
        worst_m = monthly.loc[monthly["Revenue"].idxmin()]
        insights.append(
            (
                "Best & Worst Month",
                f"<strong>{best_m['Month']}</strong> led revenue at <strong>${best_m['Revenue']:,.0f}</strong> "
                f"(profit ${best_m['Profit']:,.0f}), whereas <strong>{worst_m['Month']}</strong> was the softest "
                f"at <strong>${worst_m['Revenue']:,.0f}</strong>.",
            )
        )
    else:
        only_m = monthly.iloc[0]
        insights.append(
            (
                "Single-Month Selection",
                f"Filtered view covers <strong>{only_m['Month']}</strong> with "
                f"<strong>${only_m['Revenue']:,.0f}</strong> in revenue and <strong>${only_m['Profit']:,.0f}</strong> in profit.",
            )
        )

    prod_rev = df.groupby("Product", as_index=False)["Revenue"].sum().sort_values("Revenue", ascending=False)
    total_rev = float(df["Revenue"].sum())
    top_prod = prod_rev.iloc[0]
    top_share = (top_prod["Revenue"] / total_rev * 100.0) if total_rev > 0 else 0.0
    insights.append(
        (
            "Top Revenue Driver",
            f"<strong>{top_prod['Product']}</strong> generated <strong>${top_prod['Revenue']:,.0f}</strong>, "
            f"accounting for <strong>{top_share:.1f}%</strong> of total filtered revenue.",
        )
    )

    reg_agg = df.groupby("Region", as_index=False).agg(Revenue=("Revenue", "sum"), Profit=("Profit", "sum"))
    reg_agg["MarginPct"] = np.where(reg_agg["Revenue"] != 0, reg_agg["Profit"] / reg_agg["Revenue"] * 100.0, 0.0)
    low_reg = reg_agg.sort_values("MarginPct", ascending=True).iloc[0]
    high_reg = reg_agg.sort_values("MarginPct", ascending=False).iloc[0]
    if len(reg_agg) > 1:
        insights.append(
            (
                "Lowest-Margin Region",
                f"<strong>{low_reg['Region']}</strong> posted the lowest profit margin at "
                f"<strong>{low_reg['MarginPct']:.1f}%</strong> (${low_reg['Profit']:,.0f} profit on "
                f"${low_reg['Revenue']:,.0f} revenue), trailing <strong>{high_reg['Region']}</strong> ({high_reg['MarginPct']:.1f}%).",
            )
        )
    else:
        insights.append(
            (
                "Regional Margin",
                f"Selected region <strong>{low_reg['Region']}</strong> achieved a "
                f"<strong>{low_reg['MarginPct']:.1f}%</strong> profit margin.",
            )
        )

    yearly = df.groupby("Year", as_index=False).agg(Revenue=("Revenue", "sum"), Months=("Month", "nunique")).sort_values("Year")
    if len(yearly) >= 2:
        prev_yr = yearly.iloc[-2]
        curr_yr = yearly.iloc[-1]
        yoy_pct = ((curr_yr["Revenue"] - prev_yr["Revenue"]) / prev_yr["Revenue"] * 100.0) if prev_yr["Revenue"] > 0 else 0.0
        direction = "grew" if yoy_pct >= 0 else "declined"
        partial_note = ""
        if curr_yr["Months"] < prev_yr["Months"]:
            partial_note = f" (note: {int(curr_yr['Year'])} covers {int(curr_yr['Months'])} mos vs {int(prev_yr['Months'])} mos)"
        insights.append(
            (
                "Year-over-Year Growth",
                f"Revenue {direction} <strong>{yoy_pct:+.1f}%</strong> from <strong>{int(prev_yr['Year'])}</strong> "
                f"(${prev_yr['Revenue']:,.0f}) to <strong>{int(curr_yr['Year'])}</strong> (${curr_yr['Revenue']:,.0f}){partial_note}.",
            )
        )
    else:
        only_yr = yearly.iloc[0]
        insights.append(
            (
                "Year-over-Year Scope",
                f"Only <strong>{int(only_yr['Year'])}</strong> is present in the active date filter; "
                "widen the date range across multiple years to compute YoY growth.",
            )
        )

    high_disc = df[df["Discount"] >= 0.20]
    low_disc = df[df["Discount"] < 0.20]
    no_disc = df[df["Discount"] == 0]
    any_disc = df[df["Discount"] > 0]
    corr = df["Discount"].corr(df["Profit"]) if df["Discount"].nunique() > 1 and df["Profit"].nunique() > 1 else None

    if not high_disc.empty and not low_disc.empty:
        high_margin = (high_disc["Profit"].sum() / high_disc["Revenue"].sum() * 100.0) if high_disc["Revenue"].sum() > 0 else 0.0
        low_margin = (low_disc["Profit"].sum() / low_disc["Revenue"].sum() * 100.0) if low_disc["Revenue"].sum() > 0 else 0.0
        loss_orders = int((high_disc["Profit"] < 0).sum())
        insights.append(
            (
                "Discount Impact on Profit",
                f"Orders with <strong>≥20% discount</strong> averaged a <strong>{high_margin:.1f}%</strong> margin "
                f"vs. <strong>{low_margin:.1f}%</strong> below 20% ({loss_orders:,} heavily discounted line items were unprofitable"
                + (f"; discount–profit correlation <strong>r = {corr:.2f}</strong>" if corr is not None else "")
                + ").",
            )
        )
    elif not no_disc.empty and not any_disc.empty:
        m_none = (no_disc["Profit"].sum() / no_disc["Revenue"].sum() * 100.0) if no_disc["Revenue"].sum() > 0 else 0.0
        m_disc = (any_disc["Profit"].sum() / any_disc["Revenue"].sum() * 100.0) if any_disc["Revenue"].sum() > 0 else 0.0
        insights.append(
            (
                "Discount Impact on Profit",
                f"Discounted orders returned a <strong>{m_disc:.1f}%</strong> profit margin compared to "
                f"<strong>{m_none:.1f}%</strong> on full-price orders.",
            )
        )
    else:
        avg_disc = float(df["Discount"].mean() * 100.0)
        insights.append(
            (
                "Discount Impact on Profit",
                f"Filtered orders carry an average discount of <strong>{avg_disc:.1f}%</strong> with an overall "
                f"<strong>{(df['Profit'].sum() / total_rev * 100.0) if total_rev else 0:.1f}%</strong> margin.",
            )
        )

    return insights


# ---------------------------------------------------------------------------
# Chart Layout & Tab Renderers
# ---------------------------------------------------------------------------
def apply_chart_layout(
    fig: go.Figure,
    dark_mode: bool,
    height: int = 390,
    margin: dict[str, int] | None = None,
) -> go.Figure:
    t = THEME_CONFIGS["dark" if dark_mode else "light"]
    fig.update_layout(
        template=t["plotly_template"],
        height=height,
        margin=margin or dict(l=16, r=24, t=42, b=24),
        title_font=dict(size=13, color=t["text"]),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(size=12, color=t["text"]),
        hoverlabel=dict(font_size=12),
    )
    return fig


def render_overview_tab(filtered_df: pd.DataFrame, dark_mode: bool) -> None:
    """Render the Overview tab: 2-column chart grid, business insights, and order table."""
    if filtered_df.empty:
        st.info(
            "No orders match the current sidebar filters. Try widening the date range, "
            "selecting additional regions/categories/products, or clicking **Reset filters**."
        )
        return

    grid_color = THEME_CONFIGS["dark" if dark_mode else "light"]["grid"]

    # Row 1: Monthly Trend (with Revenue/Profit toggle) | Top 10 Products by Revenue
    row1_col1, row1_col2 = st.columns(2, gap="large")

    with row1_col1:
        st.subheader("Monthly Performance Trend")
        trend_metric = st.radio(
            "Display metric",
            options=["Revenue", "Profit"],
            horizontal=True,
            key="monthly_trend_toggle",
        )

        monthly_df = (
            filtered_df.groupby("Month", as_index=False)
            .agg(Revenue=("Revenue", "sum"), Profit=("Profit", "sum"), Orders=("Order ID", "nunique"))
            .sort_values("Month")
        )
        line_color = PRIMARY_COLOR if trend_metric == "Revenue" else PROFIT_COLOR
        fig_trend = px.line(
            monthly_df,
            x="Month",
            y=trend_metric,
            markers=True,
            title=f"Monthly {trend_metric} Trend",
            hover_data={"Orders": ":,", "Revenue": ":$,.0f", "Profit": ":$,.0f"},
        )
        fig_trend.update_traces(line=dict(color=line_color, width=3), marker=dict(size=7, color=line_color))
        fig_trend.update_yaxes(tickprefix="$", separatethousands=True, gridcolor=grid_color)
        fig_trend.update_xaxes(type="category", nticks=7, title=None, tickangle=-30, showgrid=False, automargin=True)
        st.plotly_chart(
            apply_chart_layout(fig_trend, dark_mode, height=380, margin=dict(l=16, r=20, t=42, b=52)),
            width="stretch",
            theme=None,
        )

    with row1_col2:
        st.subheader("Top 10 Products by Revenue")
        st.caption("Ranked by filtered net revenue (after discounts).")
        top_products = (
            filtered_df.groupby("Product", as_index=False)
            .agg(Revenue=("Revenue", "sum"), Profit=("Profit", "sum"), Quantity=("Quantity", "sum"))
            .sort_values("Revenue", ascending=False)
            .head(10)
            .sort_values("Revenue", ascending=True)
        )
        top_products["ShortProduct"] = top_products["Product"].map(
            lambda p: p if len(p) <= 22 else f"{p[:20].rstrip()}…"
        )
        fig_products = px.bar(
            top_products,
            x="Revenue",
            y="ShortProduct",
            orientation="h",
            title="Top 10 Products (USD)",
            text=top_products["Revenue"].map(lambda v: f"${v:,.0f}"),
            custom_data=["Product", "Profit", "Quantity"],
            color_discrete_sequence=[PRIMARY_COLOR],
        )
        fig_products.update_traces(
            textposition="outside",
            cliponaxis=False,
            textfont=dict(size=11),
            hovertemplate="<b>%{customdata[0]}</b><br>Revenue: $%{x:,.0f}<br>Profit: $%{customdata[1]:,.0f}<br>Quantity: %{customdata[2]:,}<extra></extra>",
        )
        max_prod_rev = float(top_products["Revenue"].max()) if not top_products.empty else 0.0
        fig_products.update_xaxes(
            tickprefix="$",
            separatethousands=True,
            nticks=5,
            gridcolor=grid_color,
            title=None,
            range=[0, max_prod_rev * 1.40] if max_prod_rev > 0 else None,
        )
        fig_products.update_yaxes(title=None, automargin=True, tickfont=dict(size=10.5))
        st.plotly_chart(
            apply_chart_layout(fig_products, dark_mode, height=380, margin=dict(l=14, r=36, t=42, b=24)),
            width="stretch",
            theme=None,
        )

    # Row 2: Revenue by Region | Revenue Share by Category (Donut)
    row2_col1, row2_col2 = st.columns(2, gap="large")

    with row2_col1:
        st.subheader("Revenue by Region")
        region_df = (
            filtered_df.groupby("Region", as_index=False)
            .agg(Revenue=("Revenue", "sum"), Profit=("Profit", "sum"), Orders=("Order ID", "nunique"))
            .sort_values("Revenue", ascending=False)
        )
        region_df["Margin %"] = np.where(region_df["Revenue"] != 0, region_df["Profit"] / region_df["Revenue"] * 100.0, 0.0)

        fig_region = px.bar(
            region_df,
            x="Region",
            y="Revenue",
            color="Region",
            color_discrete_sequence=PALETTE,
            text=region_df["Revenue"].map(lambda v: f"${v:,.0f}"),
            hover_data={"Profit": ":$,.0f", "Margin %": ":.1f", "Orders": ":,"},
            title="Revenue by Region (USD)",
        )
        fig_region.update_traces(textposition="outside", cliponaxis=False, textfont=dict(size=11))
        fig_region.update_layout(showlegend=False)
        max_reg_rev = float(region_df["Revenue"].max()) if not region_df.empty else 0.0
        fig_region.update_yaxes(
            tickprefix="$",
            separatethousands=True,
            gridcolor=grid_color,
            title=None,
            range=[0, max_reg_rev * 1.20] if max_reg_rev > 0 else None,
        )
        fig_region.update_xaxes(title=None, automargin=True)
        st.plotly_chart(
            apply_chart_layout(fig_region, dark_mode, height=390, margin=dict(l=16, r=24, t=42, b=36)),
            width="stretch",
            theme=None,
        )

    with row2_col2:
        st.subheader("Revenue Share by Category")
        cat_df = (
            filtered_df.groupby("Category", as_index=False)
            .agg(Revenue=("Revenue", "sum"), Profit=("Profit", "sum"))
            .sort_values("Revenue", ascending=False)
        )
        fig_cat = px.pie(
            cat_df,
            names="Category",
            values="Revenue",
            hole=0.55,
            color="Category",
            color_discrete_sequence=PALETTE,
            custom_data=["Profit"],
            title="Category Revenue Share",
        )
        fig_cat.update_traces(
            textposition="inside",
            textinfo="percent",
            pull=0.02,
            hovertemplate="<b>%{label}</b><br>Revenue: $%{value:,.0f} (%{percent})<br>Profit: $%{customdata[0]:,.0f}<extra></extra>",
        )
        fig_cat.update_layout(
            annotations=[
                dict(
                    text=f"${cat_df['Revenue'].sum():,.0f}<br><span style='font-size:11px'>Total</span>",
                    x=0.5,
                    y=0.5,
                    font_size=15,
                    showarrow=False,
                )
            ],
            legend=dict(orientation="h", yanchor="top", y=-0.04, xanchor="center", x=0.5, font=dict(size=11)),
        )
        st.plotly_chart(
            apply_chart_layout(fig_cat, dark_mode, height=390, margin=dict(l=16, r=16, t=42, b=68)),
            width="stretch",
            theme=None,
        )

    # Row 3: Discount vs Profit Scatter | Auto-Generated Business Insights
    row3_col1, row3_col2 = st.columns(2, gap="large")

    with row3_col1:
        st.subheader("Discount vs. Profit Analysis")
        scatter_df = filtered_df.copy()
        scatter_df["Discount %"] = scatter_df["Discount"] * 100.0
        if len(scatter_df) > 2500:
            scatter_plot_df = scatter_df.sample(n=2500, random_state=42)
            scatter_title = "Profit by Discount % (2.5k pts)"
        else:
            scatter_plot_df = scatter_df
            scatter_title = "Profit by Discount %"

        fig_scatter = px.scatter(
            scatter_plot_df,
            x="Discount %",
            y="Profit",
            color="Category",
            color_discrete_sequence=PALETTE,
            opacity=0.65,
            hover_data={
                "Product": True,
                "Region": True,
                "Revenue": ":$,.2f",
                "Profit": ":$,.2f",
                "Discount %": ":.1f",
            },
            title=scatter_title,
        )
        fig_scatter.add_hline(
            y=0,
            line_dash="dash",
            line_color=DANGER_COLOR,
            annotation_text="$0 Breakeven",
            annotation_position="bottom right",
        )
        fig_scatter.update_xaxes(ticksuffix="%", gridcolor=grid_color)
        fig_scatter.update_yaxes(tickprefix="$", separatethousands=True, gridcolor=grid_color)
        fig_scatter.update_layout(
            legend=dict(orientation="h", yanchor="top", y=-0.24, xanchor="center", x=0.5, title_text="", font=dict(size=11))
        )
        st.plotly_chart(
            apply_chart_layout(fig_scatter, dark_mode, height=450, margin=dict(l=16, r=24, t=42, b=96)),
            width="stretch",
            theme=None,
        )

    with row3_col2:
        st.subheader("💡 Automated Business Insights")
        insights = generate_business_insights(filtered_df)
        for title, body in insights:
            st.markdown(
                f"""
                <div class="insight-card">
                    <div class="insight-title">{title}</div>
                    <div>{body}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )

    st.divider()

    # Bottom Section: Filtered Data Table + CSV Download
    tbl_left, tbl_right = st.columns([0.52, 0.48])
    with tbl_left:
        st.subheader("📋 Filtered Orders Data")
        st.caption(f"Displaying {len(filtered_df):,} matching records (sorted newest first).")
    with tbl_right:
        csv_bytes = filtered_df.to_csv(index=False).encode("utf-8")
        st.download_button(
            label="⬇️ Download filtered data as CSV",
            data=csv_bytes,
            file_name="filtered_sales_data.csv",
            mime="text/csv",
            width="stretch",
        )

    display_df = filtered_df.sort_values("Order Date", ascending=False).copy()
    display_df["Discount %"] = display_df["Discount"] * 100.0
    display_cols = [
        "Order ID",
        "Order Date",
        "Region",
        "Category",
        "Product",
        "Customer",
        "Quantity",
        "Unit Price",
        "Discount %",
        "Cost",
        "Revenue",
        "Profit",
        "Month",
        "Year",
    ]
    st.dataframe(
        display_df[display_cols],
        width="stretch",
        hide_index=True,
        height=380,
        column_config={
            "Order Date": st.column_config.DateColumn("Order Date", format="YYYY-MM-DD"),
            "Quantity": st.column_config.NumberColumn("Qty", format="%d"),
            "Unit Price": st.column_config.NumberColumn("Unit Price", format="$%.2f"),
            "Discount %": st.column_config.NumberColumn("Discount", format="%.1f%%"),
            "Cost": st.column_config.NumberColumn("Unit Cost", format="$%.2f"),
            "Revenue": st.column_config.NumberColumn("Revenue", format="$%.2f"),
            "Profit": st.column_config.NumberColumn("Profit", format="$%.2f"),
            "Year": st.column_config.NumberColumn("Year", format="%d"),
        },
    )


def render_deep_dive_tab(filtered_df: pd.DataFrame, dark_mode: bool) -> None:
    """Render the Deep Dive tab: MoM/YoY growth, Top 10 Customers, Category Heatmap, and 3-month Forecast."""
    if filtered_df.empty:
        st.info(
            "No orders match the current sidebar filters. Adjust your filters or click **Reset filters** "
            "to inspect growth trends, top customers, category heatmaps, and forecasts."
        )
        return

    t = THEME_CONFIGS["dark" if dark_mode else "light"]
    grid_color = t["grid"]
    growth_df = compute_growth_series(filtered_df)

    # Row 1: MoM Growth % | YoY Growth %
    dd_r1_c1, dd_r1_c2 = st.columns(2, gap="large")

    with dd_r1_c1:
        st.subheader("Month-over-Month Growth %")
        mom_df = growth_df.dropna(subset=["MoM %"]).copy()
        if mom_df.empty:
            st.info("Select a date range spanning at least 2 months to display Month-over-Month growth.")
        else:
            mom_colors = [PROFIT_COLOR if v >= 0 else DANGER_COLOR for v in mom_df["MoM %"]]
            fig_mom = go.Figure(
                go.Bar(
                    x=mom_df["Month"],
                    y=mom_df["MoM %"],
                    marker_color=mom_colors,
                    text=[f"{v:+.1f}%" for v in mom_df["MoM %"]],
                    textposition="outside",
                    cliponaxis=False,
                    customdata=mom_df["Revenue"],
                    hovertemplate="<b>%{x}</b><br>MoM Growth: %{y:+.1f}%<br>Revenue: $%{customdata:,.0f}<extra></extra>",
                )
            )
            fig_mom.add_hline(y=0, line_width=1, line_color=t["muted"])
            min_m, max_m = float(mom_df["MoM %"].min()), float(mom_df["MoM %"].max())
            pad = max(abs(min_m), abs(max_m), 5.0) * 0.25
            fig_mom.update_yaxes(
                ticksuffix="%",
                gridcolor=grid_color,
                range=[min(0.0, min_m) - pad, max(0.0, max_m) + pad],
            )
            fig_mom.update_xaxes(type="category", nticks=6, tickangle=-30, showgrid=False, automargin=True)
            fig_mom.update_layout(title="MoM Revenue Growth %")
            st.plotly_chart(
                apply_chart_layout(fig_mom, dark_mode, height=380, margin=dict(l=16, r=20, t=42, b=52)),
                width="stretch",
                theme=None,
            )

    with dd_r1_c2:
        st.subheader("Year-over-Year Growth %")
        yoy_df = growth_df.dropna(subset=["YoY %"]).copy()
        if yoy_df.empty:
            st.info("Widen filters across at least 2 years with overlapping months to view Year-over-Year growth %.")
        else:
            yoy_colors = [PRIMARY_COLOR if v >= 0 else DANGER_COLOR for v in yoy_df["YoY %"]]
            fig_yoy = go.Figure(
                go.Bar(
                    x=yoy_df["Month"],
                    y=yoy_df["YoY %"],
                    marker_color=yoy_colors,
                    text=[f"{v:+.1f}%" for v in yoy_df["YoY %"]],
                    textposition="outside",
                    cliponaxis=False,
                    customdata=yoy_df["Revenue"],
                    hovertemplate="<b>%{x}</b><br>YoY Growth: %{y:+.1f}%<br>Revenue: $%{customdata:,.0f}<extra></extra>",
                )
            )
            fig_yoy.add_hline(y=0, line_width=1, line_color=t["muted"])
            min_y, max_y = float(yoy_df["YoY %"].min()), float(yoy_df["YoY %"].max())
            pad_y = max(abs(min_y), abs(max_y), 5.0) * 0.25
            fig_yoy.update_yaxes(
                ticksuffix="%",
                gridcolor=grid_color,
                range=[min(0.0, min_y) - pad_y, max(0.0, max_y) + pad_y],
            )
            fig_yoy.update_xaxes(type="category", nticks=6, tickangle=-30, showgrid=False, automargin=True)
            fig_yoy.update_layout(title="YoY Revenue Growth %")
            st.plotly_chart(
                apply_chart_layout(fig_yoy, dark_mode, height=380, margin=dict(l=16, r=20, t=42, b=52)),
                width="stretch",
                theme=None,
            )

    # Row 2: Top 10 Customers by Revenue | Category-by-Month Revenue Heatmap
    dd_r2_c1, dd_r2_c2 = st.columns(2, gap="large")

    with dd_r2_c1:
        st.subheader("Top 10 Customers by Revenue")
        top_cust = compute_top_customers(filtered_df, top_n=10)
        fig_cust = px.bar(
            top_cust,
            x="Revenue",
            y="Customer",
            orientation="h",
            title="Top 10 Customers (USD)",
            text=top_cust["Revenue"].map(lambda v: f"${v:,.0f}"),
            hover_data={"Profit": ":$,.0f", "Margin %": ":.1f", "Orders": ":,"},
            color_discrete_sequence=["#0EA5E9"],
        )
        fig_cust.update_traces(textposition="outside", cliponaxis=False, textfont=dict(size=11))
        max_cust_rev = float(top_cust["Revenue"].max()) if not top_cust.empty else 0.0
        fig_cust.update_xaxes(
            tickprefix="$",
            separatethousands=True,
            nticks=5,
            gridcolor=grid_color,
            title=None,
            range=[0, max_cust_rev * 1.40] if max_cust_rev > 0 else None,
        )
        fig_cust.update_yaxes(title=None, automargin=True, tickfont=dict(size=10.5))
        st.plotly_chart(
            apply_chart_layout(fig_cust, dark_mode, height=390, margin=dict(l=14, r=36, t=42, b=24)),
            width="stretch",
            theme=None,
        )

    with dd_r2_c2:
        st.subheader("Category-by-Month Revenue Heatmap")
        cat_matrix = compute_category_month_matrix(filtered_df)
        fig_heat = go.Figure(
            data=go.Heatmap(
                z=cat_matrix.values,
                x=list(cat_matrix.columns),
                y=list(cat_matrix.index),
                colorscale="Blues",
                hovertemplate="<b>%{y}</b><br>Month: %{x}<br>Revenue: $%{z:,.0f}<extra></extra>",
                colorbar=dict(title="USD", tickprefix="$", tickformat="~s", thickness=14, len=0.88),
            )
        )
        fig_heat.update_xaxes(type="category", nticks=6, tickangle=-30, title=None, automargin=True)
        fig_heat.update_yaxes(title=None, automargin=True, tickfont=dict(size=10.5))
        fig_heat.update_layout(title="Category Revenue Heatmap")
        st.plotly_chart(
            apply_chart_layout(fig_heat, dark_mode, height=390, margin=dict(l=14, r=64, t=42, b=52)),
            width="stretch",
            theme=None,
        )

    # Row 3: 3-Month Revenue Forecast (Full Width)
    st.subheader("🔮 3-Month Revenue Forecast")
    hist_df, forecast_df, slope = compute_revenue_forecast(filtered_df, horizon=3)
    if forecast_df.empty or slope is None:
        st.info("Select at least 2 months of data to compute a 3-month linear regression revenue forecast.")
    else:
        projected_total = float(forecast_df["Revenue"].sum())
        st.caption(
            f"Linear regression trend across **{len(hist_df)}** filtered months "
            f"(monthly slope: **${slope:+,.0f}/mo** · projected next 3 months total: **${projected_total:,.0f}**)."
        )

        # Bridge the forecast trace from the last actual point so the line connects seamlessly
        bridge_df = pd.concat([hist_df.tail(1), forecast_df], ignore_index=True)
        # Label first and last forecast months diagonally so dense mobile viewports stay collision-free
        fc_vals = forecast_df["Revenue"].tolist()
        compact_labels = [
            "",
            f"${fc_vals[0] / 1000:,.0f}k" if fc_vals[0] >= 1000 else f"${fc_vals[0]:,.0f}",
            "",
            f"${fc_vals[-1] / 1000:,.0f}k" if fc_vals[-1] >= 1000 else f"${fc_vals[-1]:,.0f}",
        ]

        fig_fc = go.Figure()
        fig_fc.add_trace(
            go.Scatter(
                x=hist_df["Month"],
                y=hist_df["Revenue"],
                mode="lines+markers",
                name="Actual Revenue",
                line=dict(color=PRIMARY_COLOR, width=3),
                marker=dict(size=7, color=PRIMARY_COLOR),
                hovertemplate="<b>%{x}</b> (Actual)<br>Revenue: $%{y:,.0f}<extra></extra>",
            )
        )
        fig_fc.add_trace(
            go.Scatter(
                x=bridge_df["Month"],
                y=bridge_df["Revenue"],
                mode="lines+markers+text",
                name="3-Month Forecast",
                line=dict(color=FORECAST_COLOR, width=3, dash="dash"),
                marker=dict(size=9, symbol="diamond", color=FORECAST_COLOR),
                text=compact_labels,
                textposition=["top center", "bottom center", "top center", "top center"],
                textfont=dict(size=10.5),
                hovertemplate="<b>%{x}</b> (Forecast)<br>Projected Revenue: $%{y:,.0f}<extra></extra>",
            )
        )
        boundary_x = str(hist_df["Month"].iloc[-1])
        fig_fc.add_vline(x=boundary_x, line_dash="dot", line_color=FORECAST_COLOR, line_width=2)
        max_fc_y = float(max(hist_df["Revenue"].max(), forecast_df["Revenue"].max()))
        fig_fc.add_annotation(
            x=str(forecast_df["Month"].iloc[1]),
            y=max_fc_y * 1.19,
            text="<b>Forecast (Next 3 Months)</b>",
            showarrow=False,
            font=dict(size=11, color=FORECAST_COLOR),
            bgcolor="rgba(245, 158, 11, 0.14)",
            bordercolor=FORECAST_COLOR,
            borderwidth=1,
            borderpad=4,
        )
        fig_fc.update_xaxes(type="category", nticks=7, tickangle=-30, showgrid=False, title=None, automargin=True)
        fig_fc.update_yaxes(
            tickprefix="$",
            separatethousands=True,
            gridcolor=grid_color,
            range=[0, max_fc_y * 1.30] if max_fc_y > 0 else None,
        )
        fig_fc.update_layout(
            title=dict(text="3-Month Revenue Forecast", x=0),
            legend=dict(orientation="h", yanchor="top", y=-0.24, xanchor="center", x=0.5, font=dict(size=11)),
        )
        st.plotly_chart(
            apply_chart_layout(fig_fc, dark_mode, height=430, margin=dict(l=16, r=32, t=48, b=88)),
            width="stretch",
            theme=None,
            config={"displayModeBar": False},
        )


# ---------------------------------------------------------------------------
# Main Streamlit Application Entry Point
# ---------------------------------------------------------------------------
def main() -> None:
    st.set_page_config(
        page_title="Sales & Revenue Analysis Dashboard",
        page_icon="📊",
        layout="wide",
        initial_sidebar_state="expanded",
    )

    # Sidebar Appearance Toggle (Dark / Light mode)
    st.sidebar.header("🎨 Appearance")
    dark_mode = st.sidebar.toggle("🌙 Dark mode", value=False, key="dark_mode")
    st.markdown(build_theme_css(dark_mode), unsafe_allow_html=True)

    # Sidebar Data Source Selection
    st.sidebar.divider()
    st.sidebar.header("📂 Data Source")

    use_sqlite = st.sidebar.toggle("Load from SQLite (sales.db)", value=False, key="use_sqlite")
    uploaded_file = None
    sql_query = "SELECT * FROM sales"
    db_path_input = str(DEFAULT_DB_PATH)

    if use_sqlite:
        db_path_input = st.sidebar.text_input("SQLite database path", value=str(DEFAULT_DB_PATH))
        sql_query = st.sidebar.text_area("SQL query", value="SELECT * FROM sales", height=90)
    else:
        uploaded_file = st.sidebar.file_uploader(
            "Upload your own CSV or Excel file",
            type=["csv", "xlsx", "xls"],
            help="Auto-maps common sales column names and cleans dates/duplicates/missing values.",
        )

    source_label = ""
    raw_df: pd.DataFrame | None = None
    load_error: str | None = None
    file_updated_date = date.today()
    source_key = ""

    try:
        if use_sqlite:
            target_db = Path(db_path_input)
            if not target_db.exists():
                if DEFAULT_CSV_PATH.exists():
                    seed_df = pd.read_csv(DEFAULT_CSV_PATH)
                elif DEFAULT_XLSX_PATH.exists():
                    seed_df = pd.read_excel(DEFAULT_XLSX_PATH)
                else:
                    seed_df = generate_sample_dataset(n_rows=5000)
                    try:
                        seed_df.to_csv(DEFAULT_CSV_PATH, index=False)
                    except OSError:
                        pass
                target_db = seed_sqlite_from_df(seed_df, target_db)
            raw_df = run_sqlite_query(target_db, sql_query)
            source_label = f"SQLite ({target_db.name})"
            file_updated_date = datetime.fromtimestamp(target_db.stat().st_mtime).date()
            source_key = f"sql|{target_db}|{sql_query.strip()}"
        elif uploaded_file is not None:
            file_bytes = uploaded_file.getvalue()
            raw_df = load_csv_or_excel(file_bytes, uploaded_file.name)
            source_label = f"Uploaded: {uploaded_file.name}"
            file_updated_date = date.today()
            digest = hashlib.md5(file_bytes).hexdigest()[:10]
            source_key = f"upload|{uploaded_file.name}|{digest}"
        elif DEFAULT_CSV_PATH.exists():
            raw_df = load_csv_or_excel(None, DEFAULT_CSV_PATH.name, str(DEFAULT_CSV_PATH))
            source_label = "Local file: sales.csv"
            file_updated_date = datetime.fromtimestamp(DEFAULT_CSV_PATH.stat().st_mtime).date()
            source_key = f"local_csv|{DEFAULT_CSV_PATH.stat().st_mtime_ns}"
        elif DEFAULT_XLSX_PATH.exists():
            raw_df = load_csv_or_excel(None, DEFAULT_XLSX_PATH.name, str(DEFAULT_XLSX_PATH))
            source_label = "Local file: sales.xlsx"
            file_updated_date = datetime.fromtimestamp(DEFAULT_XLSX_PATH.stat().st_mtime).date()
            source_key = f"local_xlsx|{DEFAULT_XLSX_PATH.stat().st_mtime_ns}"
        else:
            generated = generate_sample_dataset(n_rows=5000)
            try:
                generated.to_csv(DEFAULT_CSV_PATH, index=False)
                if not DEFAULT_DB_PATH.exists():
                    seed_sqlite_from_df(generated, DEFAULT_DB_PATH)
                source_label = "Generated sample: sales.csv (5,000 rows)"
            except OSError:
                source_label = "Generated sample (in-memory, 5,000 rows)"
            raw_df = generated
            file_updated_date = date.today()
            source_key = "generated_sample_5000"
    except Exception as exc:
        load_error = str(exc)

    if load_error or raw_df is None or raw_df.empty:
        st.title("📊 Sales & Revenue Analysis Dashboard")
        st.error(
            f"Unable to load data: {load_error or 'The selected source returned 0 rows.'} "
            "Check your file format or SQL query and try again."
        )
        return

    # Reset mapping state whenever a new file/query source is selected
    if st.session_state.get("mapping_source_key") != source_key:
        st.session_state["mapping_source_key"] = source_key
        for canon in CANONICAL_COLUMNS:
            st.session_state.pop(f"map_{canon}", None)

    raw_columns = [str(c).strip() for c in raw_df.columns]
    detected_map = detect_column_mapping(raw_columns)
    missing_core = ("Order Date" not in detected_map) or (
        "Unit Price" not in detected_map
        and not any(_normalize_col_name(c) in {"revenue", "sales", "total", "total sales", "amount"} for c in raw_columns)
    )

    custom_map: dict[str, str] = {}
    with st.sidebar.expander("🔧 Column Mapping", expanded=missing_core):
        st.caption("Map columns from your file to the dashboard fields:")
        col_options = ["(Auto / Missing)"] + raw_columns
        for canon in CANONICAL_COLUMNS:
            default_choice = detected_map.get(canon, "(Auto / Missing)")
            idx = col_options.index(default_choice) if default_choice in col_options else 0
            chosen = st.selectbox(canon, options=col_options, index=idx, key=f"map_{canon}")
            custom_map[canon] = chosen

        chosen_sources = [v for v in custom_map.values() if v != "(Auto / Missing)"]
        if len(chosen_sources) != len(set(chosen_sources)):
            st.warning("Multiple dashboard fields currently point to the same source column.")

    try:
        df, clean_stats, clean_notes = adapt_and_clean_data(raw_df, custom_mapping=custom_map)
    except Exception as exc:
        st.title("📊 Sales & Revenue Analysis Dashboard")
        st.error(f"Data schema or format issue: {exc}")
        st.info("Use **Column Mapping** in the left sidebar to assign your file's Date and Price/Revenue columns.")
        return

    with st.sidebar.expander("🧹 Data Health Summary", expanded=False):
        st.write(f"- **Raw rows:** {clean_stats['raw_rows']:,}")
        st.write(f"- **Invalid dates dropped:** {clean_stats['invalid_dates_dropped']:,}")
        st.write(f"- **Duplicates removed:** {clean_stats['duplicates_removed']:,}")
        st.write(f"- **Missing values handled:** {clean_stats['missing_values_handled']:,}")
        st.write(f"- **Clean rows ready:** {clean_stats['final_rows']:,}")
        for note in clean_notes:
            st.caption(note)

    # Sidebar Filters / Slicers
    min_date = df["Order Date"].dt.date.min()
    max_date = df["Order Date"].dt.date.max()
    all_regions = sorted(df["Region"].unique().tolist())
    all_categories = sorted(df["Category"].unique().tolist())
    all_products = sorted(df["Product"].unique().tolist())

    data_signature = f"{source_key}|{len(df)}|{min_date}|{max_date}|{len(all_products)}"

    def reset_filters() -> None:
        st.session_state["filter_dates"] = (min_date, max_date)
        st.session_state["filter_regions"] = []
        st.session_state["filter_categories"] = []
        st.session_state["filter_products"] = []

    if st.session_state.get("data_signature") != data_signature:
        st.session_state["data_signature"] = data_signature
        reset_filters()

    st.sidebar.divider()
    st.sidebar.header("🎛️ Filters")

    selected_dates = st.sidebar.date_input(
        "Order Date Range",
        min_value=min_date,
        max_value=max_date,
        key="filter_dates",
    )
    if isinstance(selected_dates, (tuple, list)) and len(selected_dates) == 2:
        start_date, end_date = selected_dates[0], selected_dates[1]
    elif isinstance(selected_dates, (tuple, list)) and len(selected_dates) == 1:
        start_date = end_date = selected_dates[0]
    else:
        start_date = end_date = selected_dates

    if start_date > end_date:
        start_date, end_date = end_date, start_date

    selected_regions = st.sidebar.multiselect("Region", options=all_regions, placeholder="All regions", key="filter_regions")
    selected_categories = st.sidebar.multiselect("Category", options=all_categories, placeholder="All categories", key="filter_categories")

    available_products = (
        sorted(df[df["Category"].isin(selected_categories)]["Product"].unique().tolist())
        if selected_categories
        else all_products
    )
    if "filter_products" in st.session_state:
        st.session_state["filter_products"] = [p for p in st.session_state["filter_products"] if p in available_products]

    selected_products = st.sidebar.multiselect(
        "Product",
        options=available_products,
        placeholder="All products",
        key="filter_products",
    )

    st.sidebar.button("Reset filters", on_click=reset_filters, width="stretch")

    active_regions = selected_regions if selected_regions else all_regions
    active_categories = selected_categories if selected_categories else all_categories
    active_products = selected_products if selected_products else available_products

    filtered_df = df[
        (df["Order Date"].dt.date >= start_date)
        & (df["Order Date"].dt.date <= end_date)
        & (df["Region"].isin(active_regions))
        & (df["Category"].isin(active_categories))
        & (df["Product"].isin(active_products))
    ].copy()

    # Header with Dashboard Title and "Data last updated" Date
    st.title("📊 Sales & Revenue Analysis Dashboard")
    st.markdown(
        f"<p class='header-meta'>"
        f"<strong>Data last updated:</strong> {file_updated_date:%b %d, %Y} (latest order: {max_date:%b %d, %Y}) · "
        f"<strong>Source:</strong> {source_label} · "
        f"Showing <strong>{len(filtered_df):,}</strong> of <strong>{len(df):,}</strong> line items "
        f"({start_date:%b %d, %Y} – {end_date:%b %d, %Y})"
        f"</p>",
        unsafe_allow_html=True,
    )

    # Top KPI Row with Formula Tooltips
    cur_kpis, deltas, comparison_caption = compute_period_comparison(
        df, start_date, end_date, active_regions, active_categories, active_products
    )

    k1, k2, k3, k4, k5 = st.columns(5)
    # Total Revenue = sum(Quantity * Unit Price * (1 - Discount))
    k1.metric(
        "Total Revenue",
        f"${cur_kpis['total_revenue']:,.0f}",
        delta=deltas["total_revenue"],
        help="Sum of line-item Revenue: Quantity × Unit Price × (1 − Discount).",
    )
    # Total Profit = sum(Revenue - Quantity * Cost)
    k2.metric(
        "Total Profit",
        f"${cur_kpis['total_profit']:,.0f}",
        delta=deltas["total_profit"],
        help="Sum of line-item Profit: Revenue − (Quantity × Cost).",
    )
    # Profit Margin % = (Total Profit / Total Revenue) * 100
    k3.metric(
        "Profit Margin %",
        f"{cur_kpis['profit_margin_pct']:.1f}%",
        delta=deltas["profit_margin_pct"],
        help="Overall net margin percentage: (Total Profit ÷ Total Revenue) × 100.",
    )
    # Total Orders = distinct Order ID count
    k4.metric(
        "Total Orders",
        f"{cur_kpis['total_orders']:,}",
        delta=deltas["total_orders"],
        help="Count of unique Order IDs in the filtered selection.",
    )
    # Average Order Value = Total Revenue / Total Orders
    k5.metric(
        "Average Order Value",
        f"${cur_kpis['aov']:,.2f}",
        delta=deltas["aov"],
        help="Average revenue per distinct order: Total Revenue ÷ Total Orders.",
    )
    st.caption(f"📈 {comparison_caption}")

    # Navigation Tabs: Overview | Deep Dive
    tab_overview, tab_deep_dive = st.tabs(["📊 Overview", "🔍 Deep Dive"])

    with tab_overview:
        render_overview_tab(filtered_df, dark_mode)

    with tab_deep_dive:
        render_deep_dive_tab(filtered_df, dark_mode)


if __name__ == "__main__":
    main()
