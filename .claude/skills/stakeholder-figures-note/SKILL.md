---
name: stakeholder-figures-note
description: Write the 300-word note for senior stakeholders on the client holdings figures — which AUM, revenue and net flow numbers can be trusted, which can't and why, and what is needed from the data partner — by reading figures/aum.csv, figures/revenue.csv and figures/net_flow.csv and judging confidence from holdings_status. Use this whenever the user asks for the stakeholder note, the senior or executive summary, the 300-word note, a "can we trust these numbers" write-up, a data-confidence summary, or a list of asks for the data partner about these figures, even if they don't name the files or the skill.
---

# Stakeholder figures note

Senior stakeholders want to know one thing from this note: which numbers they can
put in front of people, which they can't, and what it will take to fix the rest.
The brief is fixed:

> A note of 300 words at most. Say which figures can be trusted, which can't and
> why, and what you need from the data partner.

The figures come from a pipeline that picks one holding per client, product and
month from overlapping partner reports and labels it with a `holdings_status`.
That status, carried on every row of all three tables, is the main evidence for
confidence. Your job is to turn it into a short, plain-English judgement backed
by exact numbers.

## Step 1: Get the facts from the script

Run the bundled script from the project root with the project's Python:

```bash
.venv/bin/python .claude/skills/stakeholder-figures-note/scripts/summarise_figures.py figures
```

(`uv run python ...` works too.) It reads `aum.csv`, `revenue.csv` and
`net_flow.csv` and prints a fact sheet: the period and coverage (latest month,
last month with no carried-forward rows, which months were carried forward and
from where, months with missing values), totals and share of each metric by
status, the latest month's status mix, net-flow exposure, a client table
(revenue, net flow, AUM and how much of each rests on less certain rows) with
the biggest revenue earner and biggest net inflow and outflow, cross-file
consistency, and which clients, products and months carry each non-reported
status.

The figures are refreshed after every quarterly partner update, so never assume
which months are covered, carried forward or missing. Read them from the
"Period and coverage" section each time; the months named in this skill's
examples are placeholders, not facts.

Take every number in the note from this output. Doing the arithmetic in your
head is how a note ends up quoting a total nobody can reproduce, and these
readers will check.

Things to watch for:

- If the script exits saying a file or column is missing, stop and tell the user
  to run the pipeline (`client-holdings --report-date YYYY-MM-DD`). Don't run it
  yourself unprompted: it overwrites the figures.
- If the consistency check shows differences between files, the tables came
  from different runs. Say so to the user before writing anything.
- Glance at `documentation/questions.md` and `documentation/data_quality_log.md`.
  If they hold more than a heading, they may record answers the partner has
  already given; don't ask again for something already answered.

## Step 2: Judge confidence from holdings_status

The status set is fixed. Read each one as follows:

| Status | What happened | Confidence | Why it matters to a reader |
|---|---|---|---|
| `reported` | Taken from the latest partner report, unchanged from earlier reports (includes zeros the partner confirmed) | Trusted | The partner's figure, consistent across reports |
| `revised` | The latest report restated an earlier month | Trusted, history not final | We use the newest figure, but the partner keeps changing the past, so prior-period comparisons can move |
| `zero_revised` | The partner sent a zero we judged to be a dropout (e.g. a lone 0 between normal values); replaced with the earlier report's or previous month's holding | Use with care | An estimate standing in for a suspect partner value |
| `rolled_forward` | No partner report covers the month, so the last covered month's holding was carried forward (the fact sheet names both months) | Not trusted | Those months are estimates, not data |
| `zero_review` | A zero we couldn't explain or replace; the value is left empty | Not trusted | Missing: AUM and revenue for these rows are blank, and totals understate |

