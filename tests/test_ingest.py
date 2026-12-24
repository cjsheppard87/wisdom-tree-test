"""Tests for client_holdings.ingest."""

from pathlib import Path

import openpyxl
import pandas as pd
import pytest

from client_holdings import ingest
from client_holdings.config import WCLD_STOCK_SPLIT


@pytest.fixture
def workbook(tmp_path: Path) -> Path:
    """A small workbook: a NAV sheet, two client sheets and an unrelated sheet."""
    wb = openpyxl.Workbook()
    nav = wb.active
    nav.title = "NAV Data"
    nav.append(["WT ID", "Date", "NAV"])
    nav.append([1001310, "05/31/2024", 9.5])
    nav.append([1001310, "30/09/2024", 9.8])

    client1 = wb.create_sheet("Client1_2024-03-31")
    client1.append(["ticker", "2024-02-29", "2024-03-31"])
    client1.append(["BRNT", 100, 110.5])
    client1.append(["CRUD", 0, 200])

    wb.create_sheet("Notes").append(["ignore me"])

    client2 = wb.create_sheet("Client2_2024-09-30")
    client2.append(["ticker", "2024-31-08", "2024-30-09"])
    client2.append(["BRNT", 50, 60])

    path = tmp_path / "workbook.xlsx"
    wb.save(path)
    return path


def test_load_nav_keeps_raw_values(workbook: Path) -> None:
    """NAV is read as-is: original headers, text dates untouched, object dtype."""
    nav = ingest.load_nav(workbook)

    assert list(nav.columns) == ["WT ID", "Date", "NAV"]
    assert all(dtype == "object" for dtype in nav.dtypes)
    assert nav["Date"].tolist() == ["05/31/2024", "30/09/2024"]


def test_list_client_sheets_only_returns_client_sheets_in_order(
    workbook: Path,
) -> None:
    """Only sheets starting with "Client" are listed, in workbook order."""
    assert ingest._list_client_sheets(workbook) == [
        "Client1_2024-03-31",
        "Client2_2024-09-30",
    ]


def test_load_holdings_stacks_sheets_in_long_format(workbook: Path) -> None:
    """One row per sheet, ticker and month column, tagged with its sheet name."""
    holdings = ingest.load_holdings(workbook)

    assert list(holdings.columns) == ["ticker", "date", "shares", "sheet_name"]
    assert len(holdings) == 2 * 2 + 1 * 2
    assert set(holdings["sheet_name"]) == {"Client1_2024-03-31", "Client2_2024-09-30"}

    crud = holdings[holdings["ticker"] == "CRUD"].set_index("date")["shares"]
    assert crud.to_dict() == {"2024-02-29": 0, "2024-03-31": 200}


def test_load_holdings_keeps_header_dates_as_text(workbook: Path) -> None:
    """Header dates are not parsed, including the day-first ones."""
    holdings = ingest.load_holdings(workbook)
    client2 = holdings[holdings["sheet_name"] == "Client2_2024-09-30"]

    assert sorted(client2["date"]) == ["2024-30-09", "2024-31-08"]


def test_load_product_is_a_one_to_one_ticker_map() -> None:
    """Every ticker and WT ID appears once, with a positive expense ratio."""
    product = ingest.load_product()

    assert list(product.columns) == ["wt_id", "ticker", "product_name", "expense_ratio"]
    assert product["ticker"].is_unique
    assert product["wt_id"].is_unique
    assert (product["expense_ratio"] > 0).all()


def test_load_product_wcld_matches_split_config() -> None:
    """WCLD's WT ID agrees with the WT ID the stock split is applied to."""
    product = ingest.load_product().set_index("ticker")

    assert product.loc["WCLD", "wt_id"] == WCLD_STOCK_SPLIT["wt_id"]


def test_load_holdings_on_empty_client_list_raises(tmp_path: Path) -> None:
    """A workbook with no client sheets cannot be stacked."""
    wb = openpyxl.Workbook()
    wb.active.title = "NAV Data"
    path = tmp_path / "no_clients.xlsx"
    wb.save(path)

    with pytest.raises(ValueError):
        ingest.load_holdings(path)


def test_transpose_holdings_melts_month_columns() -> None:
    """Each month column becomes a row of ticker, date and shares."""
    wide = pd.DataFrame({"ticker": ["A"], "2024-01-31": [1], "2024-02-29": [2]})

    long = ingest._transpose_holdings(wide)

    assert long.to_dict("records") == [
        {"ticker": "A", "date": "2024-01-31", "shares": 1},
        {"ticker": "A", "date": "2024-02-29", "shares": 2},
    ]
