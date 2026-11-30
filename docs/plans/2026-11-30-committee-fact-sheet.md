# Plan: Make the committee fact sheet readable

**Status**: In progress
**Zone**: yellow

## Goal

The first rebalance's chairs treated universe rank as a sector rank,
treated 246% and 149% ROIC as a quality edge, and wrote "FCF unknown"
on names whose 10-Q cash-flow statements are year-to-date. Sixteen
chairs also cited K10, which was a book heading with no sentence.

Print the company name and sector, say that rank 1 is the highest value
in the universe, hide a ROIC that is not a return on positive capital,
difference year-to-date cash flow into a quarter, and drop a heading
from the doctrine pack.

## Non-goals

- No contract change.
- No change to the three role tasks beyond the fact-block header.
- No news ingest. Missing headlines stay an ingest gap.
- No `monthly_rebalance` until `committee_eval` passes on this sheet.

## Files

```
backend/lambda/engine/fact_sheet.py
backend/lambda/engine/factors_quality.py
backend/lambda/engine/doctrine.py
backend/lambda/engine/committee_prompts.py
backend/lambda/engine/test_fact_sheet.py
backend/lambda/engine/test_factors_quality.py
backend/lambda/engine/test_doctrine.py
backend/lambda/engine/test_committee_prompts.py
docs/plans/08-investment-committee.md
docs/plans/2026-11-30-committee-fact-sheet.md
docs/plans/README.md
```

## Invariants this change preserves

- Fact ids stay `F1..` in the same order for the same inputs. A new
  quarter end appears only when a quarter-length flow already dated
  that end.
- Untrusted text stays inside `<untrusted_data>`.
- Files stay under 500 lines.
- Negative invested capital is missing ROIC, not a large negative
  return.

## Done when

- `python3 -m unittest discover -s backend/lambda/engine -p 'test_*.py'`
- `python3 -m ruff check` on the edited engine files
- After Deploy Backend: `committee_eval` still passes all eight cases.
  Then one `monthly_rebalance`.

## Rollback

Revert the pull request.

## Open questions

None.
