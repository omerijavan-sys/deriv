# V4-C on Deriv: backtest research (no live trading)

Separate research area. It does not touch, import, or change the live BTC V4-C bot.

## Files
- `fetch_candles.py`: pulls 1h candles from Deriv's public WebSocket API (`ticks_history`, no token).
- `v4c_backtest.py`: V4-C rules engine with a cost-sensitivity grid and a summary table per market.
- `test_mechanics.py`: checks the stop, trailing stop, cost, and stake-cap mechanics on hand-built bars.
- `gbm_model_check.py`: model test (not market data). Runs V4-C on simulated zero-drift paths with 75% annual volatility, the process Deriv describes for Volatility 75.
- `run_all.sh`: one command that fetches data, runs the tests, and prints both tables.

## Rules as coded
Long only. Entry needs close > EMA200(1h). RSI(14) must first go below 35, then cross above 40. The signal fires at bar close and fills at the next bar's open.
Stop loss is -2%. The trailing stop turns on at +3.5% and then sits 1% below the highest high. After a losing exit there is a 4h cooldown.
Assumptions not in the spec: RSI period 14 (Wilder smoothing). A new RSI<35 is needed for each trade. Stops are checked against bar lows using the stop level known at the bar's open. A gap through the stop fills at the open. The position is unlevered (notional = stake).

## Costs
I could not verify Deriv's current spreads or commissions offline, so results are shown for 0 / 0.05 / 0.1 / 0.2 / 0.4 % round trip.
Deriv Multipliers charge commission on the leveraged notional. MT5 synthetics charge a spread. Check the real figure in the contract specs before trusting any row.

## Status
- Deriv data could not be fetched from the cloud session: its proxy does not support WebSocket upgrades. Run `./run_all.sh` locally.
- Model test (300 simulated years, R_75-like): V4-C averages about 38 trades a year with a 36.5% win rate.
  Expectancy is +0.04% ± 0.03% of stake per trade at zero cost, which is zero within error, and negative at 0.1% cost.
  Annual return from luck alone ranges about -7.5% to +8.6% (5th to 95th percentile).
  So a single real year of R_75 that shows a profit within that range is not evidence of an edge.

## Gold results (Yahoo GC=F futures as a proxy for Deriv XAUUSD spot)
Run with `python3 fetch_yahoo.py ...` (see `gold_run.py` for windows), then `python3 gold_run.py`.
$10 balance, 25% stake, unlevered. Costs are round trip on notional.

| window | trades | win % | ret 0% | ret 0.05% | ret 0.10% | max DD % | worst loss (% stake) | buy&hold % |
|---|---|---|---|---|---|---|---|---|
| 1h last 365d (2025-12-17..2026-12-17) | 14 | 43 | +1.48 | +1.31 | +1.13 | 2.86 | -2.00 | -14.7 |
| 1h 2024-12-17..2025-12-17 | 26 | 54 | +5.60 | +5.26 | +4.92 | 3.56 | -2.00 | +62.5 |
| 1h 2024-08..2024-12 (earliest hourly) | 10 | 40 | -0.15 | -0.27 | -0.40 | 1.66 | -2.00 | +6.8 |
| 1d 2023-2024 bull (daily approximation) | 4 | 75 | +3.19 | +3.14 | +3.08 | 0.86 | -2.00 | +44.2 |

Multiplier check, $3.80 balance, stake min(25%, $1), last 365d at 0.1% cost:
x1 +1.1%, x10 +9.9% (DD 25%), x50 +24.6% (DD 71%), x100 +348% (DD 49%, 17 trades), x200 -66%.
The swings across multipliers point to noise in a small sample, not a stable edge.
