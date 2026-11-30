# Research: committee models

**Status**: Revised on 30 Nov 2026 (first decided 29 Nov 2026)
**Zone**: yellow

## Decision

Both roles use `mistralai/mistral-large-2512` (Mistral Large 3).

| Role | Slug | Input | Output | Context | No-retention provider |
| --- | --- | --- | --- | --- | --- |
| Analyst | `mistralai/mistral-large-2512` | $0.50 / 1M tokens | $1.50 / 1M tokens | 262K tokens | Mistral (`mistral/zdr`), zero retention, does not train |
| Bear and chair | `mistralai/mistral-large-2512` | $0.50 / 1M tokens | $1.50 / 1M tokens | 262K tokens | Mistral (`mistral/zdr`), zero retention, does not train |

Prices, context, and providers are from the OpenRouter endpoints API on 30 Nov 2026. Every call still sends `provider.data_collection: "deny"`.

The slugs are `CommitteeAnalystModel` and `CommitteeChairModel` in `backend/infrastructure/params/production.json`. Python reads those environment variables. The owner turned `CommitteeEnabled` on for T12, the first live run. CDK default stays `false`.

## Why not Large 4

The first choice was `mistralai/mistral-large-4-0`. It always reasons, and reasoning tokens count against `max_tokens`. OpenRouter lists its efforts as `high` and `none` only. In the T12 dry runs on 30 Nov 2026:

- `low`, sent as `reasoning.effort` and as `reasoning_effort`, was ignored.
- `none` did not return inside 45 seconds.
- At the default effort, every analyst call stopped with `finishReason: length` at 900 and then at 2,500 completion tokens, with thinking and no JSON object.

Large 3 has no reasoning parameter on OpenRouter, so the whole output cap is available for the JSON reply.

## Why one model

`mistralai/mistral-small-3.2-24b-instruct` is cheaper ($0.075 / $0.20 per 1M, 256K context, structured output) but the providers listed for it on 29 Nov were Venice, DeepInfra, and Parasail. Those are not the Mistral zero-retention endpoint, so a `data_collection: deny` route can find nobody to serve it.

DeepSeek V4.1 Flash is cheaper still and may train on prompts. Gemini 3.8 Flash was $0.75 / $3.75 and only listed Google, with zero retention not confirmed. The bear and the chair therefore share the analyst's model. A second family would add cost or drop the no-retention requirement.

## Cost of one monthly run

The doctrine pack makes the input that is actually sent about 14,000 tokens for the analyst, 16,000 for the bear, and 18,000 for the chair. The T12 dry-run prompts were about 11,200 tokens.

| Role | Calls | Input tokens | Output tokens | Cost |
| --- | --- | --- | --- | --- |
| Analyst | 60 | 14,000 | 800 | $0.49 |
| Bear | 30 | 16,000 | 800 | $0.28 |
| Chair | 30 | 18,000 | 1,000 | $0.32 |
| **Total** | | | | **$1.09** |

Retries push a run toward $1.50. That is well under the rebalance-day cap of $8 and the monthly cap of $25.

## Sources

- OpenRouter endpoints API for `mistralai/mistral-large-2512`, 30 Nov 2026: Mistral `zdr` endpoint, input $0.50, output $1.50, 262K context, `response_format` and `structured_outputs`, no `reasoning`.
- OpenRouter endpoints API for `mistralai/mistral-large-4-0`, 30 Nov 2026: `reasoning` and `include_reasoning` supported.
- T12 dry-run archives under `committee/<runId>/` in the data bucket, 30 Nov 2026.
- `docs/plans/00-overview.md` section 6: model budget 22, day cap 1, rebalance day 8, month cap 25.
- `docs/plans/08-investment-committee.md` token counts.
