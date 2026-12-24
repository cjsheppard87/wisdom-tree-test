"""Tests for client_holdings.schema."""

import numpy as np
import pandas as pd
import pandera.errors as pa_errors
import pytest

from client_holdings.schema import HOLDINGS_SCHEMA, NAV_SCHEMA


def dates(*values: str) -> pd.Series:
    """Datetime series at microsecond precision, as the clean step produces."""
    return pd.Series(pd.to_datetime(list(values))).astype("datetime64[us]")


@pytest.fixture
def nav() -> pd.DataFrame:
    """A valid ``clean_nav``-shaped table."""
    return pd.DataFrame(
        {
            "wt_id": pd.array([1, 1, 2], dtype="Int64"),
            "date": dates("2024-01-02", "2024-01-03", "2024-01-02"),
            "nav": [0.05, 10.0, 20.0],
            "nav_cleaned": [5.0, 10.0, 20.0],
        }
    )


@pytest.fixture
def holdings() -> pd.DataFrame:
    """A valid ``clean_holdings``-shaped table."""
    return pd.DataFrame(
        {
            "client": ["Client1", "Client1", "Client2"],
            "ticker": ["CRUD", "CRUD", "WCLD"],
            "date": dates("2024-01-31", "2024-02-29", "2024-03-31"),
            "shares": [100.0, 0.0, 50.0],
            "report_date": dates("2024-03-31", "2024-03-31", "2024-03-31"),
        }
    )


# --- NAV_SCHEMA --------------------------------------------------------------


def test_nav_schema_accepts_valid_table(nav: pd.DataFrame) -> None:
    """A valid table passes unchanged."""
    pd.testing.assert_frame_equal(NAV_SCHEMA.validate(nav), nav)


def test_nav_schema_coerces_types(nav: pd.DataFrame) -> None:
    """Object NAVs become float and plain-int WT IDs become ``Int64``."""
    nav = nav.astype({"wt_id": "int64", "nav": object, "nav_cleaned": object})

    out = NAV_SCHEMA.validate(nav)

    assert str(out["wt_id"].dtype) == "Int64"
    assert out["nav"].dtype == "float64"
    assert out["nav_cleaned"].dtype == "float64"


def test_nav_schema_drops_extra_columns(nav: pd.DataFrame) -> None:
    """``strict="filter"`` removes columns the schema does not know."""
    out = NAV_SCHEMA.validate(nav.assign(extra=1))

    assert "extra" not in out.columns


@pytest.mark.parametrize(
    ("column", "value"),
    [
        ("nav", 0.0),
        ("nav", -1.0),
        ("nav_cleaned", 0.5),
        ("nav", np.nan),
        ("nav_cleaned", np.nan),
        ("wt_id", pd.NA),
        ("date", pd.NaT),
    ],
)
def test_nav_schema_rejects_bad_values(
    nav: pd.DataFrame, column: str, value: object
) -> None:
    """Non-positive NAVs, NAVs left below 1, and nulls fail."""
    nav.loc[0, column] = value

    with pytest.raises(pa_errors.SchemaError):
        NAV_SCHEMA.validate(nav)


def test_nav_schema_rejects_duplicate_wt_id_and_date(nav: pd.DataFrame) -> None:
    """Each WT ID and date appears once."""
    with pytest.raises(pa_errors.SchemaError):
        NAV_SCHEMA.validate(pd.concat([nav, nav.iloc[[0]]], ignore_index=True))


def test_nav_schema_rejects_missing_column(nav: pd.DataFrame) -> None:
    """Every schema column must be present."""
    with pytest.raises(pa_errors.SchemaError):
        NAV_SCHEMA.validate(nav.drop(columns="nav_cleaned"))


# --- HOLDINGS_SCHEMA ---------------------------------------------------------


def test_holdings_schema_accepts_valid_table(holdings: pd.DataFrame) -> None:
    """A valid table passes, zeros included."""
    out = HOLDINGS_SCHEMA.validate(holdings)

    assert out["shares"].tolist() == [100.0, 0.0, 50.0]


def test_holdings_schema_coerces_shares_to_float(holdings: pd.DataFrame) -> None:
    """Mixed int, float and numeric-text shares become float."""
    holdings["shares"] = pd.Series([100, "0", 50.5], dtype=object)

    out = HOLDINGS_SCHEMA.validate(holdings)

    assert out["shares"].dtype == "float64"
    assert out["shares"].tolist() == [100.0, 0.0, 50.5]


def test_holdings_schema_drops_extra_columns(holdings: pd.DataFrame) -> None:
    """``strict="filter"`` removes columns the schema does not know."""
    out = HOLDINGS_SCHEMA.validate(holdings.assign(sheet_name="x"))

    assert "sheet_name" not in out.columns


@pytest.mark.parametrize(
    ("column", "value"),
    [
        ("client", "Client"),
        ("client", "client1"),
        ("client", "NAV Data"),
        ("shares", -1.0),
        ("shares", np.nan),
        ("ticker", None),
        ("date", pd.Timestamp("2024-01-15")),
        ("report_date", pd.Timestamp("2024-02-29")),
    ],
)
def test_holdings_schema_rejects_bad_values(
    holdings: pd.DataFrame, column: str, value: object
) -> None:
    """Bad client names, negative or null shares, null tickers and wrong dates fail.

    A date must be a month-end, a report date a quarter-end.
    """
    holdings[column] = holdings[column].astype(object)
    holdings.loc[0, column] = value
    if column in ("date", "report_date"):
        holdings[column] = holdings[column].astype("datetime64[us]")

    with pytest.raises(pa_errors.SchemaError):
        HOLDINGS_SCHEMA.validate(holdings)


def test_holdings_schema_rejects_non_numeric_shares(holdings: pd.DataFrame) -> None:
    """Text that is not a number cannot be coerced to float.

    A failed coercion raises ``SchemaErrors`` (plural), not ``SchemaError``.
    """
    holdings["shares"] = pd.Series([100, "n/a", 50], dtype=object)

    with pytest.raises(pa_errors.SchemaErrors, match="coerce"):
        HOLDINGS_SCHEMA.validate(holdings)


def test_holdings_schema_rejects_month_after_report_date(
    holdings: pd.DataFrame,
) -> None:
    """A month later than its report date fails the table-level check."""
    holdings.loc[2, "date"] = pd.Timestamp("2024-04-30")

    with pytest.raises(pa_errors.SchemaError, match="date after its report date"):
        HOLDINGS_SCHEMA.validate(holdings)


def test_holdings_schema_rejects_duplicate_rows(holdings: pd.DataFrame) -> None:
    """Each client, ticker, month and report appears once."""
    with pytest.raises(pa_errors.SchemaError):
        HOLDINGS_SCHEMA.validate(
            pd.concat([holdings, holdings.iloc[[0]]], ignore_index=True)
        )


def test_holdings_schema_allows_same_month_in_two_reports(
    holdings: pd.DataFrame,
) -> None:
    """Overlapping reports may repeat a client, ticker and month."""
    later = holdings.iloc[[0]].assign(report_date=dates("2024-06-30"))

    HOLDINGS_SCHEMA.validate(pd.concat([holdings, later], ignore_index=True))
