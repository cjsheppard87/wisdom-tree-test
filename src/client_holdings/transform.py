"""Transform cleaned holdings and NAV ready for the metrics.

Holdings: classify zeros, pick one value per client, ticker and month from
overlapping reports (latest wins), set its status, then apply the WCLD split.
NAV: apply the WCLD split and fill to one value per calendar day.
"""

import logging

import numpy as np
import pandas as pd

from client_holdings.config import WCLD_STOCK_SPLIT

logger = logging.getLogger(__name__)

KEYS = ["client", "ticker", "date"]


def _zero_across_report_edge(
    df: pd.DataFrame, is_zero: pd.Series, direction: int
) -> np.ndarray:
    """Check whether the neighbouring report shows 0 just past this report's edge.

    ``direction=1``: the next report, month after this report ends.
    ``direction=-1``: the previous report, month before this report starts.
    """
    report_keys = ["client", "ticker", "report_date"]
    reports = df[report_keys].drop_duplicates().sort_values("report_date")
    reports["neighbour"] = reports.groupby(["client", "ticker"])["report_date"].shift(
        -direction
    )
    neighbour = df.merge(reports, on=report_keys, how="left")["neighbour"].to_numpy()
    edge = df.groupby(report_keys)["date"].transform("max" if direction == 1 else "min")

    zero_lookup = pd.Series(
        is_zero.to_numpy(),
        index=pd.MultiIndex.from_arrays(
            [df["client"], df["ticker"], df["report_date"], df["date"]]
        ),
    )
    found = zero_lookup.reindex(
        pd.MultiIndex.from_arrays(
            [
                df["client"],
                df["ticker"],
                neighbour,
                edge + pd.offsets.MonthEnd(direction),
            ]
        )
    )
    return found.eq(True).to_numpy()


def _confirmed_zeros(
    df: pd.DataFrame, is_zero: pd.Series, leading: pd.Series, trailing: pd.Series
) -> pd.Series:
    """Flag zeros confirmed as real.

    True if another report also shows 0 for that client, ticker and month, or the
    zero's run continues across a report edge into the next or previous report.
    """
    in_other_report = (
        is_zero.groupby([df["client"], df["ticker"], df["date"]]).transform("sum") >= 2
    )
    continues_into_next = trailing & _zero_across_report_edge(df, is_zero, 1)
    continues_from_previous = leading & _zero_across_report_edge(df, is_zero, -1)
    return in_other_report | continues_into_next | continues_from_previous


def _classify_zeros(df: pd.DataFrame) -> pd.DataFrame:
    """Give every zero a ``zero_status`` and add ``shares_cleaned`` with zeros nulled.

    Per report, client and ticker; a text ``"0"`` counts. Later rules win:

    * ``"zero_review"`` (nulled): at or touching a report edge, or an interior
      run of 3+ zeros.
    * ``"zero_dropout"`` (nulled): an interior single zero or run of 2.
    * ``"zero_confirmed"`` (kept as 0): see ``_confirmed_zeros``.
    """
    keys = ["report_date", "client", "ticker"]
    df = df.sort_values([*keys, "date"]).copy()
    group = [df[k] for k in keys]
    value = pd.to_numeric(df["shares"], errors="coerce")
    is_zero = value.eq(0)

    nonzero = (value.ne(0) & value.notna()).groupby(group)
    nonzero_before = nonzero.cummax()
    nonzero_after = nonzero.transform(lambda s: s[::-1].cummax()[::-1])
    new_run = is_zero.ne(is_zero.groupby(group).shift())
    run_length = is_zero.groupby(new_run.cumsum()).transform("size")

    interior = is_zero & nonzero_before & nonzero_after
    leading = is_zero & ~nonzero_before
    trailing = is_zero & ~nonzero_after

    zero_status = pd.Series(None, index=df.index, dtype="object")
    zero_status[is_zero] = "zero_review"
    zero_status[interior & run_length.le(2)] = "zero_dropout"
    zero_status[_confirmed_zeros(df, is_zero, leading, trailing)] = "zero_confirmed"

    df["zero_status"] = zero_status
    df["shares_cleaned"] = value.mask(zero_status.isin(["zero_dropout", "zero_review"]))
    return df


