# Can interest-rate differences help a $75 FX account?

**Decision: keep this in research.** AUD/USD is the most promising later
result, but the profit is small, statistical uncertainty includes losses,
and the simulated 1,000-unit account cannot trade within these limits.

## What was tested

For each of six foreign currencies, measure the USD value of one unit
using [ECB reference rates](https://www.ecb.europa.eu/stats/policy_and_exchange_rates/euro_reference_exchange_rates/html/index.en.html).
On the first fixing of each month, buy the higher-policy-rate currency
and sell the lower one. Use [BIS monthly policy rates](https://data.bis.org/topics/CBPOL)
from two calendar months earlier. A second rule enters only when the
prior 12-month price change agrees with that direction. Each currency
has a separate $75 simulation. Flat cash earns zero.

This is a simplified carry study. The policy difference is a signal and
a financing proxy. A broker may pay different swaps. ECB fixings are
indicative prices. Daily sampling misses intraday extremes. Historical
data may be revised. [Brunnermeier, Nagel and Pedersen](https://www.nber.org/papers/w14473)
document the risk of sharp carry reversals.

Exposure is capped at cash. Size down to whole currency units using
0.25% of balance, three times the preceding 60-fixing standard deviation
of price changes, estimated costs and up to 35 days of negative financing.
Exit the next fixing after a breach or at the next month opening.
A delayed exit can exceed the budget. The exploratory buffer doubles the
distance used for sizing only. The 1,000-unit scenario is a sensitivity
based on the prior GBPUSD cTrader minimum, not a verified minimum for
every symbol. The notional cap alone precludes 1,000 AUD at $75.

Base round-trip cost is 0.06% of entry notional and financing is the
absolute annual policy spread minus 1.5 percentage points, prorated by
calendar days. No-credit removes the spread benefit. Stress assumes
0.15% round trip and 3% annual financing expense. No extra swap fees
or leverage. No order submission or live connection.

## Historical results

2001–2015 entry months and January 2016–October 2026 entry months
start independently at $75. The last exit was by the first November
2026 fixing. Prior work has already examined parts of these price histories.
The two rules were compared together, so the later sample is historical
evidence and cannot serve as a fresh forward test.

| Currency vs USD | Later base ending | Later with trend filter |
| --- | ---: | ---: |
| GBP | $71.66 | $73.28 |
| EUR | $72.98 | $73.04 |
| AUD | $79.46 | $77.93 |
| NZD | $77.27 | $74.29 |
| NOK | $79.12 | $77.67 |
| SEK | $74.62 | $72.36 |

AUD/USD without trend confirmation ended at $79.52 in the early period,
falling to $73.97 under stress. In the later period it made 130 trades,
won 47.69%, had a profit factor of 1.39, averaged $0.258 per win and
$0.170 per loss, and had 2.37% maximum daily fixing drawdown. The $5.99
gross spot gain paid $0.80 trading costs and $0.73 net financing. Removing
interest credits left $78.72 and higher costs left $76.15.

| Later AUD/USD rule | Five-month mean | Worst | Best | Profitable windows |
| --- | ---: | ---: | ---: | ---: |
| Base | $75.17 | $74.16 | $76.70 | 83/126 |
| Buffered | $75.08 | $74.58 | $75.85 | 82/126 |
| No interest credit | $75.14 | $74.19 | $76.52 | 80/126 |
| Stress | $75.05 | $74.19 | $76.21 | 68/126 |
| 1,000-unit minimum | $75.00 | $75.00 | $75.00 | 0/126 |

Each five-month replay starts flat. Overlapping windows are dependent.
The base case exceeded its 0.25% budget 30 times. The buffered run had
zero breaches in this sample and 1.21% drawdown, with $77.30 at the end.
The buffer was evaluated after seeing the initial results.

## How reliable is the apparent gain?

Using 10,000 aligned circular resamples of 12-month blocks across all
12 base series, the approximate simultaneous 95% band on the annualized
arithmetic mean for AUD/USD is −0.26% to +1.34%, estimate +0.54%.
Six-month blocks give −0.23% to +1.31%. All 12 bands include zero.
This resamples monthly returns, including idle months, and does not
adjust for other strategies previously tried. It is not a forecast.

## Reproduce

Run `python -m scripts.carry_75` then `python -m scripts.carry_uncertainty`.
Outputs are under data/processed/carry_75. The local source snapshots in
data/raw/daily_fx are reused if present. Downloads can change over time.

- BIS SHA-256 8bbdad3105722c0b1aaa582592f66a55e5ea72c5a507e99a622ea188e1ed922e
- ECB SHA-256 7145e0d05166f7b4099d2aaddffa6d9cddefce8be6b3ceec7a3d6e46ebb6f4a7
