"""Build a single self-contained HTML dashboard from the metric tables.

``run(df_aum, df_rev, df_net, report_date)`` embeds every row at full precision
(with its status and confidence level) as JSON in the page and writes one HTML
file with inline CSS, inline JavaScript and inline SVG charts to the
``OUTPUT_PATH`` folder as ``dashboard_<report_date>.html``. The page makes no
external requests, so it opens offline and can be sent by email.
"""

import json
import logging
import math
from datetime import datetime
from pathlib import Path

import pandas as pd

from client_holdings.config import PROJECT_ROOT

logger = logging.getLogger(__name__)

# Status -> confidence level. The one place the mapping lives; the page and the
# "what to treat with care" box both read it. A row with no value is always
# "Not available", whatever its status.
CONFIDENCE = {
    "reported": "Solid",
    "revised": "Revised/filled",
    "zero_revised": "Revised/filled",
    "brought forward": "Revised/filled",
    "rolled_forward": "Estimated",
    "zero_review": "Not available",
}
LEVELS = ["Solid", "Revised/filled", "Estimated", "Not available"]

# Plain-words reason for each status, used in the "what to treat with care" box.
REASONS = {
    "revised": "restated by the partner in a later report",
    "zero_revised": "partner sent a zero we treated as a gap; previous holding used",
    "brought forward": "latest report blank; an earlier report's value used",
    "rolled_forward": "no partner report covers the month; holdings carried forward",
    "zero_review": "partner sent an unexplained zero; left blank",
}

# Metric key -> (figures file name, label). Column names are detected, not assumed.
METRICS = {
    "aum": ("aum.csv", "AUM"),
    "revenue": ("revenue.csv", "Revenue"),
    "net_flow": ("net_flow.csv", "Net flows"),
}

OUTPUT_PATH = PROJECT_ROOT / "dashboard" / "dashboard.html"


def detect_columns(df: pd.DataFrame, source: str) -> dict[str, str]:
    """Find the client, product, month, status and value columns by name and type."""

    def one(match: list[str], role: str) -> str:
        """Return the single column whose name contains one of ``match``."""
        found = [c for c in df.columns if any(m in c.lower() for m in match)]
        if len(found) != 1:
            raise ValueError(f"{source}: expected one {role} column, found {found}")
        return found[0]

    columns = {
        "client": one(["client"], "client"),
        "product": one(["product"], "product"),
        "month": one(["month", "date"], "month"),
        "status": one(["status"], "status"),
    }
    rest = [c for c in df.columns if c not in columns.values()]
    numeric = [c for c in rest if pd.api.types.is_numeric_dtype(df[c])]
    if len(numeric) != 1:
        raise ValueError(f"{source}: expected one value column, found {numeric}")
    columns["value"] = numeric[0]
    return columns


def rows_from_frames(frames: dict[str, pd.DataFrame]) -> list[dict]:
    """Turn the metric tables into one list of rows at full precision.

    Args:
        frames: Metric key (``aum``, ``revenue``, ``net_flow``) -> its table.
    """
    rows = []
    for metric in METRICS:
        df = frames[metric]
        cols = detect_columns(df, metric)
        unknown = set(df[cols["status"]].dropna()) - set(CONFIDENCE)
        if unknown:
            raise ValueError(f"{metric}: statuses with no confidence level: {unknown}")
        for record in df.to_dict("records"):
            raw = record[cols["value"]]
            value = None if pd.isna(raw) else float(raw)
            status = str(record[cols["status"]])
            rows.append(
                {
                    "metric": metric,
                    "client": str(record[cols["client"]]),
                    "product": str(record[cols["product"]]),
                    "month": str(record[cols["month"]])[:7],
                    "value": value,
                    "status": status,
                    "confidence": (
                        "Not available" if value is None else CONFIDENCE[status]
                    ),
                }
            )
    return rows


def month_words(month: str) -> str:
    """'2024-12' -> 'Dec 2024'."""
    return pd.Period(month, freq="M").strftime("%b %Y")


def month_range(months: list[str]) -> str:
    """Compact month text: 'Dec 2024', 'Nov–Dec 2024' or 'Apr 2023 – Sep 2024'."""
    months = sorted(set(months))
    if len(months) == 1:
        return month_words(months[0])
    periods = [pd.Period(m, freq="M") for m in months]
    ordinals = [p.ordinal for p in periods]
    contiguous = ordinals == list(range(ordinals[0], ordinals[0] + len(ordinals)))
    first, last = periods[0], periods[-1]
    if contiguous and first.year == last.year:
        return f"{first.strftime('%b')}–{last.strftime('%b %Y')}"
    span = f"{first.strftime('%b %Y')} – {last.strftime('%b %Y')}"
    return span if contiguous else f"{len(months)} months, {span}"


