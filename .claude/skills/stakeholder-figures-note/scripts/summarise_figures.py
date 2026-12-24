"""Summarise the figures CSVs by holdings_status, as evidence for the stakeholder note.

Usage:
    python summarise_figures.py [FIGURES_DIR]

FIGURES_DIR defaults to ./figures. Reads aum.csv, revenue.csv and netflow.csv and
prints a markdown fact sheet: totals, the share of each metric by status, where
each non-reported status sits (client, product, months), the latest month, and
cross-file consistency. It only counts; judging what the numbers mean is left to
whoever writes the note.
"""

import sys
from pathlib import Path

import pandas as pd

FILES = {
    "AUM": ("aum.csv", "aum_usd"),
    "Revenue": ("revenue.csv", "revenue_usd"),
    "Net flow": ("netflow.csv", "net_flow_usd"),
}
KEYS = ["client", "product_name", "month"]
STATUS_ORDER = [
    "reported",
    "revised",
    "brought forward",
    "zero_revised",
    "rolled_forward",
    "zero_review",
]


def money(value: float) -> str:
    """Format a dollar amount as $1.23tn / $4.5bn / $6.7m / $8.9k."""
    if pd.isna(value):
        return "n/a"
    sign = "-" if value < 0 else ""
    value = abs(value)
    for size, unit in [(1e12, "tn"), (1e9, "bn"), (1e6, "m"), (1e3, "k")]:
        if value >= size:
            return f"{sign}${value / size:,.2f}{unit}"
    return f"{sign}${value:,.0f}"


def load(figures_dir: Path) -> dict[str, pd.DataFrame]:
    """Read the three CSVs, with ``month`` as YYYY-MM text and ``value`` numeric."""
    tables = {}
    for metric, (filename, column) in FILES.items():
        path = figures_dir / filename
        if not path.exists():
            sys.exit(f"Missing {path}. Run the pipeline to produce it.")
        df = pd.read_csv(path)
        expected = {*KEYS, column, "holdings_status"}
        if not expected <= set(df.columns):
            sys.exit(f"{path} lacks columns {sorted(expected - set(df.columns))}")
        df["month"] = df["month"].astype(str).str[:7]
        df = df.rename(columns={column: "value"})
        tables[metric] = df
    return tables


def ordered(statuses: pd.Index) -> list[str]:
    """Statuses in confidence order, unknown ones last."""
    known = [s for s in STATUS_ORDER if s in statuses]
    return known + sorted(set(statuses) - set(known))


def month_span(months: pd.Series) -> str:
    """Compact list of months: up to four listed, otherwise a count and range."""
    values = sorted(months.unique())
    if len(values) <= 4:
        return ", ".join(values)
    return f"{len(values)} months between {values[0]} and {values[-1]}"


def status_table(df: pd.DataFrame, metric: str) -> list[str]:
    """Rows, nulls, total and share of absolute value per status."""
    lines = [
        "| status | rows | null rows | total | share of abs. value |",
        "|---|---|---|---|---|",
    ]
    abs_total = df["value"].abs().sum()
    for status in ordered(pd.Index(df["holdings_status"].unique())):
        part = df[df["holdings_status"] == status]
        share = part["value"].abs().sum() / abs_total if abs_total else 0
        lines.append(
            f"| {status} | {len(part)} | {part['value'].isna().sum()} | "
            f"{money(part['value'].sum())} | {share:.1%} |"
        )
    lines.append(
        f"| **all** | {len(df)} | {df['value'].isna().sum()} | "
        f"{money(df['value'].sum())} | 100% |"
    )
    return lines


def where(df: pd.DataFrame) -> list[str]:
    """Client, product and months for every non-reported status."""
    lines = []
    others = df[df["holdings_status"] != "reported"]
    for status in ordered(pd.Index(others["holdings_status"].unique())):
        part = others[others["holdings_status"] == status]
        lines.append(f"- **{status}** ({len(part)} rows):")
        groups = part.groupby(["client", "product_name"])["month"]
        for (client, product), months in groups:
            lines.append(f"  - {client} / {product}: {month_span(months)}")
    return lines


def latest_month(df: pd.DataFrame) -> list[str]:
    """Status mix and value of the latest month."""
    month = df["month"].max()
    part = df[df["month"] == month]
    mix = part["holdings_status"].value_counts()
    mix_text = ", ".join(f"{s}={mix[s]}" for s in ordered(mix.index))
    return [f"- Latest month {month}: {mix_text}; total {money(part['value'].sum())}"]


def net_flow_exposure(df: pd.DataFrame) -> list[str]:
    """Net flow compares two month-ends, so count rows whose previous month is weak."""
    df = df.sort_values(KEYS)
    previous = df.groupby(["client", "product_name"])["holdings_status"].shift()
    first = previous.isna()
    touched = (df["holdings_status"] == "reported") & previous.notna()
    touched &= previous != "reported"
    return [
        f"- First month per client/product (no previous month, empty by design): "
        f"{first.sum()} rows",
        f"- Rows marked reported whose previous month is not reported: "
        f"{touched.sum()} (their flow uses a less certain starting point)",
    ]


