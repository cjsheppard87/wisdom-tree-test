"""Tests for client_holdings.revenue."""

import pandas as pd
import pytest

from client_holdings.config import EXPENSE_RATIO_CHANGES
from client_holdings.revenue import monthly_revenue

GGRA_CHANGE = EXPENSE_RATIO_CHANGES[0]


def test_revenue_sums_daily_accrual_in_leap_year(
    product, make_nav, make_holdings
) -> None:
    """Feb 2024: 29 days x shares x NAV x ratio / 366."""
    df_holdings = make_holdings([("Client1", "X", "2024-02-29", 100.0, "reported")])
    df_nav = make_nav(1, "2024-02-01", "2024-02-29", nav=10.0)

    out = monthly_revenue(df_holdings, product, df_nav)

    assert list(out.columns) == [
        "client",
        "product_name",
        "month",
        "revenue_usd",
        "holdings_status",
    ]
    assert out["revenue_usd"].iloc[0] == pytest.approx(29 * 100 * 10 * 0.01 / 366)
    assert out["month"].iloc[0] == pd.Period("2024-02", freq="M")
    assert out["holdings_status"].iloc[0] == "reported"


def test_revenue_uses_365_days_outside_leap_year(
    product, make_nav, make_holdings
) -> None:
    """Jan 2023: 31 days, divided by 365."""
    df_holdings = make_holdings([("Client1", "X", "2023-01-31", 100.0, "reported")])
    df_nav = make_nav(1, "2023-01-01", "2023-01-31", nav=10.0)

    out = monthly_revenue(df_holdings, product, df_nav)

    assert out["revenue_usd"].iloc[0] == pytest.approx(31 * 100 * 10 * 0.01 / 365)


def test_revenue_follows_daily_nav(product, make_nav, make_holdings) -> None:
    """Each day accrues at that day's NAV, not the month-end NAV."""
    df_holdings = make_holdings([("Client1", "X", "2023-01-31", 365.0, "reported")])
    df_nav = make_nav(1, "2023-01-01", "2023-01-31", nav=1.0, navs={"2023-01-31": 31.0})

    out = monthly_revenue(df_holdings, product, df_nav)

    assert out["revenue_usd"].iloc[0] == pytest.approx((30 * 1 + 31) * 0.01)


def test_expense_ratio_change_applies_from_effective_date(
    make_nav, make_holdings
) -> None:
    """Days before the GGRA change use the old ratio; from it, the new ratio."""
    effective = pd.Timestamp(GGRA_CHANGE["effective_date"])
    month_start = effective.replace(day=1)
    month_end = month_start + pd.offsets.MonthEnd(0)
    product = pd.DataFrame(
        {
            "wt_id": [7],
            "ticker": [GGRA_CHANGE["ticker"]],
            "product_name": ["GGRA product"],
            "expense_ratio": [0.5],
        }
    )
    df_holdings = make_holdings(
        [("Client1", GGRA_CHANGE["ticker"], month_end, 1000.0, "reported")]
    )
    df_nav = make_nav(7, month_start, month_end, nav=1.0)

    out = monthly_revenue(df_holdings, product, df_nav)

    days_before = (effective - month_start).days
    days_after = (month_end - effective).days + 1
    days_in_year = 366 if effective.is_leap_year else 365
    expected = (
        1000
        * (
            days_before * GGRA_CHANGE["old_ratio"]
            + days_after * GGRA_CHANGE["new_ratio"]
        )
        / days_in_year
    )
    assert out["revenue_usd"].iloc[0] == pytest.approx(expected)


def test_null_shares_give_null_revenue(product, make_nav, make_holdings) -> None:
    """A month with null shares gets null revenue, not 0."""
    df_holdings = make_holdings(
        [
            ("Client1", "X", "2024-01-31", 100.0, "reported"),
            ("Client1", "X", "2024-02-29", None, "zero_review"),
        ]
    )
    df_nav = make_nav(1, "2024-01-01", "2024-02-29", nav=10.0)

    out = monthly_revenue(df_holdings, product, df_nav)

    assert out["revenue_usd"].notna().tolist() == [True, False]
    assert out["holdings_status"].tolist() == ["reported", "zero_review"]