def headline_tiles(rows: list[dict]) -> list[dict]:
    """Latest-month AUM and latest-year revenue and net flows, with confidence."""
    latest = max(r["month"] for r in rows)
    year = latest[:4]
    picks = [
        ("aum", f"Total AUM, {month_words(latest)}", lambda r: r["month"] == latest),
        ("revenue", f"Revenue, {year}", lambda r: r["month"].startswith(year)),
        ("net_flow", f"Net flows, {year}", lambda r: r["month"].startswith(year)),
    ]
    tiles = []
    for metric, label, keep in picks:
        part = [r for r in rows if r["metric"] == metric and keep(r)]
        valued = [r for r in part if r["value"] is not None]
        total = math.fsum(r["value"] for r in valued)
        abs_total = math.fsum(abs(r["value"]) for r in valued)
        share = {
            level: (
                math.fsum(abs(r["value"]) for r in valued if r["confidence"] == level)
                / abs_total
                if abs_total
                else 0.0
            )
            for level in LEVELS[:3]
        }
        counts = {lvl: sum(r["confidence"] == lvl for r in valued) for lvl in LEVELS}
        present = [lvl for lvl in LEVELS[:3] if counts[lvl]]
        tiles.append(
            {
                "metric": metric,
                "label": label,
                "total": total,
                "confidence": present[-1] if present else "Not available",
                "share": share,
                "not_available": len(part) - len(valued),
                "rows": len(part),
                "counts": counts,
            }
        )
    return tiles


def care_items(rows: list[dict]) -> list[dict]:
    """Plain-words list of every figure that is not Solid, grouped by cause."""
    first_month = {
        m: min(r["month"] for r in rows if r["metric"] == m) for m in METRICS
    }
    groups: dict[tuple[str, str], list[dict]] = {}
    for r in rows:
        if r["confidence"] == "Solid":
            continue
        if r["value"] is None and r["status"] not in REASONS:
            reason = (
                "first month in the data; no earlier month to compare"
                if r["month"] == first_month[r["metric"]]
                else "earlier month not available, so no change can be measured"
            )
        else:
            reason = REASONS[r["status"]]
        groups.setdefault((r["confidence"], reason), []).append(r)

    items = []
    for (level, reason), part in sorted(
        groups.items(), key=lambda kv: (-LEVELS.index(kv[0][0]), kv[0][1])
    ):
        metrics = [
            METRICS[m][1] for m in METRICS if any(r["metric"] == m for r in part)
        ]
        series = sorted({(r["client"], r["product"]) for r in part})
        clients = sorted({c for c, _ in series})
        if len(series) <= 3:
            who = "; ".join(f"{c} {p}" for c, p in series)
        else:
            who = f"{len(series)} holdings across {len(clients)} clients"
        text = f"{', '.join(metrics)}, {month_range([r['month'] for r in part])}: "
        text += f"{reason} ({who})."
        flows = [
            r for r in part if r["metric"] == "net_flow" and r["value"] is not None
        ]
        if level == "Estimated" and flows and all(r["value"] == 0 for r in flows):
            text += " Net flows show $0 only because holdings were copied."
        items.append({"level": level, "text": text, "count": len(part)})
    return items


def build_payload(rows: list[dict], built_at: datetime) -> dict:
    """Everything the page needs, as one JSON-ready dict."""
    latest = max(r["month"] for r in rows)
    as_of = pd.Period(latest, freq="M").to_timestamp(how="end").strftime("%-d %B %Y")
    return {
        "meta": {
            "as_of": as_of,
            "built": built_at.strftime("%-d %B %Y %H:%M"),
            "months": sorted({r["month"] for r in rows}),
            "clients": sorted({r["client"] for r in rows}),
            "metrics": {k: label for k, (_, label) in METRICS.items()},
            "levels": LEVELS,
        },
        "tiles": headline_tiles(rows),
        "care": care_items(rows),
        "rows": rows,
    }


def render(payload: dict) -> str:
    """Fill the HTML template with the payload, safely embedded in a script tag."""
    data = json.dumps(payload, ensure_ascii=False, allow_nan=False)
    data = data.replace("</", "<\\/")
    return TEMPLATE.replace("__DATA__", data)


