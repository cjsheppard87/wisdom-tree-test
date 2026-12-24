"""Monthly net flow: the change in month-end shares valued at month-end NAV."""

import pandas as pd


def _map_product(df_holdings: pd.DataFrame, df_product: pd.DataFrame) -> pd.DataFrame:
    """Add ``wt_id`` and ``product_name`` by ``ticker``; rename shares column."""
    df = df_holdings[
        ["client", "ticker", "date", "shares_cleaned", "holdings_status"]
    ].merge(
        df_product[["ticker", "wt_id", "product_name"]],
        on="ticker",
        how="left",
        validate="many_to_one",
    )
    return df.rename(columns={"shares_cleaned": "shares"}).astype({"shares": "float64"})


def _add_previous_shares(df: pd.DataFrame) -> pd.DataFrame:
    """Add last month-end's shares per client and ticker (empty in the first month)."""
    df = df.sort_values(["client", "ticker", "date"])
    df["previous_shares"] = df.groupby(["client", "ticker"])["shares"].shift()
    return df


def _calculate_net_flow(df: pd.DataFrame) -> pd.DataFrame:
    """Net flow = (shares this month-end - shares last month-end) x month-end NAV."""
    df["nav_cleaned"] = df["nav_cleaned"].astype("float64")
    df["net_flow"] = (df["shares"] - df["previous_shares"]) * df["nav_cleaned"]
    return df


def monthly_net_flow(
    df_holdings: pd.DataFrame, df_product: pd.DataFrame, df_nav: pd.DataFrame
) -> pd.DataFrame:
    """Monthly net flow per client and product.

    Net flow = (shares this month-end - shares last month-end) x the NAV on the
    calendar month-end. Empty in each client and product's first month.

    Args:
        df_holdings: ``transform_holdings`` output.
        df_product: ``load_product`` output.
        df_nav: ``transform_nav`` output.

    Returns:
        Columns ``client``, ``product_name``, ``month``, ``net_flow`` and
        ``holdings_status``.
    """
    df = _map_product(df_holdings, df_product)
    df = _add_previous_shares(df)
    df_nav_month_end = df_nav[df_nav["date"].dt.is_month_end]
    df = df.merge(
        df_nav_month_end[["wt_id", "date", "nav_cleaned"]],
        on=["wt_id", "date"],
        how="left",
        validate="many_to_one",
    )
    df = _calculate_net_flow(df)
    df = df.rename(columns={"date": "month"})
    return df[
        [
            "client",
            "product_name",
            "month",
            "net_flow",
            "holdings_status",
        ]
    ].reset_index(drop=True)
