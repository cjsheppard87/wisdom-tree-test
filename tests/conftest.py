"""Shared pytest fixtures for the client_holdings test suite."""

from collections.abc import Callable

import pandas as pd
import pytest


@pytest.fixture
def product() -> pd.DataFrame:
    """Two-product reference table, in the shape ``load_product`` returns."""
    return pd.DataFrame(
        {
            "wt_id": [1, 2],
            "ticker": ["X", "Y"],
            "product_name": ["Product X", "Product Y"],
            "expense_ratio": [0.01, 0.02],
        }
    )


@pytest.fixture
def make_nav() -> Callable[..., pd.DataFrame]:
    """Return a builder for a daily NAV table, in the shape ``transform_nav`` gives.

    ``navs`` maps a date to its NAV; other days get the default ``nav``.
    """

    def build(
        wt_id: int,
        start: str,
        end: str,
        nav: float = 1.0,
        navs: dict[str, float] | None = None,
    ) -> pd.DataFrame:
        dates = pd.date_range(start, end, freq="D")
        values = pd.Series(nav, index=dates)
        for day, value in (navs or {}).items():
            values[pd.Timestamp(day)] = value
        return pd.DataFrame(
            {
                "wt_id": wt_id,
                "date": dates,
                "nav": values.to_numpy(),
                "nav_cleaned": values.to_numpy(),
                "nav_status": "recorded",
            }
        )

    return build


@pytest.fixture
def make_holdings() -> Callable[[list[tuple]], pd.DataFrame]:
    """Return a builder for a ``transform_holdings``-shaped table.

    Each row is ``(client, ticker, date, shares_cleaned, holdings_status)``.
    """

    def build(rows: list[tuple]) -> pd.DataFrame:
        df = pd.DataFrame(
            rows,
            columns=["client", "ticker", "date", "shares_cleaned", "holdings_status"],
        )
        df["date"] = pd.to_datetime(df["date"])
        return df

    return build
