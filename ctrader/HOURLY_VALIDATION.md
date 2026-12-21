# Hourly FX experiment · December 21, 2026

**Reject for deployment.** The adaptive rules lost money before modeled costs.
Neither the demo bot nor its presets use these rules.

## Method

Run `python -m scripts.fx_validation` in the project environment. Raw Yahoo Finance
hourly snapshots are in data/raw/yahoo. The optional --download flag fetches
missing snapshots from the rolling two-year endpoint. Later downloads will
differ. Keep the originals and the SHA-256 hashes in data/processed/fx_validation/run.txt.
The summary CSV and individual trade ledgers sit beside it.

Each pair starts independently with $10,000 on February 1 in 2025 and 2026
and ends December 18. Previous bars warm up the indicators. 2025 is the
initial comparison. 2026 is the later check and NZDUSD the cross-pair check.
The rules were fixed before inspecting results, with all splits computed in
one batch. GBPUSD history had been studied previously. These correlated
USD pairs do not constitute independent replications. No forward results.

- Control enters on a completed H1 close crossing the 50 EMA in either
  direction. Enter next open between 07:00 and 16:00 UTC on weekdays,
  skipping gaps. Stop distance is twice 14-bar simple ATR, minimum 8 pips.
  Target is twice the initial risk distance (2R).
- Filters require 50 and 200 EMA alignment, a matching 12-hour-bar slope of
  the 200 EMA, and ATR between 75% and 150% of its 100-bar mean.
- Adaptive adds a 1.5R target and tightens the stop to two ATR from the
  previous close when that close is at least 1R in profit. Exit after 24 bars
  or Friday at 20:00 UTC. Stop takes priority if both levels occur in one bar.
- Size at 0.25% of equity, rounded down in 1,000-unit steps. One position
  per account, 1% daily realized-loss entry block in Python. A gap or costs
  can exceed planned risk. No shared account or combined exposure control.
- Model 5 pips round trip including spread and slippage, USD 30 per million
  each side based on entry value, plus 0.5 pip per calendar night. Stress uses
  8 pips. Costs are assumptions. Yahoo bars lack executable bid/ask quotes.
  Null bars are dropped, so missing hours can hide fills. Drawdown uses
  closed balances only. Gross results use the same cost-aware sizing.

## February 1 through December 18, 2026

| Rules | Trades | Win rate | Net USD | PF | Costs USD |
| --- | ---: | ---: | ---: | ---: | ---: |
| Control | 503 | 38.0% | −1,992.76 | 0.68 | 2,840.91 |
| Filters | 250 | 33.2% | −1,498.11 | 0.56 | 1,385.24 |
| Adaptive | 251 | 34.3% | −1,803.11 | 0.46 | 1,389.36 |
| Adaptive stress | 251 | 32.7% | −2,224.44 | 0.34 | 1,850.24 |

Adaptive average win $18.13, average loss $20.38. All four pairs lost
in 2025 as well. See summary.csv for every pair, split, cost and drawdown.
The filters-only comparison was diagnostic after inspecting the adaptive
result. Do not tune on these same periods and claim fresh validation.

## cTrader

HourlyTrendExperiment.cs is a standalone C# tester-only implementation.
Use USD, H1, GBPUSD/EURUSD/AUDUSD/NZDUSD, one symbol per test, server ticks,
manual USD 30 per million and $10,000. Adaptive on tests the full candidate,
off tests control. The C# implementation uses actual spread with a one-pip
entry cap, a two-pip market range, platform indicators, equity-based daily
block and broker fills. It can skip a re-entry on a timed exit bar. Python
does not reproduce these platform details. Compiled against the local API,
not run in cTrader. No changes to running instances.

## Research context

[Moskowitz, Ooi and Pedersen](https://doi.org/10.1016/j.jfineco.2011.11.003)
studied momentum in futures at longer horizons. This hourly strategy is an
experiment and its parameters are not findings of that paper. Example
[Yahoo Finance GBPUSD data endpoint](https://query1.finance.yahoo.com/v8/finance/chart/GBPUSD=X?range=2y&interval=1h).
