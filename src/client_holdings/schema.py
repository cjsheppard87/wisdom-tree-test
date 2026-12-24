"""Pandera schemas for the cleaned NAV and holdings tables and the metric outputs."""

import pandas as pd
import pandera.pandas as pa

NAV_RESCALE_THRESHOLD = 1

NAV_SCHEMA = pa.DataFrameSchema(
    {
        "wt_id": pa.Column("Int64", nullable=False, coerce=True),
        "date": pa.Column("datetime64[us]", nullable=False),
        "nav": pa.Column(float, pa.Check.gt(0), nullable=False, coerce=True),
        "nav_cleaned": pa.Column(
            float, pa.Check.ge(NAV_RESCALE_THRESHOLD), nullable=False, coerce=True
        ),
    },
    unique=["wt_id", "date"],
    strict="filter",
)
"""``clean_nav`` output: one positive NAV per WT ID and date, none left below 1."""

HOLDINGS_SCHEMA = pa.DataFrameSchema(
    {
        "client": pa.Column(str, pa.Check.str_matches(r"^Client\d+$"), coerce=True),
        "ticker": pa.Column(str, coerce=True),
        "date": pa.Column(
            "datetime64[us]",
            pa.Check(lambda s: s.dt.is_month_end, error="not a month-end"),
        ),
        "shares": pa.Column(float, pa.Check.ge(0), nullable=False, coerce=True),
        "report_date": pa.Column(
            "datetime64[us]",
            pa.Check(lambda s: s.dt.is_quarter_end, error="not a quarter-end"),
        ),
    },
    checks=pa.Check(
        lambda df: df["date"] <= df["report_date"], error="date after its report date"
    ),
    unique=["client", "ticker", "date", "report_date"],
    strict="filter",
)

HOLDINGS_STATUSES = [
    "reported",
    "revised",
    "brought forward",
    "rolled_forward",
    "zero_revised",
    "zero_review",
]


AUM_SCHEMA = pa.DataFrameSchema(
    {
        "client": pa.Column(str, pa.Check.str_matches(r"^Client\d+$"), coerce=True),
        "product_name": pa.Column(str, coerce=True),
        "month": pa.Column("datetime64[us]"),
        "aum_usd": pa.Column(float, pa.Check.ge(0), nullable=True, coerce=True),
        "holdings_status": pa.Column(
            str, pa.Check.isin(HOLDINGS_STATUSES), coerce=True
        ),
    },
    checks=pa.Check(
        lambda df: df["aum_usd"].notna() | df["holdings_status"].eq("zero_review"),
        error="null aum_usd on a row that is not zero_review",
    ),
    unique=["client", "product_name", "month"],
    strict=True,
)
"""``monthly_aum`` output: AUM of 0 or more, null only on ``zero_review`` rows."""

REVENUE_SCHEMA = pa.DataFrameSchema(
    {
        "client": pa.Column(str, pa.Check.str_matches(r"^Client\d+$"), coerce=True),
        "product_name": pa.Column(str, coerce=True),
        "month": pa.Column(pd.PeriodDtype("M")),
        "revenue_usd": pa.Column(float, pa.Check.ge(0), nullable=True, coerce=True),
        "holdings_status": pa.Column(
            str, pa.Check.isin(HOLDINGS_STATUSES), coerce=True
        ),
    },
    checks=pa.Check(
        lambda df: df["revenue_usd"].notna() | df["holdings_status"].eq("zero_review"),
        error="null revenue_usd on a row that is not zero_review",
    ),
    unique=["client", "product_name", "month"],
    strict=True,
)
"""``monthly_revenue`` output: revenue of 0 or more, null only on ``zero_review``
rows. ``month`` is a monthly period.
"""

NET_FLOW_SCHEMA = pa.DataFrameSchema(
    {
        "client": pa.Column(str, pa.Check.str_matches(r"^Client\d+$"), coerce=True),
        "product_name": pa.Column(str, coerce=True),
        "month": pa.Column("datetime64[us]"),
        "net_flow_usd": pa.Column(float, nullable=True, coerce=True),
        "holdings_status": pa.Column(
            str, pa.Check.isin(HOLDINGS_STATUSES), coerce=True
        ),
    },
    unique=["client", "product_name", "month"],
    strict=True,
)
"""``monthly_net_flow`` output: net flow of any sign, null in a first month or
next to a null holding.
"""
