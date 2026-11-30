# Plan: Send OpenRouter reasoning.effort none

**Status**: Done. `none` timed out at 45s per symbol (transport, $0 billed). Follow-up: `2026-11-30-committee-output-tokens.md`.
**Zone**: yellow

## Goal

Committee replies become one JSON object inside 900 tokens. Nested
`effort: low` and top-level `reasoning_effort: low` did not change the
live replies. OpenRouter catalogs `mistralai/mistral-large-4-0` as
`supported_efforts: high, none`. Send `reasoning.effort: none` on
JSON-mode committee calls. Archive `finishReason` and token usage next
to the prompt so a later miss is visible.

## Non-goals

- No change to `contracts/budgets.json` (red).
- No change to the 45-second OpenRouter timeout.
- Extra prose around a finished object still fails (T07).
- No `monthly_rebalance` until eval's five cases pass.

## Files

```
backend/lambda/engine/openrouter_client.py
backend/lambda/engine/committee_runtime.py
backend/lambda/engine/committee.py
backend/lambda/engine/test_openrouter_client.py
backend/lambda/engine/test_committee.py
```

## Invariants this change preserves

- `provider.data_collection: deny` stays on.
- JSON mode stays on.
- Kill switches and budget checks are unchanged.
- A transport error is still recorded on that company; the run continues.

## Done when

- `python3 -m unittest test_openrouter_client.py test_committee.py -v`
- JSON-mode payload is `reasoning: {effort: none}` and omits
  `reasoning_effort`.
- A fake chat that returns usage stores `finishReason` and token counts
  on the S3 archive object.
- After deploy: dry run of AM/DINO/SEZL stores bear and chair output;
  then `committee_eval` scores all five cases.

## Rollback

Revert the pull request.

## Open questions

If OpenRouter rejects `none`, the call fails as transport and costs
nothing. Then ask for a red-zone `maxOutputTokens` raise and a longer
client timeout together. The 45-second wall clock cannot absorb 2500
output tokens.
