# Research: Alpaca paper account

**Status**: Draft on 4 Dec 2026. The documentation is read. The two live calls are not.
**Zone**: green

## Decision

Use `https://paper-api.alpaca.markets` only. The Trading API documents a live host at `https://api.alpaca.markets`. This system does not call it.

Authentication is two headers, `APCA-API-KEY-ID` and `APCA-API-SECRET-KEY`. The key id and secret live in the secret `findingalpha/alpaca-paper` as `key_id` and `secret_key`. This role received `AccessDeniedException` from Secrets Manager for that name in `ap-southeast-1`, `us-east-1`, and `us-east-2`, on both `GetSecretValue` and `DescribeSecret`. No request was sent to Alpaca. No balance, account id, or account number is in this memo.

`GET /v2/account` and `GET /v2/clock` still have to be run once the secret can be read. Until those responses are seen, the field lists below are the published schemas, not a capture of this account.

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
| `buying_power` | See the multiplier section. |
| `regt_buying_power` | Excess equity times the multiplier. |
| `non_marginable_buying_power` | Cash buying power for names that are not marginable. |
| `initial_margin`, `maintenance_margin` | Current Reg T initial and maintenance requirements. |
| `shorting_enabled` | Whether the account may short. |
| `trading_blocked`, `account_blocked`, `transfers_blocked`, `trade_suspended_by_user` | Blocks. |
| `accrued_fees`, `pending_reg_taf_fees` | Fees the broker is holding. |

