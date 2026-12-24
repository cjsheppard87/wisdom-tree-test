"""Tests for client_holdings.clean."""

import pandas as pd
import pytest

from client_holdings import clean


def test_parse_holdings_date_reads_iso_and_day_first_headers() -> None:
    """YYYY-MM-DD is preferred; YYYY-DD-MM is the fallback; junk becomes NaT."""
    parsed = clean._parse_holdings_date(
        pd.Series(["2024-03-31", "2024-31-10", "2024-05-06", "not a date"])
    )

    assert parsed.tolist()[:3] == [
        pd.Timestamp("2024-03-31"),
        pd.Timestamp("2024-10-31"),
        pd.Timestamp("2024-05-06"),
    ]
    assert pd.isna(parsed.iloc[3])


def test_parse_nav_date_reads_month_first_then_day_first() -> None:
    """MM/DD/YYYY is preferred; DD/MM/YYYY is the fallback; junk becomes NaT."""
    parsed = clean._parse_nav_date(
        pd.Series(["09/27/2024", "30/09/2024", "01/02/2024", "2024"])
    )

    assert parsed.tolist()[:3] == [
        pd.Timestamp("2024-09-27"),
        pd.Timestamp("2024-09-30"),
        pd.Timestamp("2024-01-02"),
    ]
    assert pd.isna(parsed.iloc[3])


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("WT ID", "wt_id"),
        ("Date", "date"),
        (" NAV ", "nav"),
        ("sheetName", "sheet_name"),
        ("Value (USD)", "value_usd"),
    ],
)
def test_to_snake_case(raw: str, expected: str) -> None:
    """Headers become lower snake_case."""
    assert clean._to_snake_case(raw) == expected


def test_rescale_small_navs_only_changes_navs_below_one() -> None:
    """NAVs below 1 are multiplied by 100; the original ``nav`` is kept."""
    df = clean._rescale_small_navs(pd.DataFrame({"nav": [0.094, 1.0, 7.5]}))

    assert df["nav_cleaned"].tolist() == pytest.approx([9.4, 1.0, 7.5])
    assert df["nav"].tolist() == [0.094, 1.0, 7.5]


def test_clean_nav_end_to_end() -> None:
    """Raw NAV sheet becomes typed, snake_case, rescaled and sorted."""
    raw = pd.DataFrame(
        {
            "WT ID": [2, 1, 1],
            "Date": ["01/03/2024", "30/09/2024", "01/02/2024"],
            "NAV": [5.0, 0.05, 4.0],
        },
        dtype=object,
    )

    df = clean.clean_nav(raw)

    assert list(df.columns) == ["wt_id", "date", "nav", "nav_cleaned"]
    assert str(df["wt_id"].dtype) == "Int64"
    assert df["wt_id"].tolist() == [1, 1, 2]
    assert df["date"].tolist() == [
        pd.Timestamp("2024-01-02"),
        pd.Timestamp("2024-09-30"),
        pd.Timestamp("2024-01-03"),
    ]
    assert df["nav_cleaned"].tolist() == pytest.approx([4.0, 5.0, 5.0])


def test_clean_holdings_end_to_end() -> None:
    """Dates parsed, client and report date split from the sheet name, sorted."""
    raw = pd.DataFrame(
        {
            "ticker": ["B", "A", "A"],
            "date": ["2024-31-08", "2024-30-09", "2024-31-08"],
            "shares": [1, "0", 3],
            "sheet_name": ["Client2_2024-09-30"] * 3,
        }
    )

    df = clean.clean_holdings(raw)

    assert set(df.columns) == {"client", "ticker", "date", "shares", "report_date"}
    assert df["ticker"].tolist() == ["A", "A", "B"]
    assert df["date"].tolist() == [
        pd.Timestamp("2024-08-31"),
        pd.Timestamp("2024-09-30"),
        pd.Timestamp("2024-08-31"),
    ]
    assert (df["client"] == "Client2").all()
    assert (df["report_date"] == pd.Timestamp("2024-09-30")).all()
    assert df["shares"].tolist() == [3.0, 0.0, 1.0]
