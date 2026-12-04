# Research: Alpaca paper account

**Status**: Live flags recorded 4 Dec 2026. The documentation is read. The two live calls succeeded.
**Zone**: green

## Decision

Use `https://paper-api.alpaca.markets` only. The Trading API documents a live host at `https://api.alpaca.markets`. This system does not call it.

Authentication is two headers, `APCA-API-KEY-ID` and `APCA-API-SECRET-KEY`. The key id and secret live in the secret `findingalpha/alpaca-paper` as `key_id` and `secret_key`. This role still cannot read that secret. The owner ran `GET /v2/account` and `GET /v2/clock` against the paper host on 4 Dec 2026 and sent only the flags below. No balance, account id, or account number is in this memo.

## Live paper flags

Captured 4 Dec 2026, 4:32 PM Hong Kong (16:32 HKT). The clock timestamp is 4 Dec 2026, 4:30:56 PM Hong Kong.

Account, paper host:

| Field | Value |
| --- | --- |
| `status` | `ACTIVE` |
| `currency` | `USD` |
| `multiplier` | `"4"` |
| `shorting_enabled` | `true` |
| `pattern_day_trader` | null |
| `trading_blocked` | `false` |
| `account_blocked` | `false` |
| `crypto_status` | `ACTIVE` |

Clock, `GET /v2/clock` (legacy path, it answered):

| Field | Value | Hong Kong |
| --- | --- | --- |
| `is_open` | `false` | US cash session closed. 3:30 AM Eastern is before the open. |
| `timestamp` | `2026-12-04T03:30:56.599376837-05:00` | 4 Dec 2026, 4:30:56 PM Hong Kong |
| `next_open` | `2026-12-04T09:30:00-05:00` | 4 Dec 2026, 10:30 PM Hong Kong |
| `next_close` | `2026-12-04T16:00:00-05:00` | 5 Dec 2026, 5:00 AM Hong Kong |

`status` is `ACTIVE`, not `PAPER_ONLY`. Trading is not blocked. `multiplier` `"4"` is 4x intraday buying power until `broker_setup` sets it to `"1"` when `LeverageEnabled` is off. `shorting_enabled` is true until that job sets `no_shorting` true. `pattern_day_trader` is null, which matches the Intraday Margin Rule page: the PDT designation is gone. `crypto_status` `ACTIVE` does not change the plan: this system does not send crypto orders. Do not PATCH the account until `broker_setup`.

## Account

`GET /v2/account`. Money fields are decimal strings. The schema requires `id` and `status`. The documented fields this adapter needs are:

| Field | Meaning |
| --- | --- |
| `status` | `ACTIVE` is the trading state. Other values include `PAPER_ONLY`, `ACCOUNT_UPDATED`, and `LIMITED`. |
| `currency` | `USD`. |
| `cash` | Cash balance. |
| `equity` | `cash + long_market_value + short_market_value`. |
| `last_equity` | Equity at 16:00 ET the previous trading day. |
| `long_market_value`, `short_market_value` | Mark-to-market of long and short positions. |
| `multiplier` | `"1"`, `"2"`, or `"4"`, or another decimal Alpaca has set. |
| `buying_power` | The figure the adapter uses. Do not recompute it. See below. |
| `regt_buying_power` | Excess equity times the multiplier. |
| `non_marginable_buying_power` | Cash buying power for names that are not marginable. |
| `initial_margin`, `maintenance_margin` | Current Reg T initial and maintenance requirements. |
| `shorting_enabled` | Whether the account may short. |
| `trading_blocked`, `account_blocked`, `transfers_blocked`, `trade_suspended_by_user` | Blocks. |
| `accrued_fees`, `pending_reg_taf_fees` | Fees the broker is holding. |

