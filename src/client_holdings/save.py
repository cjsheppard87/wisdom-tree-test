"""Write output tables to the figures folder."""

import pandas as pd

from client_holdings.config import FIGURES_PATH


def save_figures(df: pd.DataFrame, metric: str) -> None:
    """Save ``df`` as ``<metric>.csv`` in ``FIGURES_PATH``."""
    df.to_csv(FIGURES_PATH / f"{metric}.csv", index=False)