def read_figures(figures: Path) -> dict[str, pd.DataFrame]:
    """Read the saved metric CSVs (``aum.csv``, ``revenue.csv``, ``net_flow.csv``)."""
    return {m: pd.read_csv(figures / name) for m, (name, _) in METRICS.items()}


def write_dashboard(frames: dict[str, pd.DataFrame], out: Path | None = None) -> Path:
    """Write the dashboard for the given metric tables; return the output path.

    ``out`` defaults to ``OUTPUT_PATH``.
    """
    out = out or OUTPUT_PATH
    payload = build_payload(rows_from_frames(frames), datetime.now())
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render(payload), encoding="utf-8")
    logger.info("Wrote dashboard to %s (%.0f KB)", out, out.stat().st_size / 1024)
    return out


def run(
    df_aum: pd.DataFrame, df_rev: pd.DataFrame, df_net: pd.DataFrame, report_date: str
) -> Path:
    """Build the dashboard from the pipeline's metric tables.

    Args:
        df_aum: ``monthly_aum`` output.
        df_rev: ``monthly_revenue`` output.
        df_net: ``monthly_net_flow`` output.
        report_date: Quarterly report date (YYYY-MM-DD), added to the file name.

    Returns:
        Path of the written HTML file, e.g. ``dashboard_2024-12-31.html`` in the
        ``OUTPUT_PATH`` folder.
    """
    out = OUTPUT_PATH.with_name(f"{OUTPUT_PATH.stem}_{report_date}{OUTPUT_PATH.suffix}")
    frames = {"aum": df_aum, "revenue": df_rev, "net_flow": df_net}
    return write_dashboard(frames, out)


TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Client figures dashboard</title>
<style>
:root {
  --surface: #ffffff; --page: #f9f9f9; --ink: #191919; --ink-2: #666666;
  --grid: #e7e7e7; --axis: #c2c2c2; --ring: rgba(11,11,11,0.10);
  --s1: #257de0; --s2: #f47230; --s3: #00b894; --s4: #f2a600; --s5: #ee7fac;
  --revised-bg: #ececec; --hatch: #9a9a9a;
}
* { box-sizing: border-box; }
body {
  margin: 0; background: var(--page); color: var(--ink);
  font: 14px/1.4 system-ui, -apple-system, "Segoe UI", sans-serif;
  -webkit-print-color-adjust: exact; print-color-adjust: exact;
}
main { max-width: 1200px; margin: 0 auto; padding: 16px 20px 24px; }
header { display: flex; justify-content: space-between; align-items: baseline;
  flex-wrap: wrap; gap: 4px 16px; }
h1 { font-size: 22px; margin: 0; }
.meta { color: var(--ink-2); font-size: 12px; }
.meta b { color: var(--ink); font-weight: 600; }
.tiles { display: grid; grid-template-columns: repeat(3, 1fr); gap: 12px;
  margin: 12px 0; }
.tile, .panel { background: var(--surface); border: 1px solid var(--ring);
  border-radius: 8px; padding: 12px 14px; }
.tile .label { color: var(--ink-2); font-size: 13px; }
.tile .value { font-size: 28px; font-weight: 600; margin: 2px 0; }
.tile .conf { font-size: 12px; color: var(--ink-2); }
.badge { display: inline-block; font-size: 11px; font-weight: 600;
  padding: 1px 6px; border-radius: 4px; border: 1px solid var(--ink-2);
  color: var(--ink); margin-right: 6px; }
