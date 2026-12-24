"""Month-end AUM per client and product: shares x month-end NAV."""

import pandas as pd


def _calculate_aum(df: pd.DataFrame) -> pd.DataFrame:
    """Add ``aum`` = shares (``shares_cleaned``) x month-end NAV (``nav_cleaned``)."""
    df["aum"] = df["shares_cleaned"] * df["nav_cleaned"]
    return df


def monthly_aum(
    df_holdings: pd.DataFrame, df_product: pd.DataFrame, df_nav: pd.DataFrame
) -> pd.DataFrame:
    """Month-end AUM per client and product.

    Holdings are matched to products on ``ticker``, then to the NAV on the
    calendar month-end (``transform_nav`` carries the last NAV over weekends).

    Args:
        df_holdings: ``transform_holdings`` output.
        df_product: ``load_product`` output.
        df_nav: ``transform_nav`` output.

    Returns:
        Columns ``client``, ``product_name``, ``month``, ``aum`` and
        ``holdings_status``.
    """
    df_holdings = df_holdings.merge(
        df_product[["ticker", "product_name", "wt_id"]],
        on="ticker",
        how="left",
        validate="many_to_one",
    )
    df_nav_month_end = df_nav[df_nav["date"].dt.is_month_end]
    df_holdings = df_holdings.merge(
        df_nav_month_end[["wt_id", "date", "nav_cleaned"]],
        on=["wt_id", "date"],
        how="left",
        validate="many_to_one",
    )
    df_aum = _calculate_aum(df_holdings)
    df_aum = df_aum.rename(columns={"date": "month"})
    return df_aum[["client", "product_name", "month", "aum", "holdings_status"]]
