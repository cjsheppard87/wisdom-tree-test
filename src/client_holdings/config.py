"""Static reference data and business rules.

Paths, expense-ratio changes, the WCLD stock split and the default report date.
"""

from datetime import date
from pathlib import Path
from typing import TypedDict


class ExpenseRatioChange(TypedDict):
    """A dated change to one product's expense ratio."""

    ticker: str
    effective_date: date
    old_ratio: float
    new_ratio: float


class StockSplit(TypedDict):
    """A stock split: NAVs before ``from_date`` are divided by ``ratio``."""

    wt_id: int
    from_date: date
    ratio: int


# Project root: config.py -> client_holdings -> src -> <root>
PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_PATH = PROJECT_ROOT / "data"
FIGURES_PATH = PROJECT_ROOT / "figures"
FILENAME = "HistoricalClientHoldings 1.xlsx"

# Expense-ratio changes. ``new_ratio`` applies from ``effective_date`` (inclusive);
# ``old_ratio`` applies to days before it.
EXPENSE_RATIO_CHANGES: list[ExpenseRatioChange] = [
    {
        "ticker": "GGRA",
        "effective_date": date(2024, 6, 30),
        "old_ratio": 0.0028,  # 0.28%
        "new_ratio": 0.0038,  # 0.38%
    },
]

# Setting ``from_date`` to 1st April as this is where evidence of a split first
# occurs in the data.
WCLD_STOCK_SPLIT: StockSplit = {
    "wt_id": 3105371,
    "from_date": date(2024, 4, 1),
    "ratio": 3,
}

# Report Date (Quarterly)
REPORT_DATE = "2024-12-31"


# NAV constants
NAV_RESCALE_THRESHOLD = 1
NAV_RESCALE_MULTIPLIER = 100
