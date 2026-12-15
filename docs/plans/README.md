# Plans

A yellow-zone change starts as a short plan copied from
[`_template.md`](_template.md).
Red-zone work is planned in chat and waits for an explicit approval
before any write. The zone map is
[`docs/architecture/zones.md`](../architecture/zones.md).

## The build plan

The numbered files are the build plan for the whole system. Read them in
order. Each milestone is one or more pull requests.

| File | What it covers |
| --- | --- |
| [`00-overview.md`](00-overview.md) | What we build, decisions, rules, architecture, cost, milestone order, how to work |
| [`reference.md`](reference.md) | Names, parameters, data model, storage layout, routes, schedules. Look things up here |
| [`owner-checklist.md`](owner-checklist.md) | Everything only the owner can do, and which milestone it blocks |
| [`01-agent-harness.md`](01-agent-harness.md) | Rules, zones, hooks, checks, CI |
| [`02-infrastructure-skeleton.md`](02-infrastructure-skeleton.md) | CDK stacks, sign-in, API, web hosting, deploy workflows |
| [`03-admin-dashboard.md`](03-admin-dashboard.md) | The dashboard on `admin.<domain>` behind Cognito |
| [`03a-external-api.md`](03a-external-api.md) | API keys with tiers and scopes for other systems |
| [`04-data-ingest.md`](04-data-ingest.md) | Universe, prices, fundamentals, news |
| [`05-methodology-and-factors.md`](05-methodology-and-factors.md) | Methodology register and the factor library |
| [`06-screen-and-backtest.md`](06-screen-and-backtest.md) | The numeric screen and the 2016–2026 backtest |
| [`07-knowledge-base.md`](07-knowledge-base.md) | Bedrock Managed Knowledge Base, sync, retrieval, MCP |
| [`08-investment-committee.md`](08-investment-committee.md) | The model committee, budgets, thesis journal |
| [`09-portfolio-ledger-broker.md`](09-portfolio-ledger-broker.md) | Portfolio rules, leverage, ledger, tax provision, paper broker |
| [`10-daily-cycle.md`](10-daily-cycle.md) | Holds, order execution, the daily email, dashboard pages |
| [`11-safety-and-go-live-gate.md`](11-safety-and-go-live-gate.md) | Breakers, the drill, the gate report, real-money outline |

Every numbered milestone file uses the headings of
[`_template.md`](_template.md) and
adds a **Steps** section. Steps have ids such as `M03-T05`. The
dashboard's Roadmap page shows those ids, so do not renumber them.

## Other plans

