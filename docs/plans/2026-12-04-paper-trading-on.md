# Plan: Turn paper trading on

**Status**: Approved (owner asked to simulate buying and selling on 4 Dec 2026)
**Zone**: red (`backend/infrastructure/params/production.json`) and yellow (`apps/admin_web`)

## Goal

Let the Alpaca **paper** account receive the monthly rebalance. `TradingEnabled` turns on in the params file. The System page sends `confirm: true` for `broker_setup`, which the API requires to open the book. Leverage stays off. There is still no live broker and no click-to-trade screen.

## Non-goals

- `LeverageEnabled` stays false.
- `broker_smoke` still requires an explicit API body. The Run button does not send `confirm` for it.
- Holds and Briefs pages (M10-T07).
- Real money.

## Files

- `backend/infrastructure/params/production.json`: `findingalpha:TradingEnabled` is `"true"`.
- `apps/admin_web/src/hooks/useSystemStatus.ts` and `SystemPage.tsx`: a Run of `broker_setup` posts `{ "confirm": true }`.
- `apps/admin_web/src/pages/SystemPage.test.tsx`: that POST.
- Runbook: paper trading is on; how to open the book and what happens next.

## Invariants this change preserves

- `BrokerMode` stays `paper`.
- Email still needs both the parameter and the System setting. Trading is the same.
- A hold still executes at 09:45 New York on the next session. `execute_holds` is the only sender besides `tick` continuation.

## Done when

- Params file has Trading true and Leverage false.
- Admin unit test: Run `broker_setup` sends `confirm: true`; Run `ingest_daily` still sends no body.
- `npm run test:unit` in `apps/admin_web`.

## Rollback

Set `TradingEnabled` false and deploy, or turn the System setting off. Pending holds expire.
