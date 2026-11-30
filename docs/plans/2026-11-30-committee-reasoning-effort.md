# Plan: Send Mistral's reasoning_effort so JSON fits

**Status**: Done. Live Lambda sent `reasoning_effort: low`; dry run 4 still invalid 3. Follow-up: `2026-11-30-committee-reasoning-none.md`.
**Zone**: yellow

## Goal

Committee replies become one JSON object. After PR 141, a third dry run
of AM, DINO, and SEZL (`2026-11-30T05-41-29.622Z`) still stored three
invalid analyst shells. EngineFn was the #141 deploy. OpenRouter's model
catalog for `mistralai/mistral-large-4-0` lists `reasoning.supported_efforts`
as `high` and `none` only. Nested `reasoning.effort: low` is ignored, so
the default stays high and thinking still fills the 900-token cap.

The model advertises top-level `reasoning_effort`. Mistral's native API
accepts `low`. Send that on JSON-mode committee calls. Do not send
`none` (Large 4 rejects it). Do not raise `maxOutputTokens` (red).

## Non-goals

- No change to `contracts/budgets.json` (red).
- Extra prose around a finished object still fails (T07).
- No `committee_eval` or `monthly_rebalance` until a dry run stores
  bear and chair output.

## Files

```
backend/lambda/engine/openrouter_client.py
backend/lambda/engine/test_openrouter_client.py
```

## Invariants this change preserves

- `provider.data_collection: deny` stays on.
- JSON mode stays on.
- Kill switches and budget checks are unchanged.

## Done when

- `python3 -m unittest test_openrouter_client.py -v`
- JSON-mode payload includes `reasoning_effort: low` and omits nested
  `reasoning.effort`.
- After deploy: dry run of AM/DINO/SEZL stores bear and chair output;
  then `committee_eval` scores all five cases.

## Rollback

Revert the pull request.

## Open questions

If `reasoning_effort: low` is also ignored, ask for a red-zone raise of
`maxOutputTokens`. OpenRouter's documented `low` share is about 20% of
`max_tokens`; 180 thinking tokens plus JSON should fit in 900.
