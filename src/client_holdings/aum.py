"""Month-end AUM per client and product: shares x month-end NAV."""

import logging

import pandas as pd

from client_holdings.schema import AUM_SCHEMA

logger = logging.getLogger(__name__)


def _calculate_aum(df: pd.DataFrame) -> pd.DataFrame:
    """Add ``aum_usd`` = ``shares_cleaned`` x ``nav_cleaned``.

    Units:

    * ``shares_cleaned``: number of shares held at month-end (WCLD on a
      post-split basis).
    * ``nav_cleaned``: NAV per share on the calendar month-end, in the fund's
      currency (the workbook does not state which). ASSUMPTION: USD.
    * ``aum_usd``: market value of the holding in that currency, the same
      currency as ``nav_cleaned``. ASSUMPTION: USD.
    """
    df["aum_usd"] = df["shares_cleaned"] * df["nav_cleaned"]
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
        Columns ``client``, ``product_name``, ``month``, ``aum_usd`` and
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
    df_aum = df_aum[["client", "product_name", "month", "aum_usd", "holdings_status"]]
    df_aum = AUM_SCHEMA.validate(df_aum)
    logger.info("Calculated AUM for %d rows", len(df_aum))
    return df_aum