.badge.Revised\/filled { background: var(--revised-bg); }
.badge.Estimated, .cell-Estimated { background: repeating-linear-gradient(
  135deg, var(--surface) 0 3px, #dcdcdc 3px 5px); }
.badge.Not { border-style: dashed; }
.controls { display: flex; gap: 16px; align-items: center; flex-wrap: wrap;
  margin: 0 0 8px; font-size: 13px; }
.seg { display: inline-flex; border: 1px solid var(--axis); border-radius: 6px;
  overflow: hidden; }
.seg button { font: inherit; border: 0; background: var(--surface);
  padding: 4px 12px; cursor: pointer; color: var(--ink); }
.seg button + button { border-left: 1px solid var(--axis); }
.seg button[aria-pressed="true"] { background: var(--ink); color: #fff; }
select { font: inherit; padding: 3px 6px; }
.grid { display: grid; grid-template-columns: 7fr 3fr; gap: 12px; }
.panel h2 { font-size: 14px; margin: 0 0 6px; }
.legend { display: flex; flex-wrap: wrap; gap: 4px 14px; font-size: 12px;
  color: var(--ink-2); margin: 2px 0 4px; }
.legend span { display: inline-flex; align-items: center; gap: 4px; }
#chart svg { width: 100%; height: auto; display: block; }
#chart text { font: 11px system-ui, -apple-system, "Segoe UI", sans-serif;
  fill: var(--ink-2); }
.care ul { margin: 0; padding-left: 0; list-style: none; font-size: 12.5px; }
.care li { margin: 0 0 8px; }
table { border-collapse: collapse; width: 100%; font-size: 11px;
  font-variant-numeric: tabular-nums; table-layout: fixed; }
th, td { padding: 3px 2px; text-align: right; border-bottom: 1px solid var(--grid);
  white-space: nowrap; overflow: hidden; }
th:first-child, td:first-child { text-align: left; width: 190px;
  white-space: normal; }
thead th { color: var(--ink-2); font-weight: 500; }
td.cell-Revised\/filled { background: var(--revised-bg); }
td.cell-Not { color: var(--ink-2); font-style: italic; }
td sup { font-size: 8px; color: var(--ink-2); margin-left: 1px; }
.table-wrap { margin-top: 12px; overflow-x: auto; }
.table-wrap table + table { margin-top: 6px; }
#tip { position: fixed; pointer-events: none; background: var(--ink); color: #fff;
  font-size: 12px; padding: 6px 8px; border-radius: 6px; display: none;
  max-width: 320px; z-index: 10; }
.note { font-size: 11px; color: var(--ink-2); margin-top: 6px; }
@page { size: A4 landscape; margin: 8mm; }
@media print {
  body { background: #fff; font-size: 10px; }
  main { max-width: none; padding: 0; }
  h1 { font-size: 16px; }
  .meta { font-size: 9px; }
  .tiles { margin: 4px 0; gap: 6px; }
  .tile, .panel { padding: 4px 8px; break-inside: avoid; }
  .tile .label, .tile .conf { font-size: 9px; }
  .tile .value { font-size: 17px; margin: 0; }
  .badge { font-size: 8px; padding: 0 4px; }
  .controls { margin-bottom: 3px; font-size: 10px; }
  .seg button { padding: 1px 8px; }
  .seg button:not([aria-pressed="true"]) { display: none; }
  .grid { grid-template-columns: 62fr 38fr; gap: 6px; }
  .panel h2 { font-size: 11px; margin-bottom: 1px; }
  .legend { margin: 0; font-size: 8.5px; gap: 1px 10px; }
  .care ul { font-size: 8.5px; line-height: 1.3; }
  .care li { margin-bottom: 3px; }
  table { font-size: 7.5px; }
  th:first-child, td:first-child { width: 140px; }
  th, td { padding: 0 1px; }
  td sup { font-size: 6px; }
  .table-wrap { margin-top: 4px; overflow: visible; }
  .table-wrap table + table { margin-top: 2px; }
  #tip { display: none !important; }
}
</style>
</head>
<body>
<main>
<header>
  <h1>Client figures: AUM, revenue and net flows</h1>
  <div class="meta" id="meta"></div>
</header>
<section class="tiles" id="tiles"></section>
<div class="controls">
  <div class="seg" id="metric-switch" role="group" aria-label="Metric"></div>
  <label>Client <select id="client-filter"></select></label>
</div>
<div class="grid">
  <section class="panel">
    <h2 id="chart-title"></h2>
    <div class="legend" id="series-legend"></div>
    <div class="legend" id="conf-legend"></div>
    <div id="chart"></div>
  </section>
  <section class="panel care">
    <h2>What to treat with care</h2>
    <ul id="care"></ul>
  </section>
</div>
<section class="panel table-wrap">
  <h2 id="table-title"></h2>
  <div class="legend" id="table-legend"></div>
  <div id="table"></div>
</section>
</main>
<div id="tip" role="tooltip"></div>
<script type="application/json" id="dashboard-data">__DATA__</script>
<script>
"use strict";
var DATA = JSON.parse(document.getElementById("dashboard-data").textContent);
var LEVELS = DATA.meta.levels;
var MONTHS = DATA.meta.months;
var COLORS = ["var(--s1)", "var(--s2)", "var(--s3)", "var(--s4)", "var(--s5)"];
var state = { metric: "aum", client: "all" };

function esc(s) {
  return String(s).replace(/[&<>"]/g, function (c) {
    return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c];
  });
}
function levelClass(level) { return level.split(" ")[0]; }
function monthLabel(m) {
  var names = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep",
    "Oct", "Nov", "Dec"];
  return names[Number(m.slice(5, 7)) - 1] + " " + m.slice(0, 4);
}
function money(v) {
  if (v === null) return "n/a";
  var a = Math.abs(v), sign = v < 0 ? "-" : "";
  var units = [[1e12, "tn"], [1e9, "bn"], [1e6, "m"], [1e3, "k"]];
  for (var i = 0; i < units.length; i++) {
    if (a >= units[i][0]) {
      return sign + "$" + (a / units[i][0]).toFixed(a / units[i][0] >= 100 ? 0 : 1)
        + units[i][1];
    }
  }
  return sign + "$" + a.toFixed(0);
}
function millions(v) {
  if (v === null) return "n/a";
  return (v / 1e6).toLocaleString("en-US",
    { minimumFractionDigits: 1, maximumFractionDigits: 1 });
}
function fullPrecision(v) {
  if (v === null) return "not available";
  var s = String(v), sign = s[0] === "-" ? "-" : "";
  s = s.replace("-", "");
  var parts = s.split(".");
  parts[0] = parts[0].replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  return sign + "$" + parts.join(".");
}

