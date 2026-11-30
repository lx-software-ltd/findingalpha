# Plan: Ship committee eval fixtures with EngineFn

**Status**: Done. `committee_eval` loaded the five fixtures.
**Zone**: yellow

## Goal

`committee_eval` can run in production. The five fixture companies
travel with the engine bundle, not in `test_fixtures/` (the Lambda
bundler skips that directory on purpose).

## Non-goals

- No change to `python-lambda.ts` (red). Eval data moves to a directory
  the bundler already copies.
- No `monthly_rebalance` until eval actually scores the five cases.

## Files

```
backend/lambda/engine/eval_fixtures/committee_eval.json
backend/lambda/engine/committee_eval.py
backend/lambda/engine/test_committee_eval.py
docs/plans/08-investment-committee.md
```

## Invariants this change preserves

- Kill switches still fail closed.
- Alpaca and factor fixtures stay in `test_fixtures/` (tests only).
- The five companies and their expected answers do not change.

## Done when

- `python3 -m unittest test_committee_eval.py -v` in
  `backend/lambda/engine` — the fixtures load from `eval_fixtures/`.
- After merge and Deploy Backend, `committee_eval` no longer fails with
  a missing `/var/task/test_fixtures/committee_eval.json`.

## Rollback

Revert the pull request.

## Open questions

None.
