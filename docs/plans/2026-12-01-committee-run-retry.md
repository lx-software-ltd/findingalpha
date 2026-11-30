# Plan: Finish a committee run that dropped calls

**Status**: In progress
**Zone**: yellow

## Goal

The rebalance on 30 Nov 2026 reported succeeded after 13 model calls
failed. Those names were never retried, and 12 buy theses from the
earlier run stayed active, including names this run rejected or never
reached. A chair that sent a kill-criterion threshold outside its range
was told only that some threshold was wrong, and sent the same bad
value again.

Retry each failed call once before the stage closes. Log the status and
the error. Count a name that still failed under `failed` on the run.
When a rebalance succeeds, supersede active theses for names it does
not hold and did not buy or hold. Name the criterion, the value, and
the range in the retry note.

## Non-goals

- No change to buy, hold, or avoid rules. A decline check in code stays
  a red-zone question until the replayed DXC case is read.
- No fact-sheet change. The year-on-year lines are a separate change.
- No second model call from an HTTP request.
- A budget stop does not retire theses and does not resume.

## Files

```
backend/lambda/engine/committee.py
backend/lambda/engine/committee_runtime.py
backend/lambda/engine/committee_schema.py
backend/lambda/engine/committee_prompts.py
backend/lambda/engine/thesis_store.py
backend/lambda/engine/test_committee.py
backend/lambda/engine/test_committee_schema.py
backend/lambda/engine/test_committee_prompts.py
backend/lambda/engine/test_thesis_store.py
backend/lambda/engine/test_jobs_handler.py
docs/plans/2026-12-01-committee-run-retry.md
docs/plans/README.md
```

## Invariants this change preserves

- A failed call is not an invalid reply. Invalid twice is still avoid.
- Avoid on a name we do not hold still writes no thesis.
- A held name keeps its thesis when this run does not decide it.
- A dry run writes no thesis and retires nothing.
- Untrusted text stays inside `<untrusted_data>`.
- Files stay under 500 lines.

## Done when

- `python3 -m unittest discover -s backend/lambda/engine -p 'test_*.py'`
- `python3 -m ruff check` on the edited engine files
- After Deploy Backend, together with the fact-sheet follow-up:
  `committee_eval`, then one `monthly_rebalance`.

## Rollback

Revert the pull request. Superseded thesis rows stay superseded.

## Open questions

Whether a buy should be refused in code when revenue and operating
income are both below a year earlier. Decide after the replayed DXC
case, not in this change.
