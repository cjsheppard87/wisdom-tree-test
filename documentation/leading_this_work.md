# Leading this work

## How would you store these reports so that corrected months are handled, and we can always see what we reported on a given date?

- I would never overwrite values from previous reports - and I would store each partner file that is received in a 'raw' layer of a proposed data pipeline where every report is left unchanged and left exactly as it was received.
- After a cleaning and validation step I would look to create an append-only holdings table (or even one that re-runs a full concatenation every quarter - especially if size is small and runs are efficient). This holdings table would preserve one row per client, product, month and report, carrying over the report date, its received date and holdings value.
- A correction is a new row from a later report; old rows stay. 
- I would also add data integrity checks that look at large swings or sudden zeros. If these aren't addressed by the data partner we would need to include a status column to identify the state of potentially erroneous numbers.
- I would consider splitting up holdings into individual client tables.
- The selection of holdings at a given month is always a query and not a stored answer: "latest usable value from reports received on or before date X” gives the figures as they stood on X. Using received date rather than report date makes as-at views exact (and not limited to quarter).
- I would consider using a Data Warehouse for managing these tables.


## What would you agree with the data partner to stop these problems at source?

Not all requests will be plausible and, inevitably, there will be a workaround required but I would discuss with the data partner on these:

- A written data contract of some sort.
- I would suggest moving away from Excel and used a more fixed format such as an API template. 
- I would ask that ISO dates are consistent and all published holdings are accompanied with a WT ID
- Units are a must with an explicit column saying shares or market value, and the currency.
- I would request that quarterly reports are only sent with all months accounted for.
- Missing values are acceptable but should be accompanied by a reason (a possible reason code could be incorporated). A zero can only be used if the client sold out.
- No silent revisions to report numbers - revisions to previous months are accompanied with reasons for change.

(Regardless of what is agreed with the data partner validation on load is still critical).


## This will run every quarter. How would you hand it to a junior engineer or an AI agent, and how would you review their work before the figures go to Finance?

- I would hand over a runbook and a set of instructions to a junior engineer, or an AI agent. 
- They will not have permission to publish (to avoid accidental publication). 
- They can run the pipeline, investigate warnings and updates config for known events, but cannot change business rules without sign-off. Regardless, any code change (config included) must go via a feature branch and pull request.
- Integrity checks must run before anything goes to Finance.
