# Monthly FX momentum screen

**Decision — reject.** GBPUSD alone earned $17.49 over nearly eleven years,
less than the $65.14 best trade. Removing that trade from the ledger gives
a $47.65 loss without resizing. Higher modeled costs erased the gain.
The four-pair and reserved portfolios lost money.

## Independent $10,000 simulations

| Sample | Trades | Win % | PF | Net USD | Costs | Avg win | Avg loss | Drawdown | Stress net |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Core 2001–15 | 479 | 43.63 | 0.99 | −34.02 | 884.55 | 23.69 | −18.47 | 11.91% | −768.00 |
| Core 2016–Nov 2026 | 474 | 39.45 | 0.83 | −796.91 | 928.09 | 20.97 | −16.44 | 9.93% | −1,349.06 |
| Reserved 2016–Nov 2026 | 356 | 38.20 | 0.69 | −1,150.39 | 613.07 | 18.48 | −16.66 | 12.18% | −1,566.52 |
| GBPUSD 2016–Nov 2026 | 95 | 44.21 | 1.02 | +17.49 | 167.71 | 23.71 | −18.46 | 1.82% | −279.62 |

Core includes GBPUSD, EURUSD, AUDUSD and NZDUSD. Reserved pairs are USDJPY,
USDCHF and USDCAD. GBPUSD overlaps core. All share dollar exposure. The
later sample is a historical comparison, with some dates reviewed in prior
experiments. The split and reserved pairs were evaluated in the same batch.
Daily fixing drawdown misses intraday extremes.

## Small account

At $100 and 1,000-unit increments, all signals were skipped. Hypothetical
one-unit increments produced 131 GBPUSD trades, 41.98% wins, 0.84 PF and
a $2.57 loss, with 3.56% drawdown. This is a sizing sensitivity check.
No assumption that the current broker offers this size.

## Reproduction

Run `python -m scripts.monthly_fx`. Results and ledgers are saved under
data/processed/monthly_fx. The local snapshot data/raw/daily_fx/ecb.zip
has SHA-256 7145e0d05166f7b4099d2aaddffa6d9cddefce8be6b3ceec7a3d6e46ebb6f4a7.
An absent cache triggers a new download, which can include revisions.

Use the preceding 12-month spot move to choose long or short at the first
ECB observation of each month. Close at the next monthly observation or
the final sample observation. A three-standard-deviation adverse move
(60 preceding daily price changes) triggers an exit at the following fixing.
Each position budgets 0.25% of realized balance including assumed costs
and 31 nights of financing. Gaps and delayed exits can exceed that amount.
The backtest assumes sufficient margin, 5 pips round trip, 0.006% commission
round trip and 0.5 pip per calendar night, charged in either direction.
Stress uses 8 pips and 1 pip per night, resizing accordingly. Actual swaps
vary and may be credits. The spot data cannot establish executable prices.

[ECB reference rates](https://www.ecb.europa.eu/stats/policy_and_exchange_rates/euro_reference_exchange_rates/html/index.en.html)
are informational. [Time Series Momentum](https://www.aqr.com/insights/research/journal-article/time-series-momentum)
motivated the horizon. That research concerns futures and forwards.
This spot experiment uses different sizing, exits and financing.