def _filter_reports(df: pd.DataFrame, as_of_date: str | pd.Timestamp) -> pd.DataFrame:
    """Keep only rows from reports dated on or before ``as_of_date``."""
    return df[pd.to_datetime(df["report_date"]) <= pd.Timestamp(as_of_date)].copy()


def _pick_latest_non_null(df: pd.DataFrame) -> pd.DataFrame:
    """Keep the latest non-null value per client, ticker and month.

    Falls back to the latest (null) row if no report has a value. Adds helper
    columns ``latest_report``, ``latest_zero_status``, ``previous_value`` and
    ``has_value`` for ``_assign_status``.
    """
    df = df.sort_values("report_date")
    df["latest_report"] = df.groupby(KEYS)["report_date"].transform("max")
    df["latest_zero_status"] = df.groupby(KEYS)["zero_status"].transform(
        lambda s: s.iloc[-1]
    )
    last_value = df.groupby(KEYS)["shares_cleaned"].ffill()
    df["previous_value"] = last_value.groupby([df[k] for k in KEYS]).shift()
    df["has_value"] = df["shares_cleaned"].notna()
    return df.sort_values(["has_value", "report_date"]).groupby(KEYS).tail(1)


def _assign_status(df: pd.DataFrame) -> pd.DataFrame:
    """Set ``holdings_status`` and drop the helper columns.

    Precedence: the latest report's zero status (``"zero_dropout"``,
    ``"zero_review"``, or ``"reported"`` if confirmed), then ``"brought forward"``,
    ``"revised"`` and ``"reported"``.
    """
    zero_status = df["latest_zero_status"]
    revised = df["previous_value"].notna() & df["shares_cleaned"].ne(
        df["previous_value"]
    )
    df["holdings_status"] = np.select(
        [
            zero_status.eq("zero_dropout"),
            zero_status.eq("zero_review"),
            zero_status.eq("zero_confirmed"),
            df["report_date"] != df["latest_report"],
            revised,
        ],
        ["zero_dropout", "zero_review", "reported", "brought forward", "revised"],
        default="reported",
    )
    return df.drop(
        columns=[
            "latest_report",
            "latest_zero_status",
            "previous_value",
            "has_value",
            "zero_status",
        ]
    )


def _fill_missing_months(
    df: pd.DataFrame, as_of_date: str | pd.Timestamp
) -> pd.DataFrame:
    """Add missing month-ends up to ``as_of_date`` as ``"rolled_forward"``.

    Nulls are forward-filled per client and ticker; a null ``"zero_review"``
    stays null and the fill does not carry past it.
    """
    months = pd.date_range(df["date"].min(), pd.Timestamp(as_of_date), freq="ME")
    grid = pd.MultiIndex.from_product(
        [df["client"].unique(), df["ticker"].unique(), months], names=KEYS
    )
    df = df.set_index(KEYS).reindex(grid).reset_index()
    df["holdings_status"] = df["holdings_status"].fillna("rolled_forward")
    keep_null = df["holdings_status"].eq("zero_review") & df["shares_cleaned"].isna()
    # Each kept null starts a new block, so the fill cannot carry an earlier value
    # past it (e.g. October into December when November is a nulled zero).
    block = keep_null.groupby([df["client"], df["ticker"]]).cumsum()
    df["shares_cleaned"] = df.groupby(["client", "ticker", block])[
        "shares_cleaned"
    ].ffill()
    return df


def _clean_status(df: pd.DataFrame) -> pd.DataFrame:
    """Set the final status names.

    * ``"zero_dropout"`` -> ``"zero_revised"``.
    * ``"zero_review"`` with a value -> ``"zero_revised"``.
    * ``"rolled_forward"`` with no value -> ``"zero_review"``.
    """
    df["holdings_status"] = df["holdings_status"].replace(
        "zero_dropout", "zero_revised"
    )
    filled = df["holdings_status"].eq("zero_review") & df["shares_cleaned"].notna()
    df.loc[filled, "holdings_status"] = "zero_revised"
    unfilled = df["holdings_status"].eq("rolled_forward") & df["shares_cleaned"].isna()
    df.loc[unfilled, "holdings_status"] = "zero_review"
    return df


