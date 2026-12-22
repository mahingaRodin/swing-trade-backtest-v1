# London opening range, GBPUSD, $75

Decision — keep offline. The recorded 1,000-unit minimum prevented all
249 trades at 0.25% risk. Hypothetical one-unit sizing improved access
but failed to produce positive full-year returns. No deployment changes.

Run `python -m scripts.london_75` from the repository with the 2025 local
Fusion Markets cTrader tick cache. This is an offline replay on reviewed
history. Results and trade ledgers are under data/processed/london_75.

Use the London 08:00–09:00 bid range with daylight saving. Take only the
first bid break before noon, filling on the next valid quote within five
seconds with spread at most one pip. Use ask for long entries and short
exits, bid for the reverse. Stop at the opposite range boundary and target
twice the price risk. Cap favorable target fills and allow adverse gaps.
Close at the first valid quote from 16:00. Commission $30 per million USD
each side. Charge 0.2 or 2 pips adverse slippage on each fill. No deposits.
Exclude 779,799 weekday records with missing or crossed quotes. Missing
quotes could affect trigger ordering. Of 261 weekdays, two had incomplete
sessions, eight no break and two failed entry checks.

## Hypothetical one-unit increments

| Slippage per fill | Five-month mean | Worst | Best | Full year | PF | Win rate | Closed drawdown |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0.2 pip | $74.70 | $71.92 | $76.43 | $72.86 | 0.91 | 40.96% | 5.56% |
| 2 pips | $72.18 | $69.15 | $74.19 | $67.33 | 0.69 | 37.35% | 10.96% |

All eight overlapping windows reset to $75. They share trades and cannot
be treated as independent probabilities. In the lower slippage full year,
average win was $0.226 and loss $0.171. Commissions totaled $1.65.
At two pips the corresponding figures were $0.184, $0.159 and $1.34.

After observing overshoots, a sensitivity test added two pips of risk per
unit for sizing only. At 0.2 pip slippage, realized losses exceeding the
planned budget fell from 54 to 5 and closed drawdown fell to 5.02%.
Ending equity remained below starting capital at $73.06. This extra
allowance is exploratory and cannot guarantee a maximum loss.
