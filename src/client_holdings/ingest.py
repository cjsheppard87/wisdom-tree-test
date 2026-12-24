"""Read the partner workbook as-is, with no type or date coercion.

Cleaning happens in ``clean``. The product reference table is hard-coded here.
"""

import logging
from pathlib import Path

import pandas as pd

from client_holdings.config import DATA_PATH, FILENAME

logger = logging.getLogger(__name__)

NAV_SHEET = "NAV Data"
INPUT_PATH = DATA_PATH / FILENAME


def _load_sheet(path: str | Path, sheet_name: str) -> pd.DataFrame:
    """Read one sheet with every cell kept as its raw value."""
    df = pd.read_excel(path, sheet_name=sheet_name, dtype=object)
    logger.debug("Read sheet %r: %d rows x %d columns", sheet_name, *df.shape)
    return df


def load_nav(
    path: str | Path = INPUT_PATH, sheet_name: str = NAV_SHEET
) -> pd.DataFrame:
    """Read the raw NAV sheet (``WT ID``, ``Date``, ``NAV``).

    Args:
        path: Path to the partner workbook.
        sheet_name: Name of the NAV sheet.

    Returns:
        The sheet as read, every column ``object``. ``clean_nav`` parses it.
    """
    logger.info("Loading NAV from sheet %r in %s", sheet_name, Path(path).name)
    df = _load_sheet(path, sheet_name)
    logger.info("Loaded %d NAV rows", len(df))
    return df


def _list_client_sheets(path: str | Path) -> list[str]:
    """Return the names of all sheets starting with ``"Client"``, in workbook order."""
    with pd.ExcelFile(path) as workbook:
        return [
            name
            for name in workbook.sheet_names
            if isinstance(name, str) and name.startswith("Client")
        ]


def _transpose_holdings(df: pd.DataFrame) -> pd.DataFrame:
    """Reshape a holdings sheet to one row per ticker and month-end column."""
    return df.melt(id_vars="ticker", var_name="date", value_name="shares")


def _load_holdings_sheet(path: str | Path, sheet_name: str) -> pd.DataFrame:
    """Read one holdings sheet in long format, tagged with its ``sheet_name``."""
    df = _load_sheet(path, sheet_name)
    df = _transpose_holdings(df)
    df["sheet_name"] = sheet_name
    return df


def load_holdings(path: str | Path = INPUT_PATH) -> pd.DataFrame:
    """Read every ``Client*`` sheet and stack them in long format.

    Args:
        path: Path to the partner workbook.

    Returns:
        Columns ``ticker``, ``date`` (raw header text), ``shares`` (raw) and
        ``sheet_name``, sorted by sheet name. ``clean_holdings`` parses them.
    """
    logger.info("Loading holdings from %s", Path(path).name)
    sheet_names = _list_client_sheets(path)
    if not sheet_names:
        logger.warning("No sheets starting with 'Client' found in %s", path)
    else:
        logger.info("Found %d client sheets", len(sheet_names))
    dfs = [_load_holdings_sheet(path, sheet_name) for sheet_name in sheet_names]
    df = pd.concat(dfs, ignore_index=True)
    logger.info("Loaded %d holdings rows", len(df))
    return df.sort_values(["sheet_name"]).reset_index(drop=True)


def load_product() -> pd.DataFrame:
    """Return the product reference table (hard-coded, not in the workbook).

    Columns ``wt_id``, ``ticker``, ``product_name`` and the current
    ``expense_ratio``. Dated changes are in ``config.EXPENSE_RATIO_CHANGES``.
    """
    return pd.DataFrame(
        {
            "wt_id": [1001310, 1001513, 1001656, 3105371],
            "ticker": ["CRUD", "BRNT", "GGRA", "WCLD"],
            "product_name": [
                "WisdomTree WTI Crude Oil",
                "WisdomTree Brent Crude Oil",
                "WisdomTree Global Quality Dividend Growth",
                "WisdomTree Cloud Computing UCITS ETF",
            ],
            "expense_ratio": [
                0.0049,
                0.0049,
                0.0038,
                0.004,
            ],
        }
    )
