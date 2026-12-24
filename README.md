# wt-figures

Turns a partner Excel workbook (daily NAV prices and quarterly client holdings reports) into monthly AUM, revenue and net flows per client and product for 2023–2024.

## Setup and run

Requires Python 3.11 or later.

### With uv

```bash
uv sync
uv run pytest
uv run wt-figures --input data/raw/<workbook>.xlsx --output outputs/
```

### With pip

```bash
python3.11 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
pip install -e .
pytest
wt-figures --input data/raw/<workbook>.xlsx --output outputs/
```

`requirements.txt` is generated from the uv lockfile with
`uv export --no-hashes --format requirements-txt > requirements.txt`.

## Outputs

_To be completed._

## Data quality

_To be completed. See [docs/data_quality_log.md](docs/data_quality_log.md)._

## Decisions

_To be completed. See [docs/decision_log.md](docs/decision_log.md)._

## Docs

_To be completed._
