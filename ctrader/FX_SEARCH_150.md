# $150 FX strategy search

**Decision:** No candidate improved on the previous buffered monthly AUD/USD
model in the later test. No change to cTrader. The one-unit assumption is
hypothetical. At a 1,000-unit minimum these simulations could not trade.

## Jan 2016 to first November 2026 fixing

| Rule | Ending USD | Mean over five months | Daily drawdown | Profit factor | Budget breaches |
| --- | ---: | ---: | ---: | ---: | ---: |
| Existing buffered AUD/USD | 155.12 | 150.19 | 1.20% | 1.44 | 0 |
| Earlier search winner | 154.30 | 150.16 | 1.65% | 1.27 | 2 |
| Adaptive sizing | 154.64 | 150.17 | 1.29% | 1.42 | 2 |
| Annual rule selection | 149.98 | 150.00 | 1.37% | 1.00 | 0 |

Each simulation starts at $150 and uses one-unit increments. Profit factor
is based on net holding-period results. The annual selector can change
frequency, so its periods differ in length. The 126 five-month windows
overlap and reset capital each time. The existing rule's five-month range
was $149.13–$151.78. Under stressed costs the existing rule ended at
$152.40, the search winner at $150.99, adaptive sizing at $152.20 and the
annual selector at $148.78. These are full later-sample balances.

## Scope and limitations

Run python -m scripts.fx_search_150 followed by python -m scripts.fx_walk_150.
Results go to data/processed/fx_search_150. See CARRY_150.md and CARRY_75.md
for source snapshots, lagged policy rates, daily reference prices, rollover
accounting and cost assumptions. The policy-rate differential is signed by
position. Stress removes positive credits but preserves negative carry, with
3% annual financing expense and 0.15% round-trip trading costs. Base uses
1.5% annual expense plus 0.06% round trip. These are estimates.

Each decision uses one position at most in AUD, NZD, GBP or EUR against USD.
Rules are AUD carry, highest absolute volatility-adjusted carry, carry with
matching annual trend, strongest 252-fixing trend, and reversal of the
strongest 20-fixing move. The last two use volatility-adjusted returns.
Schedules are monthly, twice monthly, or weekly. Stops use 2, 3 or 4
standard deviations of the last 60 daily price changes. A breach triggers
an exit at the next fixing, or the scheduled exit if earlier. Size for
twice the stop distance plus costs within 0.25% of equity. Cap notional
at account equity. Daily marks miss intraday risk.

36 of 45 rules satisfied the screen in each five-year block starting in
2001, 2006 and 2011 under both cost cases. The screen required at least
20 active periods, drawdown at most 4%, and at most 5% of periods above
the sizing budget. Rank by average dollar profit across all six runs.
Monthly AUD carry with a two-deviation stop won. Its result deteriorated
in the later period. The separate exploratory sizing test used the worst
loss in stop-distance units from the prior 60 exits with a floor of 1.25.

The annual selector refits before each January with a five-year window
ending at the prior December's first fixing. Require positive net profits
in both cost cases and the same screen. Rank by the weaker of the two
profits. No rule qualified for 2016–2020, so cash earned zero. Selected
rules were AUD carry for 2021–2026. See walk_choices.csv. These histories
have already been examined. Selection bias remains possible, as discussed in
[The Probability of Backtest Overfitting](https://papers.ssrn.com/sol3/Delivery.cfm?abstractid=2326253).

## Practical constraint

At a fixed $150 starting balance, ignoring the notional cap, the largest
base-sized order across the grid was 37 units. For the existing rule it
was 23 units, median 14. In the separate increment simulation, steps of
1, 5, 10, 20 and 50 units produced $155.12, $154.16, $152.74, $149.94
and $150.00 respectively. No 50-unit or larger trades qualified.
[Fusion Markets](https://fusionmarkets.com/FAQ.html) describes 0.01 lots as
typical. GBPUSD previously showed 1,000 minimum units in the local tester.
Other symbols require individual verification. No account was changed.