`brought forward` (latest report blank, earlier report's value used) can also
appear; treat it like `zero_revised`.

Then think about each metric, because the same status hurts them differently:

- **AUM** = month-end shares × month-end NAV. Directly as good as the row's
  status.
- **Revenue** accrues daily: month-end shares × each day's NAV × expense ratio.
  It assumes the holding is flat through the month, so it is an estimate even on
  `reported` rows; revenue in carried-forward months rests on copied holdings.
- **Net flow** = change in shares between two month-ends × month-end NAV. A
  month is only as good as the weaker of its two months: the fact sheet counts
  `reported` rows whose previous month isn't. Net flow in a carried-forward
  month is exactly $0 because the holding was copied from the month before, so
  it says nothing about real flows; don't present it as "no flows". The first
  month of each series is blank by design.
  Net flow is inferred from holdings, not taken from subscription and redemption
  records.

The headline is usually where the trust stops. Lead with the latest month in
the fact sheet: the most recent figures are what stakeholders will quote first.
If the latest month is fully reported, say so; that is good news worth leading
with too.

### Pipeline assumptions that also limit trust

These aren't visible in the status column but belong in the asks if space
allows. Look them up when you run rather than relying on memory, because the
pipeline is updated over time:

- Currency is assumed to be USD; the workbook doesn't say.
- Holdings are assumed to be share counts, not market values.
- Corporate actions and fee changes: read `WCLD_STOCK_SPLIT` and
  `EXPENSE_RATIO_CHANGES` in `src/client_holdings/config.py` for the current
  list and dates.
- NAV fixes (small NAVs rescaled ×100, day-first dates): the clean step logs
  how many it fixed. `documentation/data_quality_log.md` may record the counts
  for the latest run; quote a count only if you have one from this run.
- The ticker-to-fund-ID mapping is hard-coded in `load_product` in
  `src/client_holdings/ingest.py`, not supplied by the partner.
- The size of partner restatements isn't in the figures. Quote it only if the
  data quality log gives it.

Pick the two or three that matter most for the reader's decisions. Currency and
missing or carried-forward months usually beat NAV-scale details.

## Step 3: Write the note

**Readers:** senior stakeholders, not analysts. They don't know the pipeline,
the status codes or the column names. Write for someone deciding what to
publish and what to chase.

**Language:** plain English. Translate statuses: "carried forward from
[month]" not `rolled_forward`, "missing" not `zero_review`, "restated by the
partner" not `revised`. Write months as words ("March 2025", not "2025-03").
Use rounded money (e.g. $736bn, $3.98bn) and percentages of value from the fact
sheet. Name clients and products only when the problem is concentrated there
(e.g. a handful of missing series).

**AUM is a balance, not a flow.** The fact sheet's AUM "total" adds month-end
balances across all months, which no one should quote. For AUM, use shares of
value (%) or a single month's figure, such as the latest month. Revenue and net flow
totals do add up over time and can be quoted as period totals.

**Client soundbites:** stakeholders remember the note through a few concrete
lines about clients, so include two or three from the fact sheet's "Clients"
section. Good candidates:

- who drives revenue, and how concentrated it is ("Client4 earned 82% of
  revenue, mostly from Brent Crude Oil");
- the biggest net inflow and the biggest net outflow, by client and product;
- a client whose figures are notably less certain, if one stands out.

Keep each to one short sentence with one number. If a soundbite's figure leans
on less certain rows (roughly 10% or more in the "less certain" column), or on
carried-forward or missing months, say so in a few words; a soundbite that
later turns out wrong does more damage than a caveat. Quote AUM for a client
only at the month the fact sheet gives, never summed across months. Whoever
leads changes from quarter to quarter, so always take the names from the fact
sheet.

**Structure:** use this template. Headings count toward the word limit, so keep
them short.

```markdown
# Client holdings figures: what we can trust

[One or two sentences: the bottom line, with the share of value that is solid.]

**Client highlights:** [Two or three one-line soundbites: revenue driver, biggest
inflow and outflow.]

**Can be trusted:** [What, how much (% of value), and why.]

**Use with care:** [What, how much, and why.]

**Cannot be trusted yet:** [What, how much, and why. Lead with the latest month if it is affected.]

**What we need from the data partner:**
1. [Specific ask, tied to a problem above]
2. ...
```

Make each partner ask concrete enough to send as-is: name the month, client or
product, and the confirmation needed. "Send [month] holdings for all clients"
beats "improve data completeness". Three to five asks is about right.

**Length:** 300 words is a hard ceiling, not a target; 250–300 is the sweet
spot. Count with `wc -w` and cut until it fits. Cut adjectives and repetition
first, then the least decision-relevant caveat, then a third soundbite. Never
cut the partner asks.

## Step 4: Save and report

Save the note to `note/note.md`. If a file is already there and
it isn't one this skill wrote before, ask before overwriting.

Tell the user, briefly:

- where the note is and its word count (from `wc -w`);
- which figures you judged trusted or not, in a line or two;
- anything you noticed that didn't fit in 300 words but they should know;
- any stale-file or consistency problems from Step 1.