// Group rows into series for the current view: by client, or by product for one
// client. Each point keeps its parts so a total never hides a missing piece.
function seriesFor(metric, client) {
  var byClient = client === "all";
  var rows = DATA.rows.filter(function (r) {
    return r.metric === metric && (byClient || r.client === client);
  });
  var names = [];
  rows.forEach(function (r) {
    var n = byClient ? r.client : r.product;
    if (names.indexOf(n) < 0) names.push(n);
  });
  names.sort();
  return names.map(function (name, i) {
    var points = MONTHS.map(function (m) {
      var parts = rows.filter(function (r) {
        return r.month === m && (byClient ? r.client : r.product) === name;
      });
      var valued = parts.filter(function (r) { return r.value !== null; });
      var worst = 0;
      valued.forEach(function (r) {
        worst = Math.max(worst, LEVELS.indexOf(r.confidence));
      });
      return {
        month: m,
        value: valued.length ? valued.reduce(function (s, r) {
          return s + r.value; }, 0) : null,
        level: valued.length ? LEVELS[worst] : "Not available",
        missing: parts.length - valued.length,
        parts: parts
      };
    });
    return { name: name, color: COLORS[i % COLORS.length], points: points };
  });
}

function niceTicks(lo, hi, count) {
  if (lo === hi) { hi = lo + 1; }
  var step = Math.pow(10, Math.floor(Math.log10((hi - lo) / count)));
  var err = (hi - lo) / count / step;
  step *= err >= 7.5 ? 10 : err >= 3.5 ? 5 : err >= 1.5 ? 2 : 1;
  var ticks = [];
  for (var t = Math.floor(lo / step) * step; t <= hi + step / 2; t += step) {
    ticks.push(Math.abs(t) < step / 1e6 ? 0 : t);
  }
  return ticks;
}

function marker(p, x, y, color) {
  if (p.level === "Solid") {
    return '<circle cx="' + x + '" cy="' + y + '" r="4" fill="' + color +
      '" stroke="var(--surface)" stroke-width="1.5"/>';
  }
  if (p.level === "Revised/filled") {
    return '<circle cx="' + x + '" cy="' + y + '" r="4" fill="var(--surface)" ' +
      'stroke="' + color + '" stroke-width="2"/>';
  }
  return '<path d="M' + x + " " + (y - 5) + "l5 5-5 5-5-5z" + '" ' +
    'fill="var(--surface)" stroke="' + color + '" stroke-width="1.5" ' +
    'stroke-dasharray="2 1.5"/>';
}

