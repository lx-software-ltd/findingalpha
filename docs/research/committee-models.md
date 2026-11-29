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

The slugs are `CommitteeAnalystModel` and `CommitteeChairModel` in `backend/infrastructure/params/production.json`. Python reads those environment variables. `CommitteeEnabled` stays `false` until the owner turns it on for the first live run.

## Why one model

`mistralai/mistral-small-3.2-24b-instruct` is cheaper ($0.075 / $0.20 per 1M, 256K context, structured output) but the providers listed for it on that day were Venice, DeepInfra, and Parasail. Those are not the Mistral zero-retention endpoint, so a `data_collection: deny` route can find nobody to serve it.

DeepSeek V4.1 Flash is cheaper still and may train on prompts. Gemini 3.8 Flash was $0.75 / $3.75 and only listed Google, with zero retention not confirmed. The bear and the chair therefore share Large 4. A second family would add cost or drop the no-retention requirement.

## Cost of one monthly run

Token counts from the plan: analyst 60 calls at about 6,000 in and 800 out; bear 30 calls at about 8,000 in and 800 out; chair 30 calls at about 10,000 in and 1,000 out. All three at Large 4 prices:

| Role | Calls | Cost |
| --- | --- | --- |
| Analyst | 60 | $0.35 |
| Bear | 30 | $0.22 |
| Chair | 30 | $0.27 |
| **Total** | | **$0.84** |

That is under $5. The rebalance-day cap is $8 and the monthly cap is $25.

## Sources

- OpenRouter model page for Mistral Large 4, 29 Nov 2026: input $0.70, output $2.10, 1.05M context, structured outputs.
- OpenRouter provider page for Mistral, 29 Nov 2026: zero retention, does not train.
- `docs/plans/00-overview.md` section 6: model budget 22, day cap 1, rebalance day 8, month cap 25.
- `docs/plans/08-investment-committee.md` token counts.
