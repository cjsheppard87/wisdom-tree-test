"""Run the pipeline end to end and provide the command-line entry point.

Usage:
    client-holdings --report-date 2024-12-31
    python -m client_holdings.pipeline --report-date 2024-12-31

If no report date is given, ``REPORT_DATE`` from ``config`` is used.
Progress is logged to the terminal; add ``--verbose`` for per-sheet detail.
"""

import argparse
import logging
import re
from datetime import date

from client_holdings.aum import monthly_aum
from client_holdings.clean import clean_holdings, clean_nav
from client_holdings.config import REPORT_DATE
from client_holdings.ingest import load_holdings, load_nav, load_product
from client_holdings.net_flow import monthly_net_flow
from client_holdings.revenue import monthly_revenue
from client_holdings.save import save_figures
from client_holdings.transform import transform_holdings, transform_nav


def run(report_date: str) -> None:
    """Run ingest, clean, transform and metrics; save the figures; print totals."""
    df_nav = load_nav()
    df_holdings = load_holdings()
    df_product = load_product()

    df_nav_cleaned = clean_nav(df_nav)
    df_holdings_cleaned = clean_holdings(df_holdings)

    df_nav_transformed = transform_nav(df_nav_cleaned)
    df_holdings_transformed = transform_holdings(
        df_holdings_cleaned, as_of_date=report_date
    )

    df_aum = monthly_aum(df_holdings_transformed, df_product, df_nav_transformed)
    df_revenue = monthly_revenue(
        df_holdings_transformed, df_product, df_nav_transformed
    )
    df_net_flow = monthly_net_flow(
        df_holdings_transformed, df_product, df_nav_transformed
    )

    save_figures(df_aum, metric="aum")
    save_figures(df_revenue, metric="revenue")
    save_figures(df_net_flow, metric="netflow")

    print("aum:" + str(df_aum.aum_usd.sum()))
    print("rev:" + str(df_revenue.revenue_usd.sum()))
    print("net:" + str(df_net_flow.net_flow_usd.sum()))


QUARTER_ENDS = {(3, 31), (6, 30), (9, 30), (12, 31)}


def report_date_arg(value: str) -> str:
    """Accept only a quarter-end date written exactly as YYYY-MM-DD."""
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        raise argparse.ArgumentTypeError(
            f"'{value}' is not in YYYY-MM-DD format (e.g. 2024-12-31)"
        )
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"'{value}' is not a valid date") from None
    if (parsed.month, parsed.day) not in QUARTER_ENDS:
        raise argparse.ArgumentTypeError(
            f"'{value}' is not a quarter end "
            "(must be YYYY-03-31, YYYY-06-30, YYYY-09-30 or YYYY-12-31)"
        )
    return value


def main() -> None:
    """Parse the command line, set up logging and run the pipeline."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--report-date",
        default=REPORT_DATE,
        type=report_date_arg,
        metavar="YYYY-MM-DD",
        help=f"Report date as YYYY-MM-DD (default: {REPORT_DATE})",
    )
    parser.add_argument(
        "-v", "--verbose", action="store_true", help="Show debug-level logs"
    )
    args = parser.parse_args()
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )
    run(args.report_date)


if __name__ == "__main__":
    main()
