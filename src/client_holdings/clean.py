"""Clean raw NAV and holdings tables: column names, types, dates and NAV scale."""

import logging
import re

import numpy as np
import pandas as pd

from client_holdings.config import NAV_RESCALE_MULTIPLIER, NAV_RESCALE_THRESHOLD
from client_holdings.schema import HOLDINGS_SCHEMA, NAV_SCHEMA

logger = logging.getLogger(__name__)


def _parse_holdings_date(df_series: pd.Series) -> pd.Series:
    """Convert YYYY-MM-DD text to datetime, falling back to YYYY-DD-MM."""
    return pd.to_datetime(df_series, format="%Y-%m-%d", errors="coerce").fillna(
        pd.to_datetime(df_series, format="%Y-%d-%m", errors="coerce")
    )


def _get_client_and_report_date(df: pd.DataFrame) -> pd.DataFrame:
    """Add ``client`` and ``report_date`` parsed from the sheet name.

    E.g. ``Client1_2024-03-31`` -> ``Client1`` and 2024-03-31.
    """
    df["client"] = df["sheet_name"].str.split("_").str[0]
    df["report_date"] = pd.to_datetime(df["sheet_name"].str.split("_").str[1])
    return df


def clean_holdings(df: pd.DataFrame) -> pd.DataFrame:
    """Clean the raw holdings.

    Parses header dates and adds ``client`` and ``report_date`` from the sheet
    name. Returns ``client``, ``ticker``, ``date``, ``shares`` and ``report_date``,
    sorted by client, ticker and date. Validated against ``HOLDINGS_SCHEMA``
    (shares are cast to float; zeros are kept).
    """
    logger.info("Cleaning %d holdings rows", len(df))
    raw_dates = df["date"]
    df["date"] = _parse_holdings_date(raw_dates)
    iso = pd.to_datetime(raw_dates, format="%Y-%m-%d", errors="coerce")
    day_first = iso.isna() & df["date"].notna()
    if day_first.any():
        logger.info(
            "Read %d holdings dates as YYYY-DD-MM in sheets %s",
            day_first.sum(),
            sorted(df.loc[day_first, "sheet_name"].unique()),
        )
    unparsed = df["date"].isna()
    if unparsed.any():
        logger.warning(
            "%d holdings dates could not be parsed, e.g. %r",
            unparsed.sum(),
            raw_dates[unparsed].iloc[0],
        )
    df = _get_client_and_report_date(df)
    df = df.sort_values(["client", "ticker", "date"]).reset_index(drop=True)
    df = HOLDINGS_SCHEMA.validate(df)
    logger.info(
        "Cleaned holdings: %d rows, %d clients, %d reports",
        len(df),
        df["client"].nunique(),
        df["report_date"].nunique(),
    )
    return df


def _to_snake_case(name: object) -> str:
    """Convert a header to snake_case, e.g. ``"WT ID"`` -> ``"wt_id"``."""
    text = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", str(name).strip())
    return re.sub(r"[^0-9a-zA-Z]+", "_", text).strip("_").lower()


def _columns_to_snake_case(df: pd.DataFrame) -> pd.DataFrame:
    """Rename every column to snake_case."""
    return df.rename(columns=_to_snake_case)


def _parse_nav_date(df_series: pd.Series) -> pd.Series:
    """Convert MM/DD/YYYY text to datetime, falling back to DD/MM/YYYY.

    E.g. ``"30/09/2024"`` is read day-first. Anything else becomes NaT.
    """
    month_first = pd.to_datetime(df_series, format="%m/%d/%Y", errors="coerce")
    day_first = pd.to_datetime(df_series, format="%d/%m/%Y", errors="coerce")
    return month_first.fillna(day_first)


def _rescale_small_navs(df: pd.DataFrame) -> pd.DataFrame:
    """Add ``nav_cleaned``: ``nav`` x 100 where it is below 1, otherwise ``nav``.

    A few NAVs are reported at 1/100 scale (e.g. 0.094 between 7.35 and 7.60).
    """
    df["nav_cleaned"] = np.where(
        df["nav"] < NAV_RESCALE_THRESHOLD, df["nav"] * NAV_RESCALE_MULTIPLIER, df["nav"]
    )
    return df


def clean_nav(df: pd.DataFrame) -> pd.DataFrame:
    """Clean the raw NAV.

    Renames headers to snake_case, parses WT IDs and dates, and adds
    ``nav_cleaned`` with 1/100-scale NAVs fixed. Sorted by ``wt_id`` and ``date``.
    Validated against ``NAV_SCHEMA`` (NAVs are cast to float).
    """
    logger.info("Cleaning %d NAV rows", len(df))
    df = _columns_to_snake_case(df)
    raw_dates = df["date"]
    df["date"] = _parse_nav_date(raw_dates)
    month_first = pd.to_datetime(raw_dates, format="%m/%d/%Y", errors="coerce")
    day_first = month_first.isna() & df["date"].notna()
    if day_first.any():
        logger.info(
            "Read %d NAV dates as DD/MM/YYYY, e.g. %r",
            day_first.sum(),
            raw_dates[day_first].iloc[0],
        )
    unparsed = df["date"].isna()
    if unparsed.any():
        logger.warning(
            "%d NAV dates could not be parsed, e.g. %r",
            unparsed.sum(),
            raw_dates[unparsed].iloc[0],
        )
    df = _rescale_small_navs(df)
    rescaled = df["nav_cleaned"].ne(df["nav"])
    if rescaled.any():
        logger.info(
            "Rescaled %d NAVs below %s by x%s",
            rescaled.sum(),
            NAV_RESCALE_THRESHOLD,
            NAV_RESCALE_MULTIPLIER,
        )
    df = df.sort_values(["wt_id", "date"])
    df = NAV_SCHEMA.validate(df)
    logger.info(
        "Cleaned NAV: %d rows, %d WT IDs, %s to %s",
        len(df),
        df["wt_id"].nunique(),
        df["date"].min().date(),
        df["date"].max().date(),
    )
    return df
