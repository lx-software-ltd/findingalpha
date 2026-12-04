# Plan: Paper cycle fixes and the return rules

**Status**: Implemented
**Zone**: red for `orders.py`, `limits.py`, `breakers.py`, `contracts/**`, and `backend/infrastructure/**`. Yellow for the rest of the engine and the admin console. The owner asked for every defect and return change from the 5 Dec 2026 review to be fixed.

## Goal

Make the paper cycle use real prices, real sectors, the hold window, and real daily-check inputs. Let a full exit through. Keep the leverage level, the market state, and margin interest. Move the monthly rebalance to after Saturday's prices. Hold the top of the screen, let the committee remove a name only with a citation, keep a held name until its rank falls past 40, invest a cash book in one rebalance, and allow buys that sales fund after a drawdown.

## Non-goals

- Turning leverage on. The switch stays off.
- Re-weighting quality, value, and trend.
- Rerunning the stored backtest. The gate stays not measurable for that criterion until a new run stores the current scoring hash.
- Marking owner tasks done. The books cannot see them.
- CloudWatch alarm actions. The existing stack test requires none. Failures and breaker trips email through the brief switch instead.

## Files

- `backend/lambda/engine/market_files.py`, `cycle_load.py`, `cycle_data.py`: the latest session that has a price file.
- `execution.py`, `orders.py`, `limits.py`: sectors, the hold time, a full sale, and buys funded by sales.
- `daily_check.py`, `reconcile.py`: thesis identity, factor snapshots, costs, filings, news, the stored leverage level, and interest.
- `portfolio.py`, `thesis_store.py`, `rebalance_chain.py`: screen ranking, cited vetoes, the rank band, the opening build, and the shadow book.
- `gate.py`, `contracts/gate.json`, `contracts/methodology.json`: evidence and the new rules.
- `jobs_handler.py`, `job_runs.py`, `cycle_alert.py`, `ingest` path: news symbols and failure email.
- `backend/infrastructure/lib/schedules.ts`: Saturday 13:00 refresh, Saturday 18:00 rebalance.
- Admin Holds, Briefs, and Portfolio pages.

## Invariants this change preserves

- The broker client still refuses a live host. Leverage still cannot exceed 1.5, and the switch stays off.
- No order is proposed while trading is off or before the book is opened.
- A buy still needs a thesis id. An uncited avoid does not create an exit.
- A buy that sales do not fund is still refused once the drawdown halt is on.
- The brief still carries no dollar amounts.

## Done when

- `python3 -m unittest discover -s backend/lambda/engine -p 'test_*.py'`
- `python3 -m ruff check backend/lambda scripts .cursor/hooks`
- `python3 scripts/sync-contracts.py` and `python3 scripts/check-contracts.py`
- `npm test` and `npm run build` in `backend/infrastructure`
- `npm test` in `apps/admin_web`, then the mock console in a browser

## Rollback

Revert the pull request. Set `TradingEnabled` off to stop orders without a revert.

## Open questions

None. The rank band is 40 and the rebalance is 18:00 Hong Kong, both from the review.
