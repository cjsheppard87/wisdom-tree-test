"""Tests for client_holdings.net_flow."""

import pandas as pd
import pytest

from client_holdings.net_flow import monthly_net_flow


def test_net_flow_is_share_change_times_month_end_nav(
    product, make_nav, make_holdings
) -> None:
    """(shares - last month's shares) x month-end NAV; first month is empty."""
    df_holdings = make_holdings(
        [
            ("Client1", "X", "2024-01-31", 10.0, "reported"),
            ("Client1", "X", "2024-02-29", 15.0, "reported"),
            ("Client1", "X", "2024-03-31", 12.0, "revised"),
        ]
    )
    df_nav = make_nav(
        1,
        "2024-01-01",
        "2024-03-31",
        nav=99.0,
        navs={"2024-01-31": 1.0, "2024-02-29": 2.0, "2024-03-31": 3.0},
    )

    out = monthly_net_flow(df_holdings, product, df_nav)

    assert list(out.columns) == [
        "client",
        "product_name",
        "month",
        "net_flow_usd",
        "holdings_status",
    ]
    assert pd.isna(out["net_flow_usd"].iloc[0])
    assert out["net_flow_usd"].iloc[1:].tolist() == pytest.approx([10.0, -9.0])
    assert out["holdings_status"].tolist() == ["reported", "reported", "revised"]


def test_net_flow_is_per_client_and_product(product, make_nav, make_holdings) -> None:
    """Previous shares come from the same client and ticker only."""
    df_holdings = make_holdings(
        [
            ("Client1", "X", "2024-01-31", 10.0, "reported"),
            ("Client2", "X", "2024-01-31", 50.0, "reported"),
            ("Client1", "Y", "2024-02-29", 7.0, "reported"),
            ("Client1", "X", "2024-02-29", 12.0, "reported"),
        ]
    )
    df_nav = pd.concat(
        [
            make_nav(1, "2024-01-01", "2024-02-29", nav=1.0),
            make_nav(2, "2024-01-01", "2024-02-29", nav=1.0),
        ]
    )

    out = monthly_net_flow(df_holdings, product, df_nav)
    flows = out.set_index(["client", "product_name", "month"])["net_flow_usd"]

    assert flows.loc[("Client1", "Product X", pd.Timestamp("2024-02-29"))] == 2.0
    assert pd.isna(flows.loc[("Client2", "Product X", pd.Timestamp("2024-01-31"))])
    assert pd.isna(flows.loc[("Client1", "Product Y", pd.Timestamp("2024-02-29"))])


def test_null_shares_give_null_net_flow(product, make_nav, make_holdings) -> None:
    """A null month gives null net flow for that month and the one after."""
    df_holdings = make_holdings(
        [
            ("Client1", "X", "2024-01-31", 10.0, "reported"),
            ("Client1", "X", "2024-02-29", None, "zero_review"),
            ("Client1", "X", "2024-03-31", 12.0, "reported"),
        ]
    )
    df_nav = make_nav(1, "2024-01-01", "2024-03-31", nav=1.0)

    out = monthly_net_flow(df_holdings, product, df_nav)

    assert out["net_flow_usd"].isna().tolist() == [True, True, True]
