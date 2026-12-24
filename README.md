# wt-figures

Turns a partner Excel workbook (daily NAV prices and quarterly client holdings reports) into monthly AUM, revenue and net flows per client and product for 2023–2024.

## Setup

Requires Python 3.12 or later (`.python-version` pins 3.13 for uv). Put the
partner workbook at `data/HistoricalClientHoldings 1.xlsx`; the file name is
set by `FILENAME` in `src/client_holdings/config.py`.

### With uv (recommended)

```bash
uv sync                      # creates .venv with the package and dev tools
```

### With pip

```bash
python3.12 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt  # pinned packages, including the package itself (-e .)
```

`requirements.txt` is generated from the uv lockfile. After changing
dependencies (`uv add <package>`), regenerate it with:

```bash
uv export --no-hashes --format requirements-txt > requirements.txt
```

## Run

```bash
uv run client-holdings --report-date 2024-12-31
```

- `--report-date` must be a quarter end written as YYYY-MM-DD (`YYYY-03-31`,
  `YYYY-06-30`, `YYYY-09-30` or `YYYY-12-31`). Only partner reports dated on or
  before it are used. If omitted, `REPORT_DATE` from `config.py` is used.
- `-v` / `--verbose` adds per-sheet detail to the progress log.
- Without uv, activate `.venv` and run `client-holdings --report-date 2024-12-31`
  or `python -m client_holdings.pipeline --report-date 2024-12-31`.

A run writes, overwriting any previous run:

| File | Contents |
|---|---|
| `figures/aum.csv` | Month-end AUM per client and product (`aum_usd`) |
| `figures/revenue.csv` | Monthly revenue per client and product (`revenue_usd`) |
| `figures/net_flow.csv` | Monthly net flow per client and product (`net_flow_usd`) |
| `dashboard/dashboard_<report-date>.html` | Self-contained dashboard; opens offline |

Every row carries a `holdings_status` saying how far it can be trusted.

## Tests and checks

```bash
uv run pytest                # unit tests
uv run ruff check .          # lint (includes docstring rules)
uv run ruff format --check . # formatting
uv run mypy src              # type check
```

Without uv, run the same commands without `uv run` inside the activated `.venv`.

## Repository structure

```text
.
├── .claude/skills/stakeholder-figures-note/
│   ├── SKILL.md                    # Claude skill: writes the 300-word stakeholder note
│   └── scripts/summarise_figures.py  # fact sheet the skill quotes its numbers from
├── dashboard/
│   ├── dashboard_2024-09-30.html   # dashboard as of the Q3 2024 report date
│   └── dashboard_2024-12-31.html   # dashboard as of the Q4 2024 report date
├── data/
│   └── HistoricalClientHoldings 1.xlsx  # partner workbook (raw input, never modified)
├── documentation/
│   ├── ai_usage.md                 # where AI tools were used and how output was checked
│   ├── data_quality_log.md         # data issues found and how each was handled
│   ├── decision_log.md             # dated analytical and design decisions
│   ├── finance_note.md             # how AUM, revenue and net flows are defined
│   ├── leading_this_work.md        # planning, review and stakeholder communication
│   └── questions.md                # open questions for the partner or business
├── figures/
│   ├── .gitkeep                    # keeps the folder in git when empty
│   ├── aum.csv                     # month-end AUM per client and product
│   ├── net_flow.csv                # monthly net flow per client and product
│   └── revenue.csv                 # monthly revenue per client and product
├── note/
│   └── note.md                     # stakeholder note on which figures can be trusted
├── src/client_holdings/
│   ├── __init__.py                 # package marker
│   ├── aum.py                      # month-end AUM: shares x month-end NAV
│   ├── clean.py                    # clean raw NAV and holdings: names, types, dates, NAV scale
│   ├── config.py                   # paths, expense-ratio changes, WCLD split, default report date
│   ├── dashboard.py                # builds the self-contained HTML dashboard
│   ├── ingest.py                   # reads the workbook as-is; product reference table
│   ├── net_flow.py                 # monthly net flow: change in shares x month-end NAV
│   ├── pipeline.py                 # end-to-end run and the client-holdings command
│   ├── revenue.py                  # daily revenue accrual summed to months
│   ├── save.py                     # writes the figures CSVs
│   ├── schema.py                   # pandera schemas for cleaned tables and metric outputs
│   └── transform.py                # zero rules, latest-report selection, statuses, NAV fill
├── tests/
│   ├── conftest.py                 # shared fixtures
│   ├── test_aum.py
│   ├── test_clean.py
│   ├── test_dashboard.py
│   ├── test_ingest.py
│   ├── test_net_flow.py
│   ├── test_revenue.py
│   ├── test_schema.py
│   └── test_transform.py
├── .gitignore
├── .python-version                 # Python version uv uses (3.13)
├── README.md
├── pyproject.toml                  # package metadata, dependencies, ruff and pytest config
├── requirements.txt                # pinned dependencies for pip, exported from uv.lock
└── uv.lock                         # uv lockfile
```

## Delivery

1. Output tables (Part A): See [figures/](figures/)._
2. Data quality log (Part B): See [documentation/data_quality_log.md](documentation/data_quality_log.md)._
3. Decision log (Part C): See [documentation/decision_log.md](documentation/decision_log.md)._
4. Note to the Head of Finance (Part D): See [note/note.md](note/note.md)._
5. View of the figures for senior readers (Part D): See [dashboard/](dashboard/)._
6. Answers on leading this work (Part E): See [documentation/leading_this_work.md](documentation/leading_this_work.md)._
7. Record of your AI use: See [documentation/ai_usage.md](documentation/ai_usage.md)._