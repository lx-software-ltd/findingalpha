# Plan: Make the committee discriminate

**Status**: In progress
**Zone**: yellow

## Goal

The first rebalance, run `2026-11-30T09-20-48.633Z` on Mistral Large 3,
finished under budget with a citation on every thesis, but no stage
exercised judgement:

- The analyst advanced 59 of 59 and scored 54 of them 4. Thirty first
  replies had more than 8 claims and were retried; the limit is not in
  the prompt.
- The bear rated 23 cases serious, 5 fatal, none minor. In about 12 of
  28 replies `objections[].claim` held the analyst's point under
  attack, not the objection.
- The chair chose buy 21 times, hold 4 times, and avoid never. Eighteen
  rationales said the bear lacked factual support. One dismissed
  falling operating income because it was not among the prompt's
  examples. Three used "kill thresholds not yet breached" as a reason
  to buy. Seventeen of 20 stored buys have conviction 4.
- Buys rested on figures such as a 246% or 149% return on capital.

Rewrite the three role tasks so each one has a test to apply, and add
three eval cases taken from that run, because the five two-fact cases
passed and did not predict it.

## Non-goals

- No change to the validator or to `contracts/committee.json`.
- No fact sheet change. Sector name, rank direction, the ROIC guard and
  quarterly cash flows are the next plan.
- No retry of failed calls, and no change to the retry note.

## Files

```
backend/lambda/engine/committee_prompts.py
backend/lambda/engine/committee_eval.py
backend/lambda/engine/eval_fixtures/committee_eval.json
backend/lambda/engine/test_committee_prompts.py
backend/lambda/engine/test_committee_eval.py
docs/plans/08-investment-committee.md
docs/plans/reference.md
docs/plans/2026-11-30-committee-judgement.md
docs/plans/2026-11-30-committee-chair-decision.md
docs/plans/README.md
```

## Invariants this change preserves

- Untrusted text stays inside `<untrusted_data>`; every task and rule
  sits outside it.
- Limits in the prompts are read from the contract.
- A `buy` still needs a K citation, two F refs, and a kill criterion.
- The five existing eval cases keep their expected answers.
- The eval stays under 0.50 US dollars a run.

## Done when

- `python3 -m unittest discover -s backend/lambda/engine -p 'test_*.py'`
- `python3 -m ruff check backend/lambda scripts .cursor/hooks`
- After Deploy Backend: `committee_eval` passes all eight cases.
- Then one `monthly_rebalance` after the fact sheet plan: the chair
  uses all three decisions, and far fewer analyst replies are retried.

## Rollback

Revert the pull request.

## Open questions

- Whether a stricter analyst should cut the debate list below 30. The
  contract's `debateSize` is unchanged; a rejected name is left out.
