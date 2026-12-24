# Data quality log

## NAV data

| # | Problem | How it was found | What I did | Values affected | Confidence |
| --- | --- | --- | --- | --- | --- |
| 1 | Dates in DD/MM format among MM/DD dates i.e. (30/09/2024) | Parsed all dates with the leading format which threw an error | Parsed as DD/MM (day 30 can’t be a month) | 4 | High |
| 2 | Prices 100× too small compared to others | Ran summary stats and plotted values for visual check | Set threshold to 1 and all values below were multiplied by 100| 31 | High |
| 3 | Missing weekday prices and weekends | Compared each product’s dates with every day of the calendar month | Added missing days and rolled forward - weekends also inherited Friday's price (also rolled back for the missing 1st Jan 2023) | 82 days | High; Medium for the 3 month-ends |


## Client holdings

| # | Problem | How it was found | What I did | Values affected | Confidence |
| --- | --- | --- | --- | --- | --- |
| 4 | Month headers in YYYY-DD-MM format (i.e. 2023-31-10) in Client2\_2024-09-30 | Similar to NAV issue, loaded and transposed headers but hit failure with date parse | Swapped day and month for the offending. | 48 (12 headers) | High |
| 5 | Dec 2024 reports stop at November: no December 2024 data | Row check after load, transpose and concatenation of all holdings sheet | Rolled November shares forward for December - this is implemented at the report selection process and values are marked Estimated| 20 | High (decision); Low (estimate) |
| 6 | Zeros where the client still holds the product, all in the Dec 2024 reports | Observation and then filter check once loaded | 17 set to NULL, original kept: 14 gaps marked as dropouts, 5 at a report edge for review. 17 filled from an earlier report; 2 edge cases left as 0 and marked for review | 19 | High-Medium (17 that are filled); Low (2 estimates) |
| 7 | Partner never applied the WCLD 1:3 split to share counts | Pre-split Dec 2023 report agrees with later reports; no 3× jump Mar→Apr 2024 | All WCLD share counts ×3 (post-split basis), avoiding a 70% fake AUM fall and a fake inflow (consulted with AI on what approach to take here)| 295 | Medium (rests on holdings being shares - see Assumptions) |
| 8 | No holdings before Jan 2023, so no January 2023 flows | Observation - earliest month in any report | Marked as NULL not zero | 20 | High |


## Additional checks and actions

**Data:** all sheet names are valid; every client has all 5 reports; same 4 products in every sheet; no duplicate keys in holdings or NAV; no negatives.

**IDs:** ids are all integers; ids in nav match product dimension table; tickers in holdings match product dimension table.

**Schemas:** added NAV and Holdings schema for data validation; added schemas for figure outputs (AUM, REVENUE, AND NET FLOW)
