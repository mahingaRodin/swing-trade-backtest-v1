# Small-account swing momentum

**CONTINUE_RESEARCH.** The $150 simulation did not justify deployment. The connected Fusion Markets demo displayed $10,000. No orders were placed and no bot parameters were changed. All five symbol specifications were inspected through the demo Symbol info panel. These are simulated entries subject to unverified historical spreads, rounding, execution and future contract changes.

## Minimum-size tests

The demo showed a minimum 0.01 lot and maximum 100 lots, zero commission, zero minimum protective distances and 1:10 leverage for these five CFDs. Use exactly 0.01 lot, never round up, and reject over-budget trades. Step beyond the minimum is unverified. Scenarios in basis points use rounded-up snapshots of bid/ask width relative to price. Individual markets have independent $150 accounts in this table. The combined portfolio uses only one account and one open position.

| CFD | Underlying at minimum | Tick | Spread scenario in bp | 48h trades Jan 2025–Nov 2026 | Mean five months | Latest Jul–Nov 2026 |
|---|---:|---:|---:|---:|---:|---:|
| ETHUSD | 0.01 ETH | 0.01 | 27 | 14 | $150.93 | $148.76 |
| LTCUSD | 0.01 LTC | 0.01 | 80 | 36 | $149.90 | $149.90 |
| BCHUSD | 0.01 BCH | 0.01 | 80 | 29 | $150.09 | $149.61 |
| XLMUSD | 100 XLM | 0.00001 | 35 | 3 | $149.78 | $150.73 |
| BTCUSD | 0.01 BTC | 0.01 | 4 | 0 | $150.00 | $150.00 |
| Combined | | | | 61 | $149.94 | $149.10 |

ETHUSD alone ended at $153.17 after 23 months, PF 2.15 and 50% wins. Largest win $1.68, largest loss $0.67. Only 14 closed trades, too few for the rolling 15 objective. Six ETH trades in the latest reset window, two winners. With double costs, only seven trades survived in 23 months. The apparently better PF is sensitive to the admission filter. The ETH median window ended flat. XLM's favorable latest window is based on a sparse sample. BTC's flat line represents inactivity.

## Shared portfolio

19 overlapping windows start monthly from January 2025 through July 2026. Each resets to $150. Do not compound their returns. The most recent reset period is July 1 through November 30, 2026. The longer test uses a separate continuous account.

| Variant | Latest trades | Latest end | Mean end | Median end | Positive windows | Continuous end |
|---|---:|---:|---:|---:|---:|---:|
| V2 baseline | 20 | $148.81 | $149.46 | $149.56 | 1/19 | $147.19 |
| Selected daily exit | 17 | $149.00 | $149.61 | $149.59 | 3/19 | $148.20 |
| Baseline up to 48h | 18 | $147.70 | $149.43 | $149.51 | 1/19 | $146.82 |
| Selected up to 48h | 14 | $149.10 | $149.94 | $149.94 | 8/19 | $148.71 |

The selected 48h windows ranged from $148.49 to $152.29. Latest win rate was 2/14, PF 0.50, estimated drawdown 1.04%. Across 23 months it won 13/61 with PF 0.74. Its continuous balance finished at $148.78 with 1.5x costs and $149.32 with 2x, as higher costs rejected more entries. No evidence of a robust profitable portfolio.

## Method and limits

Downloaded 295 [Binance public data](https://github.com/binance/binance-public-data) monthly spot 15-minute archives. USDT spot is a proxy for USD CFD movements. Each asset has 172,315 bars, five missing intervals, January 2022 through November 2026. Parsed UTC microseconds starting 2025, milliseconds earlier. No interpolation. Require complete setup and confirmation coverage and stop on incomplete exit paths. Higher indicators can still incorporate sparse bars. Weekends contribute to indicators, entries weekdays only. No broker-tick replay, actual fill, historical swap curve, historical spread series or synchronized CFD basis. P&L uses fractional cents, so broker rounding matters for small trades.

2022–24 development compared four settings. V2 EMA20/50/200 H4 directional pullbacks with D1 bias, H1 confirmation and no extreme or uncertain regime. Daily exit original 1.5 ATR stop, 2x distance target. Trend adds regime filter. Shorter uses 1 ATR and 1.5x. Runner uses 2 ATR and 3x. Maximize the lower normal/double-cost final balance less $150 times worse drawdown, requiring 30 trades under both costs. Runner scored highest, still lost money in development. Only baseline and selected rule compared on 2025–November 2026. Extending holds to 48 hours was an exploratory follow-up after reviewing short holds, so that comparison and market selection need fresh data.

Enter at the next open after confirmation, 06:00–18:00 UTC, half spread and 2 bp adverse slip each side rounded outward. Stop first if both barriers touch. Exit by 20:00 UTC for daily, or after 48 hours capped at Friday or month-end 20:00 UTC. Estimate financing at 22:00 UTC on entry notional using 15% annual long, 15% short except ETH 10% and BTC 7.5%. Reserve full possible nights. No Friday rollover. Spread, slippage and financing scaled together. Reject costs over 35% of initial price distance before financing. One position across correlated assets, ties alphabetically. Risk budget 0.5%, halved after two losses, 24-hour pause after three. Use V2 conservative excursion drawdown and closed-trade day/week budgets. Intratrade daily resets are approximate. No event filter. Stop gaps may exceed planned loss.

## Reproduce

From repository root with the V2 environment run

    python -m scripts.fetch_small
    python -m scripts.small_momentum
    python -m pytest -q

Run data/processed/small/20261222T133339 includes input hashes, training scores, continuous results, all reset windows, trade and rejection journals. In the journals units means number of minimum orders and quantity is the underlying size. For the 48h cases use the rule column or file name, as strategy records the underlying entry rule. No changes to the FX-only cBot. Tests passed 96 with two existing expected failures.
