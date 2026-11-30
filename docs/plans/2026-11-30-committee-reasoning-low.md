# Plan: Cap Mistral Large 4 reasoning so JSON fits

**Status**: Done. Nested `effort: low` was ignored (catalog is `high`/`none` only). Follow-up: `2026-11-30-committee-reasoning-effort.md`.
**Zone**: yellow

## Goal

Committee replies become one JSON object. T12 dry run and `committee_eval`
both failed because `mistralai/mistral-large-4-0` always reasons, default
effort is high, and reasoning tokens count against `max_tokens` (900).
The model fills the cap with "The user wants me to act as an analyst…"
and never emits JSON. `json_mode` is already on.

Send `reasoning.effort: low` on committee calls. Large 4 rejects `none`.
Raising `maxOutputTokens` stays red.

## Non-goals

- No change to `contracts/budgets.json` (red).
- Extra prose around a finished object still fails (T07).
- No `monthly_rebalance` until eval's five cases pass.

## Files

```
backend/lambda/engine/openrouter_client.py
backend/lambda/engine/test_openrouter_client.py
```

## Invariants this change preserves

- Every call still sends `provider.data_collection: deny`.
- JSON mode stays on for the committee.
- Kill switches and budget checks are unchanged.

## Done when

- `python3 -m unittest test_openrouter_client.py -v`
- After deploy: dry run of AM/DINO/SEZL stores bear and chair output;
  `committee_eval` scores all five cases.

## Rollback

Revert the pull request.

## Open questions

If low effort still spends the 900-token cap on thinking, ask for a
red-zone raise of `maxOutputTokens`.
