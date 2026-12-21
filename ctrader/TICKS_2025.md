# GBPUSD H4 · 2025 server-tick comparison

Fusion Markets Demo in cTrader 5.10.37, 1 January through 31 December 2025.
Both embedded reports confirm tickDataFromServer, USD 10,000, manual USD 30
per million USD volume and the same 41 parameters except EntryModel.
The broker name was visible in cTrader. The HTML brokerTitle field was empty.
Tick quotes supply bid and ask. The 2 pips per fill and 0.02% commission
per side are sizing estimates, not additional tester debits.

Both 1% runs made **−$39.02** after costs. Each had one winner in four trades,
a 25% win rate, 0.81 profit factor, $165.30 average win and $68.11 average
loss. Commissions were $3.60 and swaps cost $6.57. Maximum equity drawdown
was $364.70 (3.60%) and maximum balance drawdown was $204.32 (2.04%).

| Setup | UTC entry | Units | Entry | Exit | Net USD | Best R |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| S000013 | Apr 24 09:00 | 9,000 | 1.33016 | 1.32662 | −36.36 | 1.437 |
| S000023 | Jun 4 17:00 | 8,000 | 1.35717 | 1.34651 | −87.36 | 0.422 |
| S000032 | Aug 18 05:00 | 13,000 | 1.35627 | 1.35015 | −80.60 | 0.025 |
| S000037 | Sep 11 13:00 | 15,000 | 1.35456 | 1.36575 | +165.30 | 2.005 |

Matching by full setup comment and millisecond entry timestamp gave identical
fills, exits, volume, swaps and commissions. Both rejected July 1 and December
15 at 5.90 and 3.50 pips. On December 29 the baseline rejected a 4.20-pip
spread and structure rejected the same setup earlier. This explains why the
extra filter had no effect. The handoff's M1 tests used a fixed one-pip spread.

Keep the baseline for observation. Four shared trades cannot establish a
reliable win rate or justify live deployment. The April trade gave back a
1.437R favorable move. A different exit would need independent testing on
unseen data. The reviewed year cannot serve as new validation.

## Lower-risk baseline

The demo preset used 0.25% risk and a 1% daily entry lockout on the same
$10,000 test. It filled 2,000, 2,000, 3,000 and 3,000 units in order.
The one winner made $33.06 and the three losses averaged $16.17.
Net was −$15.46, including $0.80 commissions and $1.47 swaps. Profit factor
was 0.68 and maximum equity drawdown was $83.41 (0.83%). Rounding to the
1,000-unit step changed the relative trade sizes. Smaller positions reduced
drawdown but did not improve the win rate. The tester uses market orders
for these fixed-R runs. Forward demo orders use a two-pip market range and
can be rejected if prices move too far.

The local archive is in Documents/cTrader/reports_html/GBPUSD-H4-2025-ticks.
Each subdirectory contains the HTML report, events, log and exported settings.

## $100 sizing check

With exactly the same demo parameters, the original sizing code submitted
four 1,000-unit trades despite a starting budget of $0.25. The tester lost
$10.14. Normalizing volume downward alone did not enforce the budget.

The corrected build checks raw volume before normalization and verifies the
estimated risk again afterward. On the identical 2025 server-tick replay it
skipped six signals sized at 21.58 to 38.35 units against a minimum of 1,000.
No orders were attempted. Net was $0. Win rate and profit factor are undefined.
The extra signals were eligible because earlier trades no longer occupied
the position slot. The $10,000 runs above predate the sizing fix.

## Earlier profit target experiment

Run python -m scripts.compare_targets using the local GBPUSD cache and
demo_10000 archive. Each split starts at $10,000 with 0.25% risk. H4 bars
use a three-hour session offset and identical duplicates are removed.
The Python simulation assumes one pip spread, two pips slippage per fill
and 0.02% commission per side. These are reviewed periods, not fresh data.

| Period | Target | Wins/trades | Net USD | PF | Drawdown | Avg win/loss USD | Modeled costs USD |
| --- | --- | --- | ---: | ---: | ---: | --- | ---: |
| 2020–23 | 2R | 9/12 | 164.01 | 4.11 | 0.38% | 24.08 / −17.58 | 23.33 |
| 2020–23 | 1R | 12/14 | 142.43 | 4.08 | 0.31% | 15.72 / −23.10 | 26.40 |
| 2024–25 | 2R | 3/10 | −86.55 | 0.35 | 1.27% | 15.52 / −19.02 | 24.83 |
| 2024–25 | 1R | 6/11 | −10.46 | 0.90 | 0.94% | 16.27 / −21.61 | 26.91 |

Separate diagnostic using 2025 bid ticks and the four recorded demo-preset
entries, original commissions and swaps, fills at 1R on first touch and
otherwise the original exit. Estimated net −$5.39, two wins, PF 0.87.
This excludes new opportunities after early exits and is not a cTrader rerun.
The April trade motivated the hypothesis, so this is exploratory. Keep 2R
unchanged pending independent evidence.