def _split_adjusted_wcld_values(df: pd.DataFrame) -> pd.DataFrame:
    """Multiply all WCLD holdings by the ``WCLD_STOCK_SPLIT`` ratio."""
    df["shares_cleaned"] = np.where(
        df["ticker"] == "WCLD",
        df["shares_cleaned"] * WCLD_STOCK_SPLIT["ratio"],
        df["shares_cleaned"],
    )
    return df


def transform_holdings(
    df: pd.DataFrame, as_of_date: str | pd.Timestamp
) -> pd.DataFrame:
    """Pick one holdings value per client, ticker and month from reports to a date.

    Final ``holdings_status``:

    * ``"reported"``: from the latest report, including confirmed zeros.
    * ``"revised"``: differs from the previous report's value.
    * ``"brought forward"``: latest report null; an earlier report's value used.
    * ``"zero_revised"``: a nulled zero replaced by an earlier report's value.
    * ``"zero_review"``: a nulled zero with no replacement, or a month after one;
      the value stays null.
    * ``"rolled_forward"``: a month no report covers (e.g. 2024-12-31); the last
      value is carried forward.

    Args:
        df: ``clean_holdings`` output.
        as_of_date: Only reports dated on or before this are used.

    Returns:
        One row per client, ticker and month-end up to ``as_of_date``.
    """
    df = _classify_zeros(df)
    df = _filter_reports(df, as_of_date)
    df = _pick_latest_non_null(df)
    df = _assign_status(df)
    df = _fill_missing_months(df, as_of_date)
    df = _clean_status(df)
    df = _split_adjusted_wcld_values(df)
    status_counts = df["holdings_status"].value_counts()
    logger.info(
        "Holdings status as of %s: %s",
        pd.Timestamp(as_of_date).date(),
        ", ".join(f"{status}={count}" for status, count in status_counts.items()),
    )
    return df.sort_values(KEYS).reset_index(drop=True)


def _split_adjust_wcld_nav(df: pd.DataFrame) -> pd.DataFrame:
    """Divide WCLD NAVs before the split date by the split ratio (post-split basis)."""
    pre_split = df["wt_id"].eq(WCLD_STOCK_SPLIT["wt_id"]) & df["date"].lt(
        pd.Timestamp(WCLD_STOCK_SPLIT["from_date"])
    )
    df["nav_cleaned"] = np.where(
        pre_split, df["nav_cleaned"] / WCLD_STOCK_SPLIT["ratio"], df["nav_cleaned"]
    )
    return df


def _fill_missing_nav_dates(df: pd.DataFrame) -> pd.DataFrame:
    """Fill NAV to one row per WT ID per calendar day.

    Runs from 1 January of the first year to the last NAV date. Added days get
    ``nav_status = "estimated"`` (others ``"recorded"``). ``nav_cleaned`` is
    forward-filled, then back-filled for days before the first NAV; ``nav`` is
    left as reported.
    """
    start = pd.Timestamp(year=df["date"].min().year, month=1, day=1)
    dates = pd.date_range(start, df["date"].max(), freq="D")
    grid = pd.MultiIndex.from_product(
        [df["wt_id"].unique(), dates], names=["wt_id", "date"]
    )
    df = df.set_index(["wt_id", "date"])[["nav", "nav_cleaned"]]
    df = df.reindex(grid).reset_index()
    df["nav_status"] = np.where(df["nav_cleaned"].isna(), "estimated", "recorded")
    df["nav_cleaned"] = df.groupby("wt_id")["nav_cleaned"].ffill()
    df["nav_cleaned"] = df.groupby("wt_id")["nav_cleaned"].bfill()
    return df


def transform_nav(df: pd.DataFrame) -> pd.DataFrame:
    """Apply the WCLD split to cleaned NAV, then fill every calendar day.

    Args:
        df: ``clean_nav`` output.

    Returns:
        Columns ``wt_id``, ``date``, ``nav``, ``nav_cleaned`` and ``nav_status``.
    """
    df = _split_adjust_wcld_nav(df)
    df = _fill_missing_nav_dates(df)
    logger.info("Added missing NAV rows, including weekends, as 'estimated'")
    return df
