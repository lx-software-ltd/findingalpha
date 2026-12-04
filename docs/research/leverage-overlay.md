# Leverage overlay

The rule is in `backend/lambda/engine/leverage.py`. It was not replayed on the stored backtest equity curve in this change. The curve is `backtests/2b3c0e5e2964a2fb/equity.json`. Until that replay is run, there is no return figure to report, and none is invented here.

## What the rule does

- A history shorter than 200 closes, or a missing market, keeps the level at 1.0.
- A step down, or the switch off, returns 1.0.
- A step up on a rebalance day moves one notch only: 1.0 to 1.25, then 1.25 to 1.5.
- No call returns a level above 1.5, even if the register names a higher cap.

## Margin call

At 1.5 times gross exposure and a 30 percent maintenance requirement, equity is used up when positions fall by `f` in `1 - 1.5f = 0.45(1 - f)`. That is `f = 0.55 / 1.05`, about 52 percent. The same figure is `leverage.margin_call_fall(1.5, 0.30)`.

## What this does not decide

The portfolio, leverage, and execution blocks in the register are provisional. This memo does not ask the owner to keep leverage, and it does not turn `LeverageEnabled` on.
