# Decision log

**Note:** AI was used to verify impact numbers.

**Note:** These are assumptions only and all business logic would need to be verified with relevant stakeholders.

## Holdings and reports

| # | Decision | Why | Impact if wrong |
| --- | --- | --- | --- |
| 0 | The first engineering assumption is that the input file for holdings will continue to be in the format that its currently in and that for the next quarterly refresh a new sheet per client would be added to the excel in keeping with the current pattern. | We can't be sure on how the next quarter is supplied. | Should quarterly reports be sent individually and not appended to the excel via a new sheet we would have to refactor the ingest process. |
| 1 | The biggest decision was deciding that Holdings are **share counts**, and not money. I did flip-flop between shares and money but landed on the assumption that these values are shares. This decision has an impact downstream on other assumptions and calculations. | Shares ignore price moves (slope 0.001 against NAV); a money reading implies ±17.5% flows every month; brief’s wording (“how much of each product”) | Total AUM about 40× smaller ($12.1bn vs $488bn at Dec 2023); revenue and flow methods change |
| 2 | All amounts in USD | NAV currency not stated | Every figure is in another currency; labels change and FX conversion is needed |
| 3 | Partner never applied the WCLD 1:3 split to WCLD shares so I multiplied all WCLD shares by 3 and divided the pre-split nav prices by 3 (a recommendation I consulted with AI) | Pre-split Dec 2023 report values agree with later ones; no 3× jump Mar→Apr 2024 | If partner had adjusted then the WCLD from Apr 2024 is way overstated. Without the fix: understated by two-thirds (Client 4 Apr 2024: $21bn not $63bn). Fixing April onwards only: fake $866m inflow for Client 1 alone |
| 4 | The latest report value wins where earlier reports disagree | Brief: corrections arrive in later reports | A larger data problem that would need addressing - clarification with data partner needed |
| 5 | A zero (or run of up to 2) inside a series is a dropped value; edge zeros held for review but still filled with earlier report values; a zero is kept only if confirmed | All 19 zeros are in one batch of reports with holdings either side or in earlier reports | 17 filled values would revert to 0; the 2-month limit is a judgement |
| 6 | Weekends and missing days use the last available price in NAV; 1 Jan 2023 uses the first price | Checked standard convention with AI regarding weekends | Little effect on revenue. The 3 missing month-ends move AUM |
| 7 | Prices 100× too small are corrected, not dropped | Each is about 1/100 of its neighbours and recovers next day | Negligible: each affects one day of revenue |
| 8 | For AUM I used month-end shares multiplied by month-end price | Brief asks how much the client holds at a given point in time | Unsure |
| 9 | Revenue was calculated mapping accrues every calendar day, with month-end shares held for the whole month | Brief: revenue is earned every day; works for Jan 2023 and Dec 2024 | Straight-line shares between month-ends: total revenue −1.6% |
| 10 | Daily rate = expense ratio ÷ actual days in the year (365, then 366 for leap year) | A full year at a flat holding earns exactly the stated rate | Unsure |
| 11 | GGRA 0.38% applies from 30 June 2024 inclusive | “Changed on 30 June” read as effective that day | Effective 1 July: total revenue −$0.57m |
| 12 | Flows = change in shares × month-end price | Reconciles exactly: previous AUM + flow + market move = AUM | Average monthly price: Jan–Nov 2024 net flows +3.5% ($217.0bn vs $209.6bn); median row 8.3% |
| 13 | Missing December 2024 (and the 2 unresolved Nov 2024 values) estimated by carrying shares forward at most 1 month; AUM and revenue marked Estimated; flows Not available | Brief wants every month of 2024, with uncertain figures marked | Dec 2024 revenue ($264.6m, 10.5% of 2024) moves by however much clients traded (typically ±10%). Leaving December out understates 2024 revenue by 10.5%. The 1-month limit leaves Dec 2024 blank for Client 1 CRUD and Client 5 GGRA |
| 14 | Output tables keep full precision; rounding only in the finance note or dashboard value cards | Rounding first breaks reconciliations and totals |  |
