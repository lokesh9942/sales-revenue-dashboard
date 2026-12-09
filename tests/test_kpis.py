from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import pytest

# Ensure project root is on sys.path when running pytest from any working directory
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import (
    adapt_and_clean_data,
    compute_growth_series,
    compute_kpis,
    compute_revenue_forecast,
)


def _sample_cleaned_df() -> pd.DataFrame:
    """Build a small deterministic cleaned dataset with known KPI outputs."""
    raw = pd.DataFrame(
        {
            "Order ID": ["ORD-1", "ORD-1", "ORD-2"],
            "Order Date": ["2025-01-10", "2025-01-10", "2025-02-15"],
            "Region": ["North America", "North America", "Europe"],
            "Product": ["Laptop", "Mouse", "Monitor"],
            "Category": ["Electronics", "Accessories", "Electronics"],
            "Customer": ["Acme", "Acme", "Globex"],
            "Quantity": [2, 3, 1],
            "Unit Price": [100.0, 20.0, 300.0],
            "Discount": [0.10, 0.00, 0.20],
            "Cost": [60.0, 10.0, 180.0],
        }
    )
    cleaned, _, _ = adapt_and_clean_data(raw)
    return cleaned


def test_compute_kpis_exact_formulas() -> None:
    df = _sample_cleaned_df()
    kpis = compute_kpis(df)

    # Line 1: 2 * 100 * (1 - 0.10) = 180; Cost = 120 -> Profit = 60
    # Line 2: 3 * 20 * (1 - 0.00)  = 60;  Cost = 30  -> Profit = 30
    # Line 3: 1 * 300 * (1 - 0.20) = 240; Cost = 180 -> Profit = 60
    expected_revenue = 480.0
    expected_profit = 150.0
    expected_margin = (150.0 / 480.0) * 100.0
    expected_orders = 2  # ORD-1 (2 line items) and ORD-2 (1 line item)
    expected_aov = 480.0 / 2

    assert kpis["total_revenue"] == pytest.approx(expected_revenue)
    assert kpis["total_profit"] == pytest.approx(expected_profit)
    assert kpis["profit_margin_pct"] == pytest.approx(expected_margin)
    assert kpis["total_orders"] == expected_orders
    assert kpis["aov"] == pytest.approx(expected_aov)


def test_compute_kpis_empty_and_zero_revenue() -> None:
    empty = pd.DataFrame(columns=["Order ID", "Revenue", "Profit"])
    empty_kpis = compute_kpis(empty)
    assert empty_kpis == {
        "total_revenue": 0.0,
        "total_profit": 0.0,
        "profit_margin_pct": 0.0,
        "total_orders": 0,
        "aov": 0.0,
    }

    zero_rev_df = pd.DataFrame(
        {
            "Order ID": ["ORD-Z1"],
            "Revenue": [0.0],
            "Profit": [-25.0],
        }
    )
    zero_kpis = compute_kpis(zero_rev_df)
    assert zero_kpis["total_revenue"] == 0.0
    assert zero_kpis["total_profit"] == -25.0
    assert zero_kpis["profit_margin_pct"] == 0.0
    assert zero_kpis["total_orders"] == 1
    assert zero_kpis["aov"] == 0.0


def test_adapt_and_clean_aliases_mixed_dates_and_dedup() -> None:
    raw = pd.DataFrame(
        {
            "sale_date": ["25/12/2024", "25/12/2024", "invalid-date"],
            "qty": [2, 2, 1],
            "price": [50.0, 50.0, 100.0],
            "disc": [10, 10, 0],  # percentage scale 0-100
            "cogs": [30.0, 30.0, 50.0],
            "territory": ["Europe", "Europe", "Europe"],
            "item_name": ["Desk", "Desk", "Chair"],
            "dept": ["Furniture", "Furniture", "Furniture"],
            "client": ["BlueRidge", "BlueRidge", "Apex"],
        }
    )
    cleaned, stats, notes = adapt_and_clean_data(raw)

    assert stats["raw_rows"] == 3
    assert stats["invalid_dates_dropped"] == 1
    assert stats["duplicates_removed"] == 1
    assert stats["final_rows"] == 1
    assert cleaned["Discount"].iloc[0] == pytest.approx(0.10)
    assert cleaned["Revenue"].iloc[0] == pytest.approx(90.0)
    assert cleaned["Profit"].iloc[0] == pytest.approx(30.0)
    assert cleaned["Month"].iloc[0] == "2024-12"
    assert cleaned["Year"].iloc[0] == 2024
    assert any("Normalized `Discount`" in n for n in notes)


def test_adapt_and_clean_missing_required_columns_raises_friendly_error() -> None:
    missing_date = pd.DataFrame({"Product": ["A"], "Unit Price": [10.0]})
    with pytest.raises(ValueError, match="Missing required date column"):
        adapt_and_clean_data(missing_date)

    bad_dates = pd.DataFrame({"Order Date": ["not-a-date", "also-bad"], "Unit Price": [10.0, 20.0]})
    with pytest.raises(ValueError, match="Could not parse any valid dates"):
        adapt_and_clean_data(bad_dates)


def test_growth_series_and_forecast() -> None:
    raw = pd.DataFrame(
        {
            "Order ID": ["O1", "O2", "O3", "O4"],
            "Order Date": ["2024-01-15", "2024-02-15", "2024-03-15", "2025-01-15"],
            "Region": ["North America"] * 4,
            "Product": ["Widget"] * 4,
            "Category": ["Hardware"] * 4,
            "Customer": ["Apex"] * 4,
            "Quantity": [1, 1, 1, 1],
            "Unit Price": [100.0, 200.0, 300.0, 150.0],
            "Discount": [0.0, 0.0, 0.0, 0.0],
            "Cost": [50.0, 50.0, 50.0, 50.0],
        }
    )
    cleaned, _, _ = adapt_and_clean_data(raw)
    growth = compute_growth_series(cleaned)

    # Feb vs Jan 2024: (200 - 100) / 100 * 100 = +100%
    assert growth.loc[growth["Month"] == "2024-02", "MoM %"].iloc[0] == pytest.approx(100.0)
    # Jan 2025 vs Jan 2024: (150 - 100) / 100 * 100 = +50%
    assert growth.loc[growth["Month"] == "2025-01", "YoY %"].iloc[0] == pytest.approx(50.0)

    # Forecast on strictly linear 3-month series 100, 200, 300 -> 400, 500, 600
    linear_df = cleaned[cleaned["Year"] == 2024].copy()
    hist, fc, slope = compute_revenue_forecast(linear_df, horizon=3)
    assert len(hist) == 3
    assert list(fc["Month"]) == ["2024-04", "2024-05", "2024-06"]
    assert list(fc["Revenue"]) == pytest.approx([400.0, 500.0, 600.0])
    assert slope == pytest.approx(100.0)
