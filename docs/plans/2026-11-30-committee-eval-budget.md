# Plan: Let committee_eval use the rebalance-day cap

**Status**: Done. Eval `2026-11-30T12-07-36.121Z` called the models. Follow-up: `2026-11-30-committee-eval-risks.md`.
**Zone**: yellow

## Goal

`committee_eval` `2026-11-30T12-00-19.699Z` finished in 387 ms with
no archives. Day spend was already $1.56 from the first rebalance, and
eval calls `llm_budget.check` with the ordinary $1 cap, so every case
halted as invalid before a model call.

Eval already stops at $0.50 of its own. After a rebalance is exactly
when a prompt change needs scoring. Pass `rebalance=True` in the eval
meta so the $8 rebalance-day cap applies.

## Non-goals

- No change to the $0.50 eval envelope, the $1 day cap, or the $8
  rebalance cap.
- No fact sheet change.

## Files

```
backend/lambda/engine/committee_eval.py
backend/lambda/engine/test_committee_eval.py
docs/plans/2026-11-30-committee-eval-budget.md
docs/plans/README.md
```

## Invariants this change preserves

- Eval still stops at $0.50 of model spend.
- A live committee run that is not a rebalance still uses the $1 cap.

## Done when

- `python3 -m unittest discover -s backend/lambda/engine -p 'test_*.py'`
- `python3 -m ruff check backend/lambda scripts .cursor/hooks`
- After Deploy Backend: `committee_eval` makes model calls (archives
  under `committee/eval/`) and scores all eight cases.

## Rollback

Revert the pull request.

## Open questions

None.