function renderChart() {
  var metric = state.metric, series = seriesFor(metric, state.client);
  var W = 820, H = 330, L = 64, R = 12, T = 22, B = 34;
  var pw = W - L - R, ph = H - T - B, n = MONTHS.length, band = pw / n;
  var values = [];
  series.forEach(function (s) {
    s.points.forEach(function (p) { if (p.value !== null) values.push(p.value); });
  });
  var lo = Math.min(0, Math.min.apply(null, values));
  var hi = Math.max(0, Math.max.apply(null, values));
  var ticks = niceTicks(lo, hi, 5);
  lo = ticks[0]; hi = ticks[ticks.length - 1];
  function y(v) { return T + ph - (v - lo) / (hi - lo) * ph; }
  function xc(i) { return L + band * i + band / 2; }
  var svg = ['<svg viewBox="0 0 ' + W + " " + H + '" role="img" aria-label="' +
    esc(DATA.meta.metrics[metric]) + ' by month">'];
  svg.push('<defs><pattern id="hatch" width="6" height="6" ' +
    'patternUnits="userSpaceOnUse" patternTransform="rotate(45)">' +
    '<line x1="0" y1="0" x2="0" y2="6" stroke="var(--hatch)" ' +
    'stroke-width="1.5"/></pattern>');
  series.forEach(function (s, i) {
    svg.push('<pattern id="hatch' + i + '" width="5" height="5" ' +
      'patternUnits="userSpaceOnUse" patternTransform="rotate(45)">' +
      '<rect width="5" height="5" fill="var(--surface)"/>' +
      '<line x1="0" y1="0" x2="0" y2="5" stroke="' + s.color +
      '" stroke-width="2"/></pattern>');
  });
  svg.push("</defs>");

  // Month bands: hatched where anything is estimated, labelled where n/a.
  MONTHS.forEach(function (m, i) {
    var lv = series.map(function (s) { return s.points[i].level; });
    if (lv.indexOf("Estimated") >= 0) {
      svg.push('<rect x="' + (L + band * i) + '" y="' + T + '" width="' + band +
        '" height="' + ph + '" fill="url(#hatch)" opacity="0.35"/>');
      svg.push('<text x="' + xc(i) + '" y="' + (T - 6) +
        '" text-anchor="middle">est.</text>');
    }
    var na = lv.filter(function (l) { return l === "Not available"; }).length;
    if (na) {
      svg.push('<text x="' + xc(i) + '" y="' + (T + 12) +
        '" text-anchor="middle" font-weight="600">n/a</text>');
    }
  });

  ticks.forEach(function (t) {
    svg.push('<line x1="' + L + '" x2="' + (W - R) + '" y1="' + y(t) + '" y2="' +
      y(t) + '" stroke="' + (t === 0 ? "var(--axis)" : "var(--grid)") + '"/>');
    svg.push('<text x="' + (L - 6) + '" y="' + (y(t) + 4) +
      '" text-anchor="end">' + money(t).replace(".0", "") + "</text>");
  });
  MONTHS.forEach(function (m, i) {
    if (i % 3 === 0 || i === n - 1) {
      svg.push('<text x="' + xc(i) + '" y="' + (H - B + 16) +
        '" text-anchor="middle">' + monthLabel(m).replace(" 20", " \u2019") +
        "</text>");
    }
  });

  var hits = [];
  if (metric === "net_flow") {
    var bw = Math.max(2, (band - 4) / series.length - 1);
    series.forEach(function (s, si) {
      s.points.forEach(function (p, i) {
        if (p.value === null) return;
        var x = L + band * i + 2 + si * (bw + 1);
        var y0 = y(0), y1 = y(p.value), top = Math.min(y0, y1);
        var h = Math.max(Math.abs(y1 - y0), 1.5);
        var fill = p.level === "Solid" ? s.color : p.level === "Estimated" ?
          "url(#hatch" + si + ")" : "var(--surface)";
        svg.push('<rect x="' + x + '" y="' + top + '" width="' + bw +
          '" height="' + h + '" fill="' + fill + '" stroke="' + s.color +
          '" stroke-width="' + (p.level === "Solid" ? 0 : 1.2) + '"' +
          (p.level === "Estimated" ? ' stroke-dasharray="2 1.5"' : "") + "/>");
        hits.push({ x: x - 1, y: Math.min(top, y0 - 6), w: bw + 2,
          h: Math.max(h, 12), s: s, p: p });
      });
    });
  } else {
    series.forEach(function (s) {
      var pts = s.points;
      for (var i = 1; i < pts.length; i++) {
        var a = pts[i - 1], b = pts[i];
        if (a.value === null || b.value === null) continue;
        var dashed = a.level === "Estimated" || b.level === "Estimated";
        svg.push('<line x1="' + xc(i - 1) + '" y1="' + y(a.value) + '" x2="' +
          xc(i) + '" y2="' + y(b.value) + '" stroke="' + s.color +
          '" stroke-width="2"' + (dashed ? ' stroke-dasharray="5 4"' : "") +
          "/>");
      }
    });
    series.forEach(function (s) {
      s.points.forEach(function (p, i) {
        if (p.value === null) return;
        svg.push(marker(p, xc(i), y(p.value), s.color));
        if (p.missing) {
          svg.push('<text x="' + (xc(i) + 6) + '" y="' + (y(p.value) - 6) +
            '" font-weight="700">*</text>');
        }
        hits.push({ x: xc(i) - band / 2, y: y(p.value) - 9, w: band, h: 18,
          s: s, p: p });
      });
    });
  }
  hits.forEach(function (h, k) {
    svg.push('<rect class="hit" data-k="' + k + '" x="' + h.x + '" y="' + h.y +
      '" width="' + h.w + '" height="' + h.h + '" fill="transparent"/>');
  });
  svg.push("</svg>");
  var chart = document.getElementById("chart");
  chart.innerHTML = svg.join("");
  chart.hits = hits;
}

