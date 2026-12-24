"""Tests for client_holdings.dashboard."""

import json
import math
import re
from pathlib import Path

import pandas as pd
import pytest

from client_holdings import dashboard as builder

ROOT = Path(__file__).resolve().parents[1]
FIGURES = ROOT / "figures"
SOURCES = {
    "aum": ("aum.csv", "aum_usd"),
    "revenue": ("revenue.csv", "revenue_usd"),
    "net_flow": ("net_flow.csv", "net_flow_usd"),
}


needs_figures = pytest.mark.skipif(
    not all((FIGURES / f).exists() for f, _ in SOURCES.values()),
    reason="figures CSVs not built; run the pipeline first",
)


def embedded(html: str) -> dict:
    """Parse the JSON payload out of the page's data script tag."""
    match = re.search(
        r'<script type="application/json" id="dashboard-data">(.*?)</script>',
        html,
        re.S,
    )
    assert match, "no embedded data script tag"
    return json.loads(match.group(1))


@pytest.fixture(scope="module")
def html(tmp_path_factory) -> str:
    """Build the dashboard from the real figures into a temporary file."""
    out = tmp_path_factory.mktemp("dash") / "dashboard.html"
    frames = builder.read_figures(FIGURES)
    return builder.write_dashboard(frames, out).read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def payload(html: str) -> dict:
    """The embedded payload."""
    return embedded(html)


@needs_figures
@pytest.mark.parametrize("metric", list(SOURCES))
def test_rows_round_trip_to_csv(payload: dict, metric: str) -> None:
    """Same row count, same total to the cent, and every value identical."""
    filename, column = SOURCES[metric]
    source = pd.read_csv(FIGURES / filename)
    rows = [r for r in payload["rows"] if r["metric"] == metric]

    assert len(rows) == len(source)
    total = math.fsum(r["value"] for r in rows if r["value"] is not None)
    assert round(total, 2) == round(math.fsum(source[column].dropna()), 2)

    expected = sorted(
        (c, p, str(m)[:7], None if pd.isna(v) else v, s)
        for c, p, m, v, s in source[
            ["client", "product_name", "month", column, "holdings_status"]
        ].itertuples(index=False)
    )
    actual = sorted(
        (r["client"], r["product"], r["month"], r["value"], r["status"]) for r in rows
    )
    assert actual == expected


@needs_figures
def test_every_status_maps_to_a_confidence_level(payload: dict) -> None:
    """Each CSV status is in the mapping and each row carries a known level."""
    for filename, _ in SOURCES.values():
        statuses = set(pd.read_csv(FIGURES / filename)["holdings_status"].dropna())
        assert statuses <= set(builder.CONFIDENCE)
    assert set(builder.CONFIDENCE.values()) <= set(builder.LEVELS)
    assert {r["confidence"] for r in payload["rows"]} <= set(builder.LEVELS)


@needs_figures
def test_missing_values_are_not_available(payload: dict) -> None:
    """A null value is always "Not available", never shown as a number."""
    for row in payload["rows"]:
        if row["value"] is None:
            assert row["confidence"] == "Not available"


@needs_figures
def test_html_makes_no_external_references(html: str) -> None:
    """No http(s) links, so the page works offline and by email."""
    assert not re.search(r"https?://", html, re.I)
    assert "<link" not in html
    assert not re.search(r"<script[^>]+src=", html)


@needs_figures
def test_tiles_match_csv_totals(payload: dict) -> None:
    """Headline tiles equal totals computed straight from the CSVs."""
    aum = pd.read_csv(FIGURES / "aum.csv")
    latest = aum["month"].astype(str).str[:7].max()
    year = latest[:4]
    expected = {
        "aum": aum.loc[aum["month"].astype(str).str[:7] == latest, "aum_usd"],
    }
    for metric in ("revenue", "net_flow"):
        filename, column = SOURCES[metric]
        df = pd.read_csv(FIGURES / filename)
        expected[metric] = df.loc[df["month"].astype(str).str[:4] == year, column]

    for tile in payload["tiles"]:
        want = math.fsum(expected[tile["metric"]].dropna())
        assert round(tile["total"], 2) == round(want, 2)


