# Plan: Brief email subject format

**Status**: Ready
**Zone**: yellow

## Goal

Change the brief email subject from `findingalpha <date>: <action>` to
`[FA] <date> Daily Brief: <action>`. Rebalance briefs keep a parallel
label: `[FA] <date> Rebalance Brief: <action>`.

## Non-goals

- Body text, HTML layout, or send path
- Alert subjects outside `brief.subject`

## Files

- `backend/lambda/engine/brief.py` — `subject()`
- `backend/lambda/engine/test_cycle.py`, `test_brief_view.py`,
  `test_rebalance_chain.py` — expected subjects
- `docs/plans/10-daily-cycle.md` — documented example

## Invariants this change preserves

- Subject still names the date and whether orders are planned
- Rebalance briefs remain distinguishable from daily briefs
- Send-once and HTML escaping behaviour are unchanged

## Done when

- `python3 -m unittest discover -s backend/lambda/engine -p 'test_*.py' -v`
  covers the updated subject assertions
- `python3 -m ruff check backend/lambda/engine/brief.py`

## Rollback

Revert the commit on this branch.

## Open questions

None.