function tipHtml(s, p) {
  var lines = ["<b>" + esc(s.name) + ", " + monthLabel(p.month) + "</b>",
    fullPrecision(p.value), "Confidence: " + esc(p.level)];
  p.parts.forEach(function (r) {
    if (p.parts.length > 1 || r.product !== s.name) {
      lines.push(esc(r.product) + ": " + fullPrecision(r.value) + " (" +
        esc(r.status) + ")");
    } else {
      lines.push("Status: " + esc(r.status));
    }
  });
  if (p.missing) lines.push("* total excludes " + p.missing + " missing value(s)");
  return lines.join("<br>");
}

function renderTable() {
  // One table per year (12 columns each) so values stay readable and print.
  var series = seriesFor(state.metric, state.client);
  var marks = { "Solid": "", "Revised/filled": "r", "Estimated": "e",
    "Not available": "" };
  var years = [];
  MONTHS.forEach(function (m) {
    if (years.indexOf(m.slice(0, 4)) < 0) years.push(m.slice(0, 4));
  });
  var label = state.client === "all" ? "Client" : "Product";
  document.getElementById("table").innerHTML = years.map(function (year) {
    var idx = [];
    MONTHS.forEach(function (m, i) { if (m.slice(0, 4) === year) idx.push(i); });
    var head = "<thead><tr><th>" + label + ", " + year + "</th>" +
      idx.map(function (i) {
        return "<th>" + monthLabel(MONTHS[i]).slice(0, 3) + "</th>";
      }).join("") + "</tr></thead>";
    var body = series.map(function (s) {
      return '<tr><th scope="row">' + esc(s.name) + "</th>" +
        idx.map(function (i) {
          var p = s.points[i];
          var title = s.name + ", " + monthLabel(p.month) + ": " +
            fullPrecision(p.value) + " | " + p.level + " | " +
            p.parts.map(function (r) { return r.status; }).join(", ");
          return '<td class="cell-' + levelClass(p.level) + '" title="' +
            esc(title) + '">' + millions(p.value) +
            (marks[p.level] ? "<sup>" + marks[p.level] + "</sup>" : "") +
            (p.missing && p.value !== null ? "<sup>*</sup>" : "") + "</td>";
        }).join("") + "</tr>";
    }).join("");
    return "<table>" + head + "<tbody>" + body + "</tbody></table>";
  }).join("");
}

function renderLegends() {
  var series = seriesFor(state.metric, state.client);
  document.getElementById("series-legend").innerHTML = series.map(function (s) {
    return '<span><svg width="14" height="10"><rect width="14" height="10" ' +
      'rx="2" fill="' + s.color + '"/></svg>' + esc(s.name) + "</span>";
  }).join("");
  var flows = state.metric === "net_flow";
  var c = "var(--ink-2)";
  function sw(inner) {
    return '<svg width="22" height="12" viewBox="0 0 22 12">' + inner + "</svg>";
  }
  var items = flows ? [
    [sw('<rect x="6" y="1" width="10" height="10" fill="' + c + '"/>'), "Solid"],
    [sw('<rect x="6" y="1" width="10" height="10" fill="none" stroke="' + c +
      '" stroke-width="1.5"/>'), "Revised/filled (outline)"],
    [sw('<rect x="6" y="1" width="10" height="10" fill="none" stroke="' + c +
      '" stroke-dasharray="2 1.5"/>'), "Estimated (hatched, est.)"],
    ["", "n/a = not available, shown as a gap"]
  ] : [
    [sw('<circle cx="11" cy="6" r="4" fill="' + c + '"/>'), "Solid"],
    [sw('<circle cx="11" cy="6" r="4" fill="none" stroke="' + c +
      '" stroke-width="2"/>'), "Revised/filled"],
    [sw('<line x1="0" y1="6" x2="22" y2="6" stroke="' + c +
      '" stroke-width="2" stroke-dasharray="4 3"/><path d="M11 1l5 5-5 5-5-5z" ' +
      'fill="#fff" stroke="' + c + '" stroke-dasharray="2 1.5"/>'),
      "Estimated (dashed, est.)"],
    ["", "n/a = not available, shown as a gap; * = total excludes a missing value"]
  ];
  document.getElementById("conf-legend").innerHTML = items.map(function (it) {
    return "<span>" + it[0] + esc(it[1]) + "</span>";
  }).join("");
  document.getElementById("table-legend").innerHTML =
    '<span><span class="badge">1.0</span>Solid</span>' +
    '<span><span class="badge Revised/filled">1.0<sup>r</sup></span>' +
    "Revised/filled</span>" +
    '<span><span class="badge Estimated">1.0<sup>e</sup></span>Estimated</span>' +
    '<span><span class="badge Not">n/a</span>Not available</span>' +
    "<span>* total excludes a missing value. Hover a cell for the exact value." +
    "</span>";
}

