"""Tests for client_holdings.aum."""

import pandas as pd
import pytest

from client_holdings.aum import monthly_aum


def test_aum_is_shares_times_month_end_nav(product, make_nav, make_holdings) -> None:
    """AUM uses the NAV on the calendar month-end, not any other day."""
    df_holdings = make_holdings(
        [
            ("Client1", "X", "2024-01-31", 10.0, "reported"),
            ("Client1", "X", "2024-02-29", 20.0, "revised"),
        ]
    )
    df_nav = make_nav(1, "2024-01-01", "2024-02-29", nav=1.0, navs={"2024-01-31": 5.0})

    out = monthly_aum(df_holdings, product, df_nav)

    assert list(out.columns) == [
        "client",
        "product_name",
        "month",
        "aum_usd",
        "holdings_status",
    ]
    assert out["aum_usd"].tolist() == pytest.approx([50.0, 20.0])
    assert out["product_name"].tolist() == ["Product X", "Product X"]
    assert out["holdings_status"].tolist() == ["reported", "revised"]
    assert out["month"].tolist() == [
        pd.Timestamp("2024-01-31"),
        pd.Timestamp("2024-02-29"),
    ]


def test_aum_uses_each_products_own_nav(product, make_nav, make_holdings) -> None:
    """Each ticker is valued with the NAV of its own WT ID."""
    df_holdings = make_holdings(
        [
            ("Client1", "X", "2024-01-31", 10.0, "reported"),
            ("Client1", "Y", "2024-01-31", 10.0, "reported"),
        ]
    )
    df_nav = pd.concat(
        [
            make_nav(1, "2024-01-01", "2024-01-31", nav=2.0),
            make_nav(2, "2024-01-01", "2024-01-31", nav=3.0),
        ]
    )

    out = monthly_aum(df_holdings, product, df_nav)

    assert out["aum_usd"].tolist() == pytest.approx([20.0, 30.0])


def test_null_holding_gives_null_aum(product, make_nav, make_holdings) -> None:
    """A null holding (e.g. an unresolved zero) gives a null AUM, not 0."""
    df_holdings = make_holdings([("Client1", "X", "2024-01-31", None, "zero_review")])
    df_nav = make_nav(1, "2024-01-01", "2024-01-31", nav=2.0)

    out = monthly_aum(df_holdings, product, df_nav)

    assert out["aum_usd"].isna().all()
    assert out["holdings_status"].tolist() == ["zero_review"]
