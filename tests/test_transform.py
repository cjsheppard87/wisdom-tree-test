"""Tests for client_holdings.transform."""

import numpy as np
import pandas as pd
import pytest

from client_holdings import transform
from client_holdings.config import WCLD_STOCK_SPLIT

WCLD_ID = WCLD_STOCK_SPLIT["wt_id"]


def report(
    report_date: str,
    first_month: str,
    values: list,
    client: str = "C1",
    ticker: str = "X",
) -> pd.DataFrame:
    """One report's rows for one client and ticker, as ``clean_holdings`` gives.

    ``values`` run month by month from ``first_month``.
    """
    months = pd.date_range(first_month, periods=len(values), freq="ME")
    return pd.DataFrame(
        {
            "client": client,
            "ticker": ticker,
            "date": months,
            "shares": pd.Series(values, dtype=object),
            "report_date": pd.Timestamp(report_date),
        }
    )


def zero_status(df: pd.DataFrame) -> list:
    """``zero_status`` in date order, with missing as None."""
    out = df.sort_values(["report_date", "date"])["zero_status"]
    return [None if pd.isna(s) else s for s in out]


def by_month(df: pd.DataFrame, column: str) -> dict:
    """Map ``YYYY-MM`` to ``column`` for a single client and ticker."""
    return dict(zip(df["date"].dt.strftime("%Y-%m"), df[column], strict=True))


# --- zero classification ---------------------------------------------------


def test_interior_single_and_double_zeros_are_dropouts() -> None:
    """Zeros of run length 1 or 2 between non-zeros are nulled as dropouts."""
    df = transform._classify_zeros(
        report("2024-06-30", "2024-01-31", [5, 0, 5, 0, 0, 5])
    )

    assert zero_status(df) == [
        None,
        "zero_dropout",
        None,
        "zero_dropout",
        "zero_dropout",
        None,
    ]
    assert df["shares_cleaned"].isna().sum() == 3


def test_interior_run_of_three_zeros_is_review() -> None:
    """Three zeros in a row between non-zeros are flagged for review."""
    df = transform._classify_zeros(report("2024-05-31", "2024-01-31", [5, 0, 0, 0, 5]))

    assert zero_status(df) == [None, "zero_review", "zero_review", "zero_review", None]
    assert df["shares_cleaned"].isna().sum() == 3


def test_zeros_touching_report_edges_are_review() -> None:
    """Leading and trailing zero runs are flagged for review and nulled."""
    df = transform._classify_zeros(report("2024-05-31", "2024-01-31", [0, 5, 5, 0, 0]))

    assert zero_status(df) == ["zero_review", None, None, "zero_review", "zero_review"]
    assert df["shares_cleaned"].isna().sum() == 3


def test_text_zero_counts_as_zero() -> None:
    """A text ``"0"`` is classified like a numeric 0; values become numeric."""
    df = transform._classify_zeros(report("2024-03-31", "2024-01-31", [5, "0", "7"]))

    assert zero_status(df) == [None, "zero_dropout", None]
    assert df["shares_cleaned"].tolist()[2] == 7


def test_zero_in_two_reports_is_confirmed() -> None:
    """A zero repeated by another report for the same month is kept as 0."""
    df = transform._classify_zeros(
        pd.concat(
            [
                report("2024-03-31", "2024-01-31", [5, 0, 5]),
                report("2024-06-30", "2024-02-29", [0, 5, 5]),
            ]
        )
    )

    feb = df[df["date"] == pd.Timestamp("2024-02-29")]
    assert set(feb["zero_status"]) == {"zero_confirmed"}
    assert feb["shares_cleaned"].tolist() == [0, 0]


def test_zero_run_across_report_edge_is_confirmed() -> None:
    """A trailing zero that continues as a leading zero in the next report is real."""
    df = transform._classify_zeros(
        pd.concat(
            [
                report("2024-03-31", "2024-01-31", [5, 5, 0]),
                report("2024-06-30", "2024-04-30", [0, 5, 5]),
            ]
        )
    )

    assert zero_status(df) == [
        None,
        None,
        "zero_confirmed",
        "zero_confirmed",
        None,
        None,
    ]
    assert df["shares_cleaned"].isna().sum() == 0