function renderAll() {
  var label = DATA.meta.metrics[state.metric];
  var who = state.client === "all" ? "by client" : state.client + " by product";
  document.getElementById("chart-title").textContent =
    label + ", monthly, " + who;
  document.getElementById("table-title").textContent =
    label + " " + who + " ($m, 1 decimal place)";
  var buttons = document.querySelectorAll("#metric-switch button");
  for (var i = 0; i < buttons.length; i++) {
    buttons[i].setAttribute("aria-pressed",
      String(buttons[i].getAttribute("data-metric") === state.metric));
  }
  renderLegends();
  renderChart();
  renderTable();
}

function renderStatic() {
  document.getElementById("meta").innerHTML = "Data as of <b>" +
    esc(DATA.meta.as_of) + "</b> &middot; Built " + esc(DATA.meta.built) +
    " &middot; All amounts USD (currency to be confirmed)";
  document.getElementById("tiles").innerHTML = DATA.tiles.map(function (t) {
    var est = Math.round(t.share.Estimated * 100);
    var rev = Math.round(t.share["Revised/filled"] * 100);
    return '<div class="tile"><div class="label">' + esc(t.label) + "</div>" +
      '<div class="value" title="' + esc(fullPrecision(t.total)) + '">' +
      money(t.total) + "</div>" + '<div class="conf"><span class="badge ' +
      levelClass(t.confidence) + '">' + esc(t.confidence) + "</span>" +
      est + "% of value estimated" +
      (!est && t.counts.Estimated ? " (" + t.counts.Estimated +
        " estimated values, all $0)" : "") +
      (rev ? ", " + rev + "% revised/filled" : "") +
      (t.not_available ? "; " + t.not_available + " value(s) not available" : "") +
      "</div></div>";
  }).join("");
  document.getElementById("care").innerHTML = DATA.care.map(function (c) {
    return '<li><span class="badge ' + levelClass(c.level) + '">' + esc(c.level) +
      "</span>" + esc(c.text) + "</li>";
  }).join("") || "<li>Every figure is Solid.</li>";
  document.getElementById("metric-switch").innerHTML =
    Object.keys(DATA.meta.metrics).map(function (k) {
      return '<button type="button" data-metric="' + k + '">' +
        esc(DATA.meta.metrics[k]) + "</button>";
    }).join("");
  document.getElementById("client-filter").innerHTML =
    '<option value="all">All clients</option>' +
    DATA.meta.clients.map(function (c) {
      return '<option value="' + esc(c) + '">' + esc(c) + "</option>";
    }).join("");
}

function wire() {
  document.getElementById("metric-switch").addEventListener("click", function (e) {
    var m = e.target.getAttribute && e.target.getAttribute("data-metric");
    if (m) { state.metric = m; renderAll(); }
  });
  document.getElementById("client-filter").addEventListener("change", function (e) {
    state.client = e.target.value; renderAll();
  });
  var tip = document.getElementById("tip");
  var chart = document.getElementById("chart");
  chart.addEventListener("mousemove", function (e) {
    var k = e.target.getAttribute && e.target.getAttribute("data-k");
    if (k === null || k === undefined) { tip.style.display = "none"; return; }
    var h = chart.hits[Number(k)];
    tip.innerHTML = tipHtml(h.s, h.p);
    tip.style.display = "block";
    tip.style.left = Math.min(e.clientX + 14, window.innerWidth - 330) + "px";
    tip.style.top = e.clientY + 14 + "px";
  });
  chart.addEventListener("mouseleave", function () { tip.style.display = "none"; });
}

renderStatic();
wire();
renderAll();
</script>
</body>
</html>
"""
