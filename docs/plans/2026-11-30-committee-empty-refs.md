# Plan: Drop bear claims that have no refs

**Status**: In progress
**Zone**: yellow

## Goal

Eval `2026-11-30T12-37-42.729Z` (after #152) fixed BURN's string score.
NWIN, HOLD, and BURN still failed: the bear mixed cited objections with
`refs: []` (or a missing refs key) about figures that are not in the
two-fact fixtures. One empty list invalidates the whole reply, so the
chair never runs.

Drop a claim that has no refs, keep the claims that do, and only fail
when nothing remains. An unknown id still fails. The three archived
retries then validate and keep 2, 3, and 2 objections.

## Non-goals

- No prompt change. #152 already told the bear not to send an empty list.
- No fact sheet change.

## Files

```
backend/lambda/engine/committee_schema.py
backend/lambda/engine/test_committee_schema.py
docs/plans/2026-11-30-committee-empty-refs.md
docs/plans/2026-11-30-committee-eval-types.md
docs/plans/README.md
```

## Invariants this change preserves

- Unknown refs still fail.
- A reply whose every claim has empty refs still fails.
- Untrusted text and the contract are unchanged.

## Done when

- `python3 -m unittest discover -s backend/lambda/engine -p 'test_*.py'`
- `python3 -m ruff check backend/lambda scripts .cursor/hooks`
- After Deploy Backend: `committee_eval` passes all eight cases.

## Rollback

Revert the pull request.

## Open questions

None.