def write_figures(folder: Path, status: str = "reported") -> Path:
    """Write tiny figures CSVs (two months, one holding) for unit tests."""
    folder.mkdir(parents=True, exist_ok=True)
    for filename, column in SOURCES.values():
        pd.DataFrame(
            {
                "client": ["Client1", "Client1"],
                "product_name": ["P", "P"],
                "month": ["2024-11-30", "2024-12-31"],
                column: [1.5, None],
                "holdings_status": ["reported", status],
            }
        ).to_csv(folder / filename, index=False)
    return folder


def test_unknown_status_fails_the_build(tmp_path: Path) -> None:
    """A status with no confidence level stops the build rather than guessing."""
    figures = write_figures(tmp_path / "figures", status="mystery")

    with pytest.raises(ValueError, match="mystery"):
        builder.write_dashboard(builder.read_figures(figures), tmp_path / "out.html")


def test_columns_are_detected_not_assumed(tmp_path: Path) -> None:
    """Renamed columns still load, as long as each role can be found."""
    figures = write_figures(tmp_path / "figures")
    df = pd.read_csv(figures / "aum.csv").rename(
        columns={"aum_usd": "total_assets", "holdings_status": "row_status"}
    )
    df.to_csv(figures / "aum.csv", index=False)

    rows = builder.rows_from_frames(builder.read_figures(figures))

    aum = [r for r in rows if r["metric"] == "aum"]
    assert [r["value"] for r in aum] == [1.5, None]
    assert [r["confidence"] for r in aum] == ["Solid", "Not available"]


def test_embedded_json_cannot_close_the_script_tag(tmp_path: Path) -> None:
    """A '</script>' inside the data is escaped so the page stays intact."""
    figures = write_figures(tmp_path / "figures")
    df = pd.read_csv(figures / "aum.csv")
    df["product_name"] = "</script><b>x"
    df.to_csv(figures / "aum.csv", index=False)

    frames = builder.read_figures(figures)
    html = builder.write_dashboard(frames, tmp_path / "out.html").read_text()

    assert html.count("</script>") == 2
    names = {r["product"] for r in embedded(html)["rows"] if r["metric"] == "aum"}
    assert names == {"</script><b>x"}


@pytest.mark.parametrize(
    ("months", "expected"),
    [
        (["2024-12"], "Dec 2024"),
        (["2024-11", "2024-12"], "Nov–Dec 2024"),
        (["2023-12", "2024-01"], "Dec 2023 – Jan 2024"),
        (["2024-01", "2024-03"], "2 months, Jan 2024 – Mar 2024"),
    ],
)
def test_month_range(months: list[str], expected: str) -> None:
    """Month lists read as plain words."""
    assert builder.month_range(months) == expected


def test_run_takes_pipeline_frames(tmp_path: Path, monkeypatch) -> None:
    """run() accepts the in-memory metric tables, with datetime and period months."""
    monkeypatch.setattr(builder, "OUTPUT_PATH", tmp_path / "dash" / "dashboard.html")

    def frame(column: str, months: pd.Series) -> pd.DataFrame:
        return pd.DataFrame(
            {
                "client": ["Client1", "Client1"],
                "product_name": ["P", "P"],
                "month": months,
                column: [2.5, None],
                "holdings_status": ["reported", "zero_review"],
            }
        )

    month_ends = pd.Series(pd.to_datetime(["2024-11-30", "2024-12-31"]))
    periods = pd.Series(pd.period_range("2024-11", periods=2, freq="M"))
    path = builder.run(
        frame("aum_usd", month_ends),
        frame("revenue_usd", periods),
        frame("net_flow_usd", month_ends),
        report_date="2024-12-31",
    )

    out = tmp_path / "dash" / "dashboard_2024-12-31.html"
    assert path == out
    rows = embedded(out.read_text())["rows"]
    assert {r["month"] for r in rows} == {"2024-11", "2024-12"}
    assert [r["value"] for r in rows if r["metric"] == "revenue"] == [2.5, None]


def test_pipeline_calls_dashboard_run() -> None:
    """The pipeline imports run() from the dashboard module."""
    from client_holdings import pipeline

    assert pipeline.build_dashboard is builder.run