Source: [Get Account](https://docs.alpaca.markets/reference/getaccount-1), read 4 Dec 2026.

## Clock

`GET /v2/clock` is the operation the spec names `LegacyClock`. The response is `timestamp`, `is_open`, `next_open`, `next_close`.

`GET /v3/clock` is the current multi-market clock. Query `markets=XNYS`. The response is `{ "clocks": [ ... ] }`. Each clock has `market` (`acronym`, `name`, `timezone`), `timestamp`, `is_market_day`, `next_market_open`, `next_market_close`, `phase` (`closed`, `overnight`, `pre`, `core`, `lunch`, `post`), and `phase_until`. Phase `core` is the US cash session.

`clock()` calls `/v2/clock` first. If that path is not found, it calls `/v3/clock?markets=XNYS` and treats phase `core` as open.

Sources: [Get US Market Clock](https://docs.alpaca.markets/us/reference/legacyclock), [Get Market Clock](https://docs.alpaca.markets/us/reference/clock-1), read 4 Dec 2026.

## Positions

`GET /v2/positions` returns an array. A closed position is absent. The schema requires `asset_id`, `symbol`, `exchange`, `asset_class`, `avg_entry_price`, `qty`, `side` (`long` or `short`), `market_value`, `cost_basis`, `current_price`, `lastday_price`, `unrealized_pl`, `unrealized_plpc`, `unrealized_intraday_pl`, `unrealized_intraday_plpc`, `change_today`, and `asset_marginable`. `qty_available` is documented and is not required. The adapter treats a missing `qty_available` as unknown, and does not invent it from `qty`. Quantities and prices are strings. `asset_class` for a US share is `us_equity`.

Source: [All Open Positions](https://docs.alpaca.markets/us/reference/getallopenpositions), read 4 Dec 2026.

## Orders

`POST /v2/orders` places an order. For the one-share smoke and later equity orders the body this system will send is `symbol`, whole `qty`, `side` (`buy` or `sell`), `type` `market`, `time_in_force` `day`, and `client_order_id` (at most 128 characters). The API also accepts `notional` instead of `qty`, limit and stop prices, and other time-in-force values. Equity time in force includes `day`, `gtc`, `opg`, `cls`, `ioc`, and `fok`. This system does not send those.

`GET /v2/orders` lists orders. Query `status` (`open`, `closed`, or `all`; default `open`), `limit` (default 50, max 500), `after`, `until`, `direction` (`asc` or `desc`), `nested`, `symbols`, `side`, `asset_class`, `before_order_id`, and `after_order_id`.

`GET /v2/orders:by_client_order_id?client_order_id=` returns one order. The published success response is 200 and the order object. The reference does not document the response when the id is unknown.

An order object carries `id`, `client_order_id`, `symbol`, `asset_class`, `asset_id`, `qty`, `filled_qty`, `filled_avg_price`, `type`, `side`, `time_in_force`, `status`, `created_at`, `submitted_at`, `filled_at`, `canceled_at`, `expired_at`, and `failed_at`. Status values include `new`, `partially_filled`, `filled`, `done_for_day`, `canceled`, `expired`, `replaced`, `pending_new`, `accepted`, `accepted_for_bidding`, and `rejected`.

Sources: [Create an Order](https://docs.alpaca.markets/us/reference/postorder), [Get All Orders](https://docs.alpaca.markets/us/reference/getallorders-1), [Get Order by Client Order ID](https://docs.alpaca.markets/us/reference/getorderbyclientorderid), read 4 Dec 2026.

## How a paper order fills

A paper order is not sent to an exchange. It fills when it is marketable against the national best bid and offer. The size of that quote is not checked, so an order larger than the displayed size can fill. When a fill is allowed, about 10% of the time the fill is a random partial, and the remainder is considered again if it is still marketable. One order can therefore become several `FILL` activities. The ledger books one row per fill activity and is idempotent on the activity id, not on the order id.

Paper does not apply market impact, information leakage, latency slippage, queue position, or price improvement. A paper fill price is the quote, not a forecast of a live fill.

Source: [Paper Trading](https://docs.alpaca.markets/us/docs/paper-trading), read 4 Dec 2026.

## Activities

`GET /v2/account/activities`. Query `activity_types` or `category` (`trade_activity` or `non_trade_activity`, not both), `order_id`, `date`, `after`, `until`, `direction`, `page_size` (1 to 100), and `page_token`. `page_token` is the id of the last row of the previous page. The `date`, `after`, and `until` filters use `created_at`, not the settlement date.

A fill has `activity_type` `FILL`. A dividend is `DIV` (cash dividend sub-type `CDIV`). Foreign tax withheld on a dividend is `DIVNRA` or `DIVFT`. Dividend withholding is `DIVWH`. A fee in dollars is `FEE`. Margin or credit interest is `INT`. The docs say a new clearing code can appear without an API change, so the ledger should keep an unknown type instead of dropping the row.

Source: [Retrieve Account Activities](https://docs.alpaca.markets/us/reference/getaccountactivities-2), read 4 Dec 2026.

## Same-day sale proceeds

The account schema still prints three buying-power formulas:

- `multiplier` `"1"`: `buying_power` equals `cash`. Equity under $2,000 is held at 1x and cannot short.
- `"2"`: `max(equity - initial_margin, 0) * 2`. Overnight buying power on a Reg T account is 2x. This is the default once equity is at least $2,000.
- `"4"`: `(last_equity - last maintenance margin) * 4`, described there as day-trade buying power. Overnight stays 2x.

That `"4"` formula is fixed from the previous close. [The Intraday Margin Rule](https://docs.alpaca.markets/us/docs/the-intraday-margin-rule), read the same day, says the pattern-day-trader designation and the $25,000 day-trade minimum are gone, and that buying power now updates in real time and includes intraday profit and loss. Realized and unrealized intraday results increase margin availability immediately. The adapter reads `buying_power` and `multiplier` from the account. It does not recompute the published `"4"` formula.

A sale therefore increases the buying power the account reports on the same day, at whichever multiplier the account has. M10 still sends the buys only after the sells in the batch have filled. That is an ordering choice.

An Alpaca staff reply on 31 Jan 2026 says the same about sale proceeds, including on an account under $2,000 ([forum thread](https://forum.alpaca.markets/t/re-using-margin-multiple-times-per-day/18385)). That reply still describes the old limit of three day trades in five days. The Intraday Margin Rule page says that limit is gone. The reply is not the authority for the current rule.

Sources: [Get Account](https://docs.alpaca.markets/reference/getaccount-1), [Margin and Short Selling](https://docs.alpaca.markets/us/docs/margin-and-short-selling), [The Intraday Margin Rule](https://docs.alpaca.markets/us/docs/the-intraday-margin-rule), read 4 Dec 2026.

## What paper simulates

The paper page says the paper account does not simulate dividends and does not account for regulatory fees, market impact, information leakage, latency slippage, queue position, or price improvement. Borrow fees are marked unavailable on paper. Margin trading and short selling are available on paper. The page does not say that paper posts margin interest.

The activity types `DIV`, `FEE`, and `INT` exist on the API because the same API serves live accounts. A paper account that does not simulate dividends will not emit `DIV`. Until `GET /v2/account/activities` on this paper account shows an `INT` or `FEE` row, T07 books dividends, dividend withholding, margin interest, and running fees as synthetic. Withholding stays synthetic even if a later paper account starts paying dividends, because the withholding rate is the register's, not the broker's.

Source: [Paper Trading](https://docs.alpaca.markets/us/docs/paper-trading), read 4 Dec 2026.

## Account configuration

`GET /v2/account/configurations` and `PATCH` the same path. The fields are:

| Field | Values |
| --- | --- |
| `no_shorting` | `true` makes the account long-only. |
| `max_margin_multiplier` | Public requests accept `"1"`, `"2"`, or `"4"`. A response may show another decimal Alpaca set. |
| `fractional_trading` | Boolean. |
| `suspend_trade` | `true` blocks new orders. |
| `disable_overnight_trading` | Boolean. |
| `trade_confirm_email` | `all` or `none`. |
| `max_options_trading_level` | 0 to 3. |
| `ptp_no_exception_entry` | Boolean. Default false. |

The plan sets `no_shorting` to true. When `LeverageEnabled` is off, `configure()` sets `max_margin_multiplier` to `"1"`, the lowest value the API accepts. This memo does not change the live configuration. The PATCH waits for `broker_setup`.

Source: [Get Account Configurations](https://docs.alpaca.markets/us/reference/getaccountconfig-1), read 4 Dec 2026.

## A repeated client order id

`client_order_id` is optional on submit and must be unique when sent. The Trading CLI says the Trading API rejects a second submit with the same id. It does not publish the HTTP status or body of that rejection. The recovery is `GET /v2/orders:by_client_order_id`, whose published success response is 200 and the existing order. The reference does not say what that GET returns when the id is unknown, so the adapter records the status it actually receives and does not assume a body. The adapter does not submit a second order after a duplicate rejection. This memo does not place an order to learn the status.

Source: [Alpaca CLI](https://docs.alpaca.markets/us/docs/alpacas-cli), read 4 Dec 2026.

## Margin rate for the register

The brokerage fee schedule revised 17 Nov 2026 states a default margin lending rate of 6.50% and an Alpaca Elite 100k rate of 5.00%. Both can change. The margin guide gives the daily charge as:

`settlement_date_debit_balance * rate / 360`

with `rate` 0.0650 or 0.0500. A position opened and closed the same day, leaving no settlement-date debit, is not charged. A debit held on Friday is charged for Friday, Saturday, and Sunday. The credit disclosure adds the charge to the next day's debit, so unpaid interest compounds, and says the rate is a spread over the top of the federal funds target range. The fee schedule is the number to store.

For the provisional register, `marginRateAnnual` is 0.065. That is the non-elite schedule rate on 17 Nov 2026. It is not `owner_accepted` until the owner accepts that citation.

T07 does not use trade-date cash. `book_interest` runs for every calendar day, including Saturday, Sunday, and market holidays. The base is the settlement-date debit. The charge is that debit times `marginRateAnnual / 360`. Unpaid interest remains in the next day's debit. Booking only on a trading-day reconcile would drop the weekend days and understate the charge. The reconcile books interest for each calendar day since the previous run.

Sources: [Alpaca Securities Brokerage Fee Schedule](https://files.alpaca.markets/disclosures/library/BrokFeeSched.pdf), revised 17 Nov 2026; [Margin and Short Selling](https://docs.alpaca.markets/us/docs/margin-and-short-selling); [Margin Disclosure](https://files.alpaca.markets/disclosures/library/MarginDiscStmt.pdf). Read 4 Dec 2026.

## Market data for these keys

A paper-only account is entitled to IEX data only. This account's `status` is `ACTIVE`, not `PAPER_ONLY`, so it is not that restricted class. The data client in `backend/lambda/engine/alpaca_data.py` still requests the SIP feed (`feed=sip` on `https://data.alpaca.markets`) with the same paper secret. Whether this key is allowed SIP is still unknown: no bars call was made. This memo does not change the feed.

Source: [Paper Trading](https://docs.alpaca.markets/us/docs/paper-trading), read 4 Dec 2026.

## Replacing the paper account

The paper page's reset section says the dashboard now creates and deletes paper accounts. It does not reset one in place. A new account has a new balance and needs new API keys, so `findingalpha/alpaca-paper` changes and the ledger opens again. An older sentence on the same page still says the balance can be changed by a reset. The procedure this plan follows is the reset section: create, delete, new keys. Stop and ask before doing that. The old ledger rows stay.

Source: [Paper Trading](https://docs.alpaca.markets/us/docs/paper-trading), section "Reset Your Paper Trading Account", read 4 Dec 2026.

## What this does not decide

The live reads are done. O10 is the owner's paper account and the secret. This memo does not set `no_shorting`, change the multiplier, change the data feed, place an order, or write `limits.py`. Those wait for `broker_setup` and a separate yes for the red files.
