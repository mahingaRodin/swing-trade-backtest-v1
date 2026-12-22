# AUD/USD carry with $150

Run python -m scripts.carry_150. See CARRY_75.md for ECB and BIS data,
the lagged monthly rule and the earlier test of six currencies. AUD was
selected using these same data. Results are exploratory and use hypothetical
one-unit sizing, with no live orders or new forward observations.

The baseline exits and replaces the entire position every month. Roll
retains the smaller of old and new volume only when the exit and entry
use the same fixing, same direction and same date. Each month reserves
round-trip costs. The following month credits the unused halves of the
two commissions on retained volume. The buffer sizes as if the loss
distance doubled, leaving actual exit rules unchanged. The initial risk
budget is $0.375. Delays and price gaps can cause larger losses.

Profit factor divides the sum of positive monthly net results by the
absolute sum of negative ones. Months include marked retained positions.
Drawdown is measured at daily reference rates, not intraday. Each sample
starts from $150. The later sample has 130 months from January 2016
through October 2026, with the last exit by the first November fixing.

| Later scenario | PF | Ending | Drawdown | Budget overruns | Average 5-month ending |
| --- | ---: | ---: | ---: | ---: | ---: |
| Baseline | 1.385 | $159.04 | 2.44% | 30 | $150.34 |
| Roll only | 1.430 | $159.95 | 2.31% | 30 | $150.37 |
| Buffer only | 1.402 | $154.72 | 1.26% | 0 | $150.17 |
| Both | 1.443 | $155.12 | 1.20% | 0 | $150.19 |

All four had 47.69% positive months. Both changes together produced a
$0.269 average positive month and a $0.170 average loss. Modeled trading
fees were $0.38 with $0.75 in net financing expense. Removing the best
month arithmetically leaves PF 1.36. Of 126 overlapping five-month
windows, 83 finished ahead, with a range of $149.13 to $151.78.

In 2001–15 both changes raised PF from 1.25 to 1.31 but still exceeded
budget five times. Under stress (0.15% round trip and 3% annual financing
expense), both changes produced PF 1.007 early and 1.211 later. Those are
model assumptions. Policy-rate spreads do not establish broker swaps.

A 1,000-unit minimum prevented all trades. Even ignoring the notional
cap, the narrowest initial stop in all 310 months implied a $6.62 risk
at 1,000 units before costs. Verify the specific AUD/USD contract before
using this scenario. The previously observed minimum was for GBPUSD.
No rollout is supported by this test.
