"""Accrue revenue daily from holdings, NAV and expense ratio, then sum to months."""

import logging

import numpy as np
import pandas as pd

from client_holdings.config import EXPENSE_RATIO_CHANGES
from client_holdings.schema import REVENUE_SCHEMA

logger = logging.getLogger(__name__)


def _map_daily_holdings(
    df_holdings: pd.DataFrame, df_product: pd.DataFrame, df_nav_daily: pd.DataFrame
) -> pd.DataFrame:
    """Spread each month-end holding across every day of its month.

    Joins products on ``ticker`` and the daily NAV on ``wt_id`` and month.
    """
    df = df_holdings[
        ["client", "ticker", "date", "shares_cleaned", "holdings_status"]
    ].merge(
        df_product[["ticker", "wt_id", "product_name", "expense_ratio"]],
        on="ticker",
        how="left",
        validate="many_to_one",
    )
    df["month"] = df["date"].dt.to_period("M")
    df = df.drop(columns="date").rename(columns={"shares_cleaned": "shares"})
    df["shares"] = df["shares"].astype("float64")

    df_nav_daily = df_nav_daily.assign(month=df_nav_daily["date"].dt.to_period("M"))
    return df.merge(df_nav_daily, on=["wt_id", "month"], how="left")


def _apply_expense_ratio_changes(df: pd.DataFrame) -> pd.DataFrame:
    """Apply dated expense-ratio changes from ``EXPENSE_RATIO_CHANGES``.

    Days before ``effective_date`` get ``old_ratio``; days on or after get
    ``new_ratio``. Other tickers keep the product table's ratio.
    """
    for change in EXPENSE_RATIO_CHANGES:
        is_ticker = df["ticker"] == change["ticker"]
        before = df["date"] < pd.Timestamp(change["effective_date"])
        df.loc[is_ticker & before, "expense_ratio"] = change["old_ratio"]
        df.loc[is_ticker & ~before, "expense_ratio"] = change["new_ratio"]
    return df


def _calculate_daily_revenue(df: pd.DataFrame) -> pd.DataFrame:
    """Add ``daily_revenue_usd`` = shares x NAV x expense ratio / days in year.

    Units:

    * ``shares``: number of shares held at that month's month-end, applied to
      every day of the month (WCLD on a post-split basis).
    * ``nav_cleaned``: NAV per share on that calendar day, in the fund's
      currency (the workbook does not state which). ASSUMPTION: USD.
    * ``expense_ratio``: annual fee as a decimal fraction of AUM
      (e.g. 0.0049 = 0.49% a year).
    * days: days in that day's calendar year (365, or 366 in a leap year).
    * ``daily_revenue_usd``: fee earned for that one day, in the same currency as
      ``nav_cleaned``. ASSUMPTION: USD.
    """
    days_in_year = np.where(df["date"].dt.is_leap_year, 366, 365)
    df["daily_revenue_usd"] = (
        df["shares"] * df["nav_cleaned"] * df["expense_ratio"] / days_in_year
    )
    return df


def _calculate_monthly_revenue(df: pd.DataFrame) -> pd.DataFrame:
    """Sum daily revenue over every calendar day in each month.

    A month with no daily revenue (null shares) gets null revenue, not 0.
    """
    df = df.groupby(
        ["client", "ticker", "wt_id", "product_name", "month", "holdings_status"],
        as_index=False,
    ).agg(
        revenue_usd=("daily_revenue_usd", "sum"),
        revenue_days=("daily_revenue_usd", "count"),
        days=("date", "count"),
    )
    df["revenue_usd"] = df["revenue_usd"].mask(df["revenue_days"].eq(0))
    df["date"] = df["month"].dt.to_timestamp(how="end").dt.normalize()
    return df


def monthly_revenue(
    df_holdings: pd.DataFrame, df_product: pd.DataFrame, df_nav: pd.DataFrame
) -> pd.DataFrame:
    """Monthly revenue per client and product.

    Daily revenue = month-end shares x that day's NAV x that day's expense ratio
    / days in the year, summed over every calendar day in the month.

    Args:
        df_holdings: ``transform_holdings`` output.
        df_product: ``load_product`` output.
        df_nav: ``transform_nav`` output (one NAV per calendar day).

    Returns:
        Columns ``client``, ``product_name``, ``month``, ``revenue_usd`` and
        ``holdings_status``.
    """
    df = _map_daily_holdings(df_holdings, df_product, df_nav)
    df = _apply_expense_ratio_changes(df)
    df = _calculate_daily_revenue(df)
    df = _calculate_monthly_revenue(df)
    df = df[["client", "product_name", "month", "revenue_usd", "holdings_status"]]
    df = REVENUE_SCHEMA.validate(df)
    logger.info("Calculated revenue for %d rows", len(df))
    return df