| File | What it covers |
| --- | --- |
| [`data-precision-followups.md`](data-precision-followups.md) | Follow-ups on data precision |
| [`data-precision-review-fixes.md`](data-precision-review-fixes.md) | Fix the data-precision review findings |
| [`2026-11-24-bandit-application-asserts.md`](2026-11-24-bandit-application-asserts.md) | Reviewed asserts Bandit still reports in engine code |
| [`2026-11-24-public-www-lighthouse-ci.md`](2026-11-24-public-www-lighthouse-ci.md) | Lighthouse CI for the public logo site |
| [`2026-11-25-code-scanning-alerts.md`](2026-11-25-code-scanning-alerts.md) | Clear the open Semgrep alerts on secret reads and the data-source probe |
| [`2026-11-26-api-review-r3-f1.md`](2026-11-26-api-review-r3-f1.md) | Deny a DynamoDB error from the public API authorizer and tidy the wire codec |
| [`2026-11-26-semgrep-category.md`](2026-11-26-semgrep-category.md) | Upload Semgrep to the category the open alerts already use |
| [`2026-11-27-boto3-pin.md`](2026-11-27-boto3-pin.md) | Accept the engine boto3 and botocore 1.44.7 pin |
| [`2026-11-27-dependabot-batch.md`](2026-11-27-dependabot-batch.md) | Open one pull request for routine Dependabot updates |
| [`2026-11-30-admin-sidebar-toggle.md`](2026-11-30-admin-sidebar-toggle.md) | Hide and show the admin navigation rail |
| [`2026-11-30-committee-dynamodb-decimals.md`](2026-11-30-committee-dynamodb-decimals.md) | Convert floats before DynamoDB writes so committee cases save |
| [`2026-11-30-committee-eval-bundle.md`](2026-11-30-committee-eval-bundle.md) | Ship committee eval fixtures with EngineFn (not `test_fixtures/`) |
| [`2026-11-30-committee-json-only.md`](2026-11-30-committee-json-only.md) | Stop the committee model writing reasoning instead of JSON |
| [`2026-11-30-committee-reasoning-low.md`](2026-11-30-committee-reasoning-low.md) | Cap Mistral Large 4 reasoning so JSON fits in 900 tokens |
| [`2026-11-30-committee-reasoning-effort.md`](2026-11-30-committee-reasoning-effort.md) | Send Mistral `reasoning_effort=low`; OpenRouter ignored nested `effort` |
| [`2026-11-30-committee-reasoning-none.md`](2026-11-30-committee-reasoning-none.md) | Send OpenRouter `reasoning.effort: none` and archive finish reason |
| [`2026-11-30-committee-output-tokens.md`](2026-11-30-committee-output-tokens.md) | Raise maxOutputTokens and the 45s OpenRouter timeout |
| [`2026-11-30-committee-large3.md`](2026-11-30-committee-large3.md) | Move the committee to Mistral Large 3; Large 4 thinking cannot be capped |
| [`2026-11-30-committee-prompt-decimals.md`](2026-11-30-committee-prompt-decimals.md) | Render stored committee cases as plain numbers in bear and chair prompts |
| [`2026-11-30-committee-chair-rules.md`](2026-11-30-committee-chair-rules.md) | Tell the chair the citation, kill-criterion, and limit rules from the contract |
| [`2026-11-30-committee-chair-decision.md`](2026-11-30-committee-chair-decision.md) | Define buy, hold, and avoid for the chair; "unanswered" always meant avoid |
| [`2026-11-30-committee-judgement.md`](2026-11-30-committee-judgement.md) | Make the analyst, bear, and chair discriminate; three eval cases from the first rebalance |
| [`2026-11-30-committee-eval-budget.md`](2026-11-30-committee-eval-budget.md) | Let committee_eval use the $8 rebalance-day cap; the $1 cap blocked it after the first rebalance |
| [`2026-11-30-committee-eval-risks.md`](2026-11-30-committee-eval-risks.md) | Stop the analyst listing each fact id as its own risk; explain the risks retry |
| [`2026-11-30-committee-eval-types.md`](2026-11-30-committee-eval-types.md) | Integer scores and no empty bear refs; BURN and NWIN failed eval on shape |
| [`2026-11-30-committee-empty-refs.md`](2026-11-30-committee-empty-refs.md) | Drop bear claims with empty refs; keep the cited ones so the chair can run |
| [`2026-11-30-committee-fact-sheet.md`](2026-11-30-committee-fact-sheet.md) | Name, sector, rank scale, ROIC guard, year-to-date FCF, drop heading passages |
| [`2026-12-01-committee-run-retry.md`](2026-12-01-committee-run-retry.md) | Retry a failed committee call once, and drop theses a rebalance did not confirm |
| [`2026-12-01-committee-trend-facts.md`](2026-12-01-committee-trend-facts.md) | Precompute the year-on-year change, cache the day's reads, replay DXC and CF at full size |
| [`2026-12-01-committee-decline-buy.md`](2026-12-01-committee-decline-buy.md) | Refuse a buy when both year-on-year figures are negative |
| [`2026-12-01-boto3-pin.md`](2026-12-01-boto3-pin.md) | Accept the engine boto3 and botocore 1.44.9 pin |
| [`2026-12-03-committee-review-fixes.md`](2026-12-03-committee-review-fixes.md) | Correct the committee close-out |
| [`2026-12-04-ses-send.md`](2026-12-04-ses-send.md) | Let EngineFn send the brief from one address when a domain is set |
| [`2026-12-04-brief-email-on.md`](2026-12-04-brief-email-on.md) | Turn the BriefEmailEnabled stack parameter on |
| [`2026-12-04-paper-trading-on.md`](2026-12-04-paper-trading-on.md) | Turn paper TradingEnabled on and confirm broker_setup from System |
| [`2026-12-04-paper-cycle-fixes.md`](2026-12-04-paper-cycle-fixes.md) | Paper cycle review fixes |
| [`2026-12-04-rebalance-chain.md`](2026-12-04-rebalance-chain.md) | Rebalance chain and the daily brief |
| [`2026-12-05-brief-email-subject.md`](2026-12-05-brief-email-subject.md) | Brief email subject format |
| [`2026-12-05-paper-cycle-fixes.md`](2026-12-05-paper-cycle-fixes.md) | Paper cycle fixes and the return rules |
| [`2026-12-05-stale-trailing-figures.md`](2026-12-05-stale-trailing-figures.md) | Stale trailing figures and the displayed schedules |
| [`2026-12-07-boto3-pin.md`](2026-12-07-boto3-pin.md) | Accept the engine boto3 and botocore 1.44.15 pin |
| [`2026-12-08-partner-key-use-mail.md`](2026-12-08-partner-key-use-mail.md) | Report a partner-key use to the shared mailer |
| [`2026-12-11-mail-kit-findingalpha.md`](2026-12-11-mail-kit-findingalpha.md) | Send the brief and job-failed mail through the mail kit |
| [`2026-12-11-mail-kit-findingalpha-review.md`](2026-12-11-mail-kit-findingalpha-review.md) | Grant raw send, and fix the brief and job-mail review findings |
| [`2026-12-12-holds-phone-veto.md`](2026-12-12-holds-phone-veto.md) | Keep the Holds veto reachable on a phone |
| [`2026-12-12-remove-dead-code.md`](2026-12-12-remove-dead-code.md) | Remove unused admin helpers and engine accessors |
| [`2026-12-15-boto3-pin.md`](2026-12-15-boto3-pin.md) | Keep engine boto3 patch bumps on the checked 1.44 line |

## Status values

`Draft` (not approved), `Approved` (owner said go in chat), `In progress`,
`Done`. Change the status line in the same pull request that changes
the work.