def test_zero_checks_are_per_ticker() -> None:
    """Another ticker's values do not make a zero interior."""
    df = transform._classify_zeros(
        pd.concat(
            [
                report("2024-02-29", "2024-01-31", [0, 5], ticker="X"),
                report("2024-02-29", "2024-01-31", [5, 5], ticker="Y"),
            ]
        )
    )

    x = df[df["ticker"] == "X"]
    assert zero_status(x) == ["zero_review", None]


# --- holdings selection and status -------------------------------------------


def test_split_adjusts_only_wcld_values() -> None:
    """WCLD holdings are multiplied by the split ratio; other tickers are not."""
    df = pd.DataFrame({"ticker": ["WCLD", "X"], "shares_cleaned": [10.0, 10.0]})

    out = transform._split_adjusted_wcld_values(df)

    assert out["shares_cleaned"].tolist() == [10.0 * WCLD_STOCK_SPLIT["ratio"], 10.0]


def test_filter_reports_keeps_reports_up_to_date() -> None:
    """Reports dated after ``as_of_date`` are dropped."""
    df = pd.concat(
        [
            report("2024-03-31", "2024-01-31", [1]),
            report("2024-06-30", "2024-01-31", [2]),
        ]
    )

    out = transform._filter_reports(df, "2024-03-31")

    assert out["report_date"].unique().tolist() == [pd.Timestamp("2024-03-31")]


def test_latest_report_wins_and_changes_are_revised() -> None:
    """The latest report's value is used; it is "revised" if it differs."""
    df = pd.concat(
        [
            report("2024-03-31", "2024-01-31", [10, 10, 10]),
            report("2024-06-30", "2024-02-29", [10, 12, 12, 12, 12]),
        ]
    )

    out = transform.transform_holdings(df, "2024-06-30")

    assert by_month(out, "shares_cleaned") == {
        "2024-01": 10,
        "2024-02": 10,
        "2024-03": 12,
        "2024-04": 12,
        "2024-05": 12,
        "2024-06": 12,
    }
    assert by_month(out, "holdings_status") == {
        "2024-01": "reported",
        "2024-02": "reported",
        "2024-03": "revised",
        "2024-04": "reported",
        "2024-05": "reported",
        "2024-06": "reported",
    }


def test_null_in_latest_report_is_brought_forward() -> None:
    """If the latest report is blank, the earlier report's value is used."""
    df = pd.concat(
        [
            report("2024-03-31", "2024-01-31", [10, 10, 10]),
            report("2024-06-30", "2024-03-31", [np.nan, 11, 11, 11]),
        ]
    )

    out = transform.transform_holdings(df, "2024-06-30")

    mar = out[out["date"] == pd.Timestamp("2024-03-31")].iloc[0]
    assert mar["shares_cleaned"] == 10
    assert mar["holdings_status"] == "brought forward"


def test_missing_month_is_rolled_forward() -> None:
    """A month after the last reported month carries the last value forward."""
    out = transform.transform_holdings(
        report("2024-03-31", "2024-01-31", [10, 11]), "2024-03-31"
    )

    mar = out[out["date"] == pd.Timestamp("2024-03-31")].iloc[0]
    assert mar["shares_cleaned"] == 11
    assert mar["holdings_status"] == "rolled_forward"


def test_nulled_zero_replaced_by_earlier_report_is_zero_revised() -> None:
    """An edge zero in the latest report falls back to the earlier report's value."""
    df = pd.concat(
        [
            report("2024-03-31", "2024-01-31", [10, 10, 10]),
            report("2024-06-30", "2024-03-31", [0, 10, 10, 10]),
        ]
    )

    out = transform.transform_holdings(df, "2024-06-30")

    mar = out[out["date"] == pd.Timestamp("2024-03-31")].iloc[0]
    assert mar["shares_cleaned"] == 10
    assert mar["holdings_status"] == "zero_revised"


def test_dropout_is_renamed_zero_revised() -> None:
    """An interior dropout is filled from the month before and shown as revised."""
    out = transform.transform_holdings(
        report("2024-03-31", "2024-01-31", [10, 0, 10]), "2024-03-31"
    )

    feb = out[out["date"] == pd.Timestamp("2024-02-29")].iloc[0]
    assert feb["holdings_status"] == "zero_revised"
    assert feb["shares_cleaned"] == 10


