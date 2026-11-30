# Plan: Give the chair the year-on-year change

**Status**: In progress
**Zone**: yellow

## Goal

The 2026-11-30 rebalance bought DXC after the chair listed a year of
falling revenue and operating income as a backed objection. The sheet
gave twelve raw quarters and asked the model to do the arithmetic.

Print "Revenue vs a year earlier" and "Operating income vs a year
earlier" once any quarter is on the sheet. Two or more matched
quarters, with a prior total above zero, become a percent. Otherwise
the value is unknown. Tell the analyst and the chair to use that value.

A rebalance builds the sheet once per name and currently rereads the
whole price history each time. Cache the day's screen, bars, filings
window, quarters, and register hash, and share that cache across the
names of one run.

Add two full-size eval cases from that rebalance's archived prompts.
DXC is expected not to be a buy. CF, where both changes are positive,
is expected to be a buy. Both cases call the analyst, the bear, and
the chair. No canned stage.

## Non-goals

- No contract change, and no code rule that refuses a buy when both
  figures are negative. That decision waits on the replayed DXC case.
- No news ingest.
- No change to the "universe rank unknown" line.
- No retry of a failed model call. That is a separate change.

## Files

```
backend/lambda/engine/fact_sheet.py
backend/lambda/engine/fact_sheet_load.py
backend/lambda/engine/committee.py
backend/lambda/engine/committee_prompts.py
backend/lambda/engine/eval_fixtures/committee_eval.json
backend/lambda/engine/test_fact_sheet.py
backend/lambda/engine/test_committee.py
backend/lambda/engine/test_committee_prompts.py
backend/lambda/engine/test_committee_eval.py
docs/plans/2026-12-01-committee-trend-facts.md
docs/plans/README.md
```

## Invariants this change preserves

- A sheet built without a cache still reads every time.
- A sheet with no quarters gains no trend line, so an empty-quarter
  sheet is unchanged.
- Fact ids already on a sheet stay put. The two lines are appended.
- The eval's internal stop stays $0.50, and a case that hits it fails
  the run. The cap is not raised.

## Done when

`python3 -m unittest discover -s backend/lambda/engine -p 'test_*.py'`
passes, and `ruff check` passes on the edited engine files.

After this and the run-retry change are deployed: `committee_eval`
passes, including DXC not a buy and CF a buy, and then one
`monthly_rebalance`. This plan does not close M08-T12.

## Rollback

Revert the commit. The next sheet omits the two lines and reads the
files per name again. The two eval cases leave with the fixture file.

## Open questions

Whether a negative pair should refuse a buy in code. Decide after the
replayed DXC case, not before.