Source: [Get Account](https://docs.alpaca.markets/reference/getaccount-1), read 4 Dec 2026.

## Clock

`GET /v2/clock` is the US clock the plan names. The response is `timestamp`, `is_open`, `next_open`, `next_close`.

`GET /v3/clock` is the newer multi-market clock. Query `markets` (for example `XNYS`) and optional `time`. The response is `{ "clocks": [ ... ] }`. Each clock has `market` (`acronym`, `name`, `timezone`), `timestamp`, `is_market_day`, `next_market_open`, `next_market_close`, `phase` (`closed`, `overnight`, `pre`, `core`, `lunch`, `post`), and `phase_until`.

The first adapter should call `/v2/clock`. It answers "is the US cash session open" without choosing a market code.

Sources: [Get US Market Clock](https://docs.alpaca.markets/us/reference/legacyclock), [Get Market Clock](https://docs.alpaca.markets/us/reference/clock-1), read 4 Dec 2026.

## Positions

`GET /v2/positions` returns an array. A closed position is absent. Required fields include `asset_id`, `symbol`, `exchange`, `asset_class`, `avg_entry_price`, `qty`, `qty_available`, `side` (`long` or `short`), `market_value`, `cost_basis`, `current_price`, `lastday_price`, `unrealized_pl`, `unrealized_plpc`, `unrealized_intraday_pl`, `unrealized_intraday_plpc`, `change_today`, and `asset_marginable`. Quantities and prices are strings. `asset_class` for a US share is `us_equity`.

Source: [All Open Positions](https://docs.alpaca.markets/us/reference/getallopenpositions), read 4 Dec 2026.

## Orders

`POST /v2/orders` places an order. For the one-share smoke and later equity orders the body this system will send is `symbol`, whole `qty`, `side` (`buy` or `sell`), `type` `market`, `time_in_force` `day`, and `client_order_id` (at most 128 characters). The API also accepts `notional` instead of `qty`, limit and stop prices, and other time-in-force values. Equity time in force includes `day`, `gtc`, `opg`, `cls`, `ioc`, and `fok`. This system does not send those.

`GET /v2/orders` lists orders. Query `status` (`open`, `closed`, or `all`; default `open`), `limit` (default 50, max 500), `after`, `until`, `direction` (`asc` or `desc`), `nested`, `symbols`, `side`, `asset_class`, `before_order_id`, and `after_order_id`.

`GET /v2/orders:by_client_order_id?client_order_id=` returns one order. The published success response is 200 and the order object.

An order object carries `id`, `client_order_id`, `symbol`, `asset_class`, `asset_id`, `qty`, `filled_qty`, `filled_avg_price`, `type`, `side`, `time_in_force`, `status`, `created_at`, `submitted_at`, `filled_at`, `canceled_at`, `expired_at`, and `failed_at`. Status values include `new`, `partially_filled`, `filled`, `done_for_day`, `canceled`, `expired`, `replaced`, `pending_new`, `accepted`, `accepted_for_bidding`, and `rejected`.

Sources: [Create an Order](https://docs.alpaca.markets/us/reference/postorder), [Get All Orders](https://docs.alpaca.markets/us/reference/getallorders-1), [Get Order by Client Order ID](https://docs.alpaca.markets/us/reference/getorderbyclientorderid), read 4 Dec 2026.

## Activities

`GET /v2/account/activities`. Query `activity_types` or `category` (`trade_activity` or `non_trade_activity`, not both), `order_id`, `date`, `after`, `until`, `direction`, `page_size` (1 to 100), and `page_token`. `page_token` is the id of the last row of the previous page.

A fill has `activity_type` `FILL`. A dividend is `DIV` (cash dividend sub-type `CDIV`). Foreign tax withheld on a dividend is `DIVNRA` or `DIVFT`. Dividend withholding is `DIVWH`. A fee in dollars is `FEE`. Margin or credit interest is `INT`. The docs say a new clearing code can appear without an API change, so the ledger should keep an unknown type instead of dropping the row.

Source: [Retrieve Account Activities](https://docs.alpaca.markets/us/reference/getaccountactivities-2), read 4 Dec 2026.

## Same-day sale proceeds

Buying power depends on `multiplier`:

- `1`: `buying_power` equals `cash`. This is a limited-margin account. Equity under $2,000 is held at 1x and cannot short.
- `2`: `max(equity - initial_margin, 0) * 2`. This is the Reg T default once equity is at least $2,000. Overnight buying power is 2x.
- `4`: intraday buying power is `(last_equity - last maintenance margin) * 4`. Overnight stays 2x Reg T.

Alpaca staff wrote on 31 Jan 2026 that every account, including one under $2,000, can use the proceeds of a sale immediately. Cash and equity are recalculated in real time. There is no wait for T+1 settlement before that cash can buy again. A sale therefore increases buying power the same day at 1x, 2x, and 4x. M10 still sends the buys only after the sells in the batch have filled. That is an ordering choice. It is not required to make the cash usable.

Sources: [Margin and Short Selling](https://docs.alpaca.markets/us/docs/margin-and-short-selling), [Trading Account](https://docs.alpaca.markets/us/docs/account-plans), and the Alpaca forum reply of 31 Jan 2026, read 4 Dec 2026.

## What paper simulates

The paper page says the paper account does not simulate dividends and does not account for regulatory fees. Borrow fees are marked unavailable on paper. Margin trading and short selling are available on paper. The page does not say that paper posts margin interest.

The activity types `DIV`, `FEE`, and `INT` exist on the API because the same API serves live accounts. A paper account that does not simulate dividends will not emit `DIV`. Until `GET /v2/account/activities` on this paper account shows an `INT` or `FEE` row, T07 books dividends, dividend withholding, margin interest, and running fees as synthetic. Withholding stays synthetic even if a later paper account starts paying dividends, because the withholding rate is the register's, not the broker's.

Source: [Paper Trading](https://docs.alpaca.markets/us/docs/paper-trading), read 4 Dec 2026. The page says it was updated 5 months before that read.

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

`client_order_id` is optional on submit and must be unique when sent. The Trading CLI documents that the Trading API rejects a second submit with the same id. It does not publish the HTTP body of that rejection. The recovery is `GET /v2/orders:by_client_order_id`, which returns the existing order. The adapter treats a rejected duplicate as "fetch the existing order" and does not submit a second one. A missing id returns no order. The exact reject status is still to be recorded from a paper call. This memo does not place an order to find it.

Source: [Alpaca CLI](https://docs.alpaca.markets/us/docs/alpacas-cli), read 4 Dec 2026.

## Margin rate for the register

The brokerage fee schedule revised 17 Nov 2026 states a default margin lending rate of 6.50% and an Alpaca Elite 100k rate of 5.00%. Both are charged on the daily debit at an annualized rate that can change. The margin guide gives the daily charge as:

`settlement_date_debit_balance * rate / 360`

with `rate` 0.0650 or 0.0500. A position opened and closed the same day does not accrue interest. A debit held over a Friday is charged for Friday, Saturday, and Sunday. The credit disclosure says the charge is added to the next day's debit, so unpaid interest compounds, and that the rate is a spread over the top of the federal funds target range. The fee schedule is the number to store. The disclosure says to read that schedule when the rate changes.

For the provisional register, `marginRateAnnual` is 0.065. That is the non-elite schedule rate on 17 Nov 2026. It is not `owner_accepted` until the citation is the fee schedule and the owner has accepted it. T07's daily charge matches the guide when the borrowed amount includes unpaid interest already in the debit.

Sources: [Alpaca Securities Brokerage Fee Schedule](https://files.alpaca.markets/disclosures/library/BrokFeeSched.pdf), revised 17 Nov 2026; [Margin and Short Selling](https://docs.alpaca.markets/us/docs/margin-and-short-selling); [Margin Disclosure](https://files.alpaca.markets/disclosures/library/MarginDiscStmt.pdf). Read 4 Dec 2026.

## What this does not decide

The two live reads are still outstanding. O10 is the owner's paper account and the secret. This memo does not mark M09-T01 done. It does not set `no_shorting`, place an order, or write `limits.py`.