def test_confirmed_zero_is_reported_as_zero() -> None:
    """A confirmed zero keeps 0 with status "reported"."""
    df = pd.concat(
        [
            report("2024-03-31", "2024-01-31", [5, 0, 5]),
            report("2024-06-30", "2024-02-29", [0, 5, 5]),
        ]
    )

    out = transform.transform_holdings(df, "2024-06-30")

    feb = out[out["date"] == pd.Timestamp("2024-02-29")].iloc[0]
    assert feb["shares_cleaned"] == 0
    assert feb["holdings_status"] == "reported"


def test_unreplaced_zero_stays_null_and_blocks_roll_forward() -> None:
    """Trailing zeros with no earlier value stay null, and so does the month after."""
    out = transform.transform_holdings(
        report("2024-04-30", "2024-01-31", [10, 10, 0, 0]), "2024-05-31"
    )

    assert by_month(out, "holdings_status") == {
        "2024-01": "reported",
        "2024-02": "reported",
        "2024-03": "zero_review",
        "2024-04": "zero_review",
        "2024-05": "zero_review",
    }
    assert out["shares_cleaned"].isna().tolist() == [False, False, True, True, True]


def test_transform_holdings_fills_grid_for_every_client_and_ticker() -> None:
    """Every client x ticker x month-end appears once, up to ``as_of_date``."""
    df = pd.concat(
        [
            report("2024-02-29", "2024-01-31", [1, 1], client="C1", ticker="X"),
            report("2024-02-29", "2024-01-31", [2, 2], client="C2", ticker="Y"),
        ]
    )

    out = transform.transform_holdings(df, "2024-03-31")

    assert len(out) == 2 * 2 * 3
    assert not out.duplicated(transform.KEYS).any()
    assert set(out.columns) >= {*transform.KEYS, "shares_cleaned", "holdings_status"}


# --- NAV --------------------------------------------------------------------


def test_split_adjust_wcld_nav_divides_pre_split_only() -> None:
    """WCLD NAVs before the split date are divided; later and other IDs are not."""
    split_day = pd.Timestamp(WCLD_STOCK_SPLIT["from_date"])
    df = pd.DataFrame(
        {
            "wt_id": [WCLD_ID, WCLD_ID, 1],
            "date": [split_day - pd.Timedelta(days=1), split_day, split_day],
            "nav_cleaned": [30.0, 10.0, 30.0],
        }
    )

    out = transform._split_adjust_wcld_nav(df)

    assert out["nav_cleaned"].tolist() == pytest.approx(
        [30.0 / WCLD_STOCK_SPLIT["ratio"], 10.0, 30.0]
    )


def test_transform_nav_fills_every_day_from_first_january() -> None:
    """Gaps are forward-filled, days before the first NAV are back-filled."""
    df = pd.DataFrame(
        {
            "wt_id": pd.array([1, 1], dtype="Int64"),
            "date": pd.to_datetime(["2024-01-03", "2024-01-05"]),
            "nav": [10.0, 11.0],
            "nav_cleaned": [10.0, 11.0],
        }
    )

    out = transform.transform_nav(df)

    assert list(out.columns) == ["wt_id", "date", "nav", "nav_cleaned", "nav_status"]
    assert out["date"].tolist() == list(pd.date_range("2024-01-01", "2024-01-05"))
    assert out["nav_cleaned"].tolist() == [10.0, 10.0, 10.0, 10.0, 11.0]
    assert out["nav_status"].tolist() == [
        "estimated",
        "estimated",
        "recorded",
        "estimated",
        "recorded",
    ]
    assert out["nav"].isna().tolist() == [True, True, False, True, False]


def test_transform_nav_does_not_fill_across_wt_ids() -> None:
    """Each WT ID is filled from its own NAVs only."""
    df = pd.DataFrame(
        {
            "wt_id": pd.array([1, 2, 2], dtype="Int64"),
            "date": pd.to_datetime(["2024-01-01", "2024-01-02", "2024-01-03"]),
            "nav": [1.0, 2.0, 3.0],
            "nav_cleaned": [1.0, 2.0, 3.0],
        }
    )

    out = transform.transform_nav(df).set_index(["wt_id", "date"])["nav_cleaned"]

    assert out.loc[(2, pd.Timestamp("2024-01-01"))] == 2.0
    assert out.loc[(1, pd.Timestamp("2024-01-03"))] == 1.0
