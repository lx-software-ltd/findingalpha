# Plan: Paper cycle review fixes

**Status**: Implemented
**Zone**: red

## Goal

Make the paper path do what the M09–M11 plans already say: reset a breaker from a JSON body when its cause has cleared, accept confirm on the manual jobs, run the scheduled cycle against the ledger and the paper broker, and stop the order bugs that would block or mis-time that cycle.

## Non-goals

- Turning `TradingEnabled`, `LeverageEnabled`, or `BriefEmailEnabled` on.
- Sending an order from a test or from this change.
- A live broker host, a live secret, or the owner drill.
- Marking roadmap tasks done.

## Files

- `backend/lambda/engine/portfolio_api.py`, `breakers.py`, `api_handler.py`, `trading_jobs.py`
- `backend/lambda/engine/orders.py`, `limits.py`, `holds.py`, `execution.py`, `jobs_handler.py`
- `backend/lambda/engine/broker_alpaca.py`, `ledger.py`, `reconcile.py`, `gate.py`, `brief.py`
- `backend/lambda/engine/cycle_load.py` (new) and the matching `test_*.py` files

## Invariants this change preserves

- The broker host stays the paper host. Any other mode raises.
- A leverage decision still cannot return a level above 1.5.
- The gate phase is `build`, `paper`, or `gate_ready`.
- Synthetic ledger rows stay out of real cash.
- No new order is sent unless `tradingEnabled` is on and the job or route already required it.

## Done when

- `python3 -m unittest discover -s backend/lambda/engine -p 'test_*.py'`
- `python3 -m mypy --ignore-missing-imports .` in `backend/lambda/engine`
- `python3 -m ruff check backend/lambda/engine`

## Rollback

Revert the branch. Nothing is deployed.

## Open questions

None. The missed-brief check on `tick` stays out of this change.

## Bandit follow-up

The pagination cursor is named `cursor`, so an empty string is not flagged as a password. A dividend file that cannot be read returns the rows already accepted and the next date is still read. That keeps one bad object from failing the cycle and from hiding a later dividend.
