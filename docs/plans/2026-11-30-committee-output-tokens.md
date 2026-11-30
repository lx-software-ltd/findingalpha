# Plan: Raise committee output tokens and the client timeout

**Status**: Done. Thinking still filled 2,500 tokens on every analyst call. Follow-up: `2026-11-30-committee-large3.md`.
**Zone**: red (`contracts/budgets.json`). Yellow timeout in the same
change because 2500 tokens cannot finish in 45 seconds.

## Goal

T12 dry runs never emitted JSON: high-effort thinking filled 900
tokens, then `none` timed out at 45 seconds with no bill. Drop
`reasoning.effort`. Raise `maxOutputTokens` so JSON can follow
thinking. Raise the OpenRouter wall clock to 150 seconds so the larger
cap can actually return.

## Non-goals

- No CDK Lambda timeout change (already 900 seconds). Chunked resume
  still applies if a dry run exceeds one invoke.
- Extra prose around a finished object still fails (T07).
- No `monthly_rebalance` until eval’s five cases pass.

## Files

```
contracts/budgets.json
backend/lambda/engine/openrouter_client.py
backend/lambda/engine/committee_runtime.py
backend/lambda/engine/test_openrouter_client.py
backend/lambda/engine/test_llm_budget.py
backend/lambda/engine/test_committee.py
```

## Invariants this change preserves

- `provider.data_collection: deny` stays on.
- JSON mode stays on.
- Daily $1 / rebalance-day $8 / monthly $25 caps are unchanged.
- Kill switches are unchanged.

## Done when

- `python3 scripts/sync-contracts.py` and `python3 scripts/check-contracts.py`
- `python3 -m unittest test_openrouter_client.py test_llm_budget.py test_committee.py -v`
- JSON-mode payload omits `reasoning` and `reasoning_effort`.
- `max_output_tokens` is analyst/bear 2500, chair 3200, review 2000.
- `live_chat` passes timeout and wall clock 150.
- After deploy: dry run of AM/DINO/SEZL stores bear and chair output;
  then `committee_eval` scores all five cases.

## Rollback

Revert the pull request.

## Open questions

If 2500 still fills with thinking (`finishReason: length`, empty
content), stop and ask before another raise.
