# Plan: Move the committee to Mistral Large 3

**Status**: Approved
**Zone**: red (`backend/infrastructure/params/production.json`). The owner approved in chat on 30 Nov 2026.

## Goal

The committee returns one JSON object per call. Mistral Large 4's
thinking filled the output cap at 900 and at 2,500 tokens on every T12
analyst call (`finishReason: length`), and its effort cannot be lowered
on OpenRouter. Switch both roles to `mistralai/mistral-large-2512`,
which has no reasoning parameter.

## Non-goals

- No engine code change. JSON mode, `data_collection: deny`, and the
  T07 validator stay as they are.
- `maxOutputTokens` and the 150-second timeout stay as in PR #144.
- No `monthly_rebalance` until `committee_eval` passes all five cases.

## Files

```
backend/infrastructure/params/production.json
docs/research/committee-models.md
docs/plans/2026-11-30-committee-large3.md
docs/plans/2026-11-30-committee-output-tokens.md
docs/plans/README.md
```

## Invariants this change preserves

- Mistral's zero-retention endpoint serves the model (`mistral/zdr`).
- Daily $1 / rebalance-day $8 / monthly $25 caps are unchanged.
- `CommitteeEnabled` stays on in production; the CDK default stays off.

## Done when

- `npm test` and `npm run build` in `backend/infrastructure`.
- After Deploy Backend: `EngineFn` has `COMMITTEE_ANALYST_MODEL` and
  `COMMITTEE_CHAIR_MODEL` set to `mistralai/mistral-large-2512`.
- `committee_dry_run` on AM, DINO, SEZL stores analyst, bear, and chair
  output whose references exist in the fact sheet and passages.
- `committee_eval` passes all five cases.

## Rollback

Revert the pull request. Deploy Backend restores Large 4.

## Open questions

If Large 3 writes valid JSON but fails eval on judgement, choose a
different model rather than change token limits.
