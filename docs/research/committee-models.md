# Research: committee models

**Status**: Decided on 29 Nov 2026
**Zone**: yellow

## Decision

Both roles use `mistralai/mistral-large-4-0`.

| Role | Slug | Input | Output | Context | No-retention provider |
| --- | --- | --- | --- | --- | --- |
| Analyst | `mistralai/mistral-large-4-0` | $0.70 / 1M tokens | $2.10 / 1M tokens | 1.05M tokens | Mistral, zero retention, does not train |
| Bear and chair | `mistralai/mistral-large-4-0` | $0.70 / 1M tokens | $2.10 / 1M tokens | 1.05M tokens | Mistral, zero retention, does not train |

Prices and the context size are from the OpenRouter model page on 29 Nov 2026. Mistral is listed there as a zero-retention provider that does not train on prompts. Every call still sends `provider.data_collection: "deny"`.

The slugs are `CommitteeAnalystModel` and `CommitteeChairModel` in `backend/infrastructure/params/production.json`. Python reads those environment variables. The owner turned `CommitteeEnabled` on for T12, the first live run. CDK default stays `false`.

## Why one model

`mistralai/mistral-small-3.2-24b-instruct` is cheaper ($0.075 / $0.20 per 1M, 256K context, structured output) but the providers listed for it on that day were Venice, DeepInfra, and Parasail. Those are not the Mistral zero-retention endpoint, so a `data_collection: deny` route can find nobody to serve it.

DeepSeek V4.1 Flash is cheaper still and may train on prompts. Gemini 3.8 Flash was $0.75 / $3.75 and only listed Google, with zero retention not confirmed. The bear and the chair therefore share Large 4. A second family would add cost or drop the no-retention requirement.

## Cost of one monthly run

The plan's token counts are analyst 60 calls at about 6,000 in and 800 out, bear 30 calls at about 8,000 in and 800 out, and chair 30 calls at about 10,000 in and 1,000 out. At those counts the run is about $0.84. Each prompt also carries the doctrine pack: 7 questions, up to 6 passages, 1,200 characters each, about 12,000 tokens, plus up to 6 journal lessons. The input that is actually sent is closer to 14,000 for the analyst, 16,000 for the bear, and 18,000 for the chair.

| Role | Calls | Input tokens | Output tokens | Cost |
| --- | --- | --- | --- | --- |
| Analyst | 60 | 14,000 | 800 | $0.69 |
| Bear | 30 | 16,000 | 800 | $0.39 |
| Chair | 30 | 18,000 | 1,000 | $0.44 |
| **Total** | | | | **$1.52** |

Retries push a run toward $1.50–$2. That is still under $5. The rebalance-day cap is $8 and the monthly cap is $25.

## Sources

- OpenRouter model page for Mistral Large 4, 29 Nov 2026: input $0.70, output $2.10, 1.05M context, structured outputs.
- OpenRouter provider page for Mistral, 29 Nov 2026: zero retention, does not train.
- `docs/plans/00-overview.md` section 6: model budget 22, day cap 1, rebalance day 8, month cap 25.
- `docs/plans/08-investment-committee.md` token counts.
