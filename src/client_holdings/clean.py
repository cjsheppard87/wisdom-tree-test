"""Clean raw NAV and holdings tables: column names, types, dates and NAV scale."""

import re

import numpy as np
import pandas as pd

NAV_RESCALE_THRESHOLD = 1
NAV_RESCALE_MULTIPLIER = 100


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
    sorted by client, ticker and date. Shares are left as they are.
    """
    df["date"] = _parse_holdings_date(df["date"])
    df = _get_client_and_report_date(df)
    df = df.sort_values(["client", "ticker", "date"]).reset_index(drop=True)
    return df[["client", "ticker", "date", "shares", "report_date"]]


def _to_snake_case(name: object) -> str:
    """Convert a header to snake_case, e.g. ``"WT ID"`` -> ``"wt_id"``."""
    text = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", str(name).strip())
    return re.sub(r"[^0-9a-zA-Z]+", "_", text).strip("_").lower()


def _columns_to_snake_case(df: pd.DataFrame) -> pd.DataFrame:
    """Rename every column to snake_case."""
    return df.rename(columns=_to_snake_case)


def _parse_wt_id(df_series: pd.Series) -> pd.Series:
    """Convert WT IDs to nullable integers (``Int64``)."""
    return df_series.astype("Int64")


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
    """
    df = _columns_to_snake_case(df)
    df["wt_id"] = _parse_wt_id(df["wt_id"])
    df["date"] = _parse_nav_date(df["date"])
    df = _rescale_small_navs(df)
    return df.sort_values(["wt_id", "date"])