def coverage(df: pd.DataFrame) -> list[str]:
    """Work out the period facts the note depends on, so nothing is hard-coded.

    ``rolled_forward`` marks a month no partner report covers; its holding was
    carried from the last earlier month that had one.
    """
    df = df.sort_values(KEYS)
    series = [df["client"], df["product_name"]]
    rolled = df["holdings_status"] == "rolled_forward"
    source = df["month"].where(~rolled).groupby(series).ffill()
    rolled_months = sorted(df.loc[rolled, "month"].unique())
    covered = sorted(set(df["month"]) - set(rolled_months))
    review_months = sorted(
        df.loc[df["holdings_status"] == "zero_review", "month"].unique()
    )
    lines = [
        f"- Period: {df['month'].min()} to {df['month'].max()}",
        f"- Last month with no carried-forward rows: "
        f"{covered[-1] if covered else 'none'}",
    ]
    if rolled_months:
        lines.append(
            f"- Months with carried-forward (rolled_forward) rows: "
            f"{', '.join(rolled_months)}; carried from "
            f"{', '.join(sorted(source[rolled].dropna().unique()))}"
        )
        last = df[df["month"] == df["month"].max()]
        share = (last["holdings_status"] == "rolled_forward").mean()
        lines.append(
            f"- Share of rows in the latest month carried forward: {share:.0%}"
        )
    else:
        lines.append("- No carried-forward months: every month has a partner report")
    lines.append(
        f"- Months with missing values (zero_review): "
        f"{', '.join(review_months) if review_months else 'none'}"
    )
    return lines


def clients(tables: dict[str, pd.DataFrame]) -> list[str]:
    """Per-client totals and the biggest drivers, for the note's client soundbites.

    Revenue and net flow are summed over the whole period. AUM is a balance, so it
    is taken at the last month with no carried-forward rows. "Less certain" is the
    share of the client's absolute value on rows that are not reported or revised.
    """
    aum, revenue, flow = tables["AUM"], tables["Revenue"], tables["Net flow"]
    solid = ["reported", "revised"]
    rolled = set(aum.loc[aum["holdings_status"] == "rolled_forward", "month"])
    covered = max(set(aum["month"]) - rolled)

    def uncertain(df: pd.DataFrame) -> pd.Series:
        weak = df["value"].abs().where(~df["holdings_status"].isin(solid), 0)
        return (
            weak.groupby(df["client"]).sum()
            / df["value"].abs().groupby(df["client"]).sum()
        )

    table = pd.DataFrame(
        {
            "revenue": revenue.groupby("client")["value"].sum(),
            "net_flow": flow.groupby("client")["value"].sum(),
            "aum": aum[aum["month"] == covered].groupby("client")["value"].sum(),
            "rev_uncertain": uncertain(revenue),
            "flow_uncertain": uncertain(flow),
        }
    ).sort_values("revenue", ascending=False)
    table["rev_share"] = table["revenue"] / table["revenue"].sum()

    lines = [
        f"Revenue and net flow are totals for the period; AUM is at {covered} "
        "(last month with no carried-forward rows).",
        "",
        "| client | revenue | share of revenue | net flow | AUM | "
        "less certain (rev / flow) |",
        "|---|---|---|---|---|---|",
    ]
    for client, row in table.iterrows():
        lines.append(
            f"| {client} | {money(row['revenue'])} | {row['rev_share']:.0%} | "
            f"{money(row['net_flow'])} | {money(row['aum'])} | "
            f"{row['rev_uncertain']:.0%} / {row['flow_uncertain']:.0%} |"
        )

    def top(df: pd.DataFrame, largest: bool) -> str:
        totals = df.groupby(["client", "product_name"])["value"].sum()
        key = totals.idxmax() if largest else totals.idxmin()
        return f"{key[0]} / {key[1]} ({money(totals[key])})"

    lines += [
        "",
        f"- Biggest revenue earner (client / product): {top(revenue, True)}",
        f"- Biggest net inflow (client / product): {top(flow, True)}",
        f"- Biggest net outflow (client / product): {top(flow, False)}",
    ]
    return lines


def consistency(tables: dict[str, pd.DataFrame]) -> list[str]:
    """Check the three files cover the same keys with the same statuses."""
    base = tables["AUM"].set_index(KEYS)["holdings_status"]
    lines = []
    for metric in ("Revenue", "Net flow"):
        other = tables[metric].set_index(KEYS)["holdings_status"]
        joined = base.to_frame("aum").join(other.rename("other"), how="outer")
        missing = joined.isna().any(axis=1).sum()
        differ = (joined["aum"] != joined["other"]).sum() - missing
        lines.append(
            f"- AUM vs {metric}: {missing} rows on one side only, "
            f"{differ} rows with a different status"
        )
    return lines


def main() -> None:
    """Print the fact sheet."""
    figures_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("figures")
    tables = load(figures_dir)
    aum = tables["AUM"]
    out = [
        "# Figures fact sheet",
        "",
        f"- Clients: {aum['client'].nunique()}, products: "
        f"{aum['product_name'].nunique()}, months: {aum['month'].min()} to "
        f"{aum['month'].max()} ({aum['month'].nunique()})",
        "- Values are in USD (assumed; the partner workbook does not state it).",
        "",
        "## Period and coverage",
        "",
        *coverage(aum),
    ]
    for metric, df in tables.items():
        out += ["", f"## {metric}", ""]
        out += status_table(df, metric)
        out += [""] + latest_month(df)
        if metric == "Net flow":
            out += net_flow_exposure(df)
    out += ["", "## Clients", ""] + clients(tables)
    out += ["", "## Cross-file consistency", ""] + consistency(tables)
    out += [
        "",
        "## Where non-reported statuses sit",
        "",
        "Taken from AUM; revenue and net flow share these rows when the "
        "consistency check above shows 0 differences.",
        "",
    ] + where(aum)
    print("\n".join(out))


if __name__ == "__main__":
    main()
