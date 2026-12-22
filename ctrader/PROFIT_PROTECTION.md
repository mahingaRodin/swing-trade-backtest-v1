# GBPUSD H4 profit protection · 22 December 2026

Keep this experiment offline. The later Fusion sample remains negative,
and the higher win rate came at the expense of average win size.

Rule: retain the structural stop and 2R target. If the completed H4 close
on the executable side is at least 1R favorable, set the next bar's stop
0.25R beyond entry in the favorable direction. R is the initial entry-to-stop
distance. A gap can defeat protection. A wick alone does not trigger it.
The Python flag protect_after_one_r defaults to False. The cBots are unchanged.

Run python -m scripts.protect_gains. Each split starts at $10,000. Use 0.25%
estimated risk, one position, 1% daily loss entry block, 1 pip spread, 2 pips
slippage per fill and 0.02% commission per side. Swap omitted. Stress doubles
slippage and resizes positions. These are H4 simulations on cached bars,
not new tick results. The Fusion simulation shifts timestamps by 3 hours
for daily grouping. Yahoo comparisons aggregate only complete UTC 4h groups.
History is reviewed. The separate older Dukascopy download was rate limited.

| Fusion sample | Exit | Wins | Net | PF | Avg win | Avg loss | Costs | Max equity DD |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 2020–23 long | Original | 9/12 | +164.01 | 4.11 | 24.08 | −17.58 | 23.33 | 0.38% |
| 2020–23 long | Protected | 11/13 | +103.75 | 3.25 | 13.63 | −23.10 | 24.36 | 0.45% |
| 2024–25 long | Original | 3/10 | −86.55 | 0.35 | 15.52 | −19.02 | 24.83 | 1.27% |
| 2024–25 long | Protected | 6/10 | −37.97 | 0.55 | 7.80 | −21.20 | 24.84 | 0.96% |
| 2024–25 both | Original | 6/17 | −48.80 | 0.75 | 24.13 | −17.60 | 39.10 | 1.17% |
| 2024–25 both | Protected | 9/17 | −22.12 | 0.85 | 13.68 | −18.16 | 39.11 | 0.95% |

Under stress the protected long model lost $46.25 and both directions
lost $44.84 in 2024–25. On the four Yahoo pairs the rule did not increase
win rates. All individual trades and summaries are in data/processed/protect_gains.

## Forward journal

The cloud instance backtesting_cbot_v1 was running with Allow order submission
set to No, both directions allowed, 1% risk and a 2% daily limit setting.
Its settings differ from the simulation. SwingRetestDemo remained stopped.

Run python -m scripts.forward_demo to initialize or summarize the local
data/processed/forward_demo.csv. This is a manual journal, not connected to
the account. Enter one row per signal or fully closed position with UTC
ISO timestamp including +00:00, instance and configuration version, event
(signal or closed) and unique ID. Leave amounts blank for signals. For
closed trades enter gross USD before costs, positive commission expense,
signed swap and the original dollar risk budget. Use actual demo records only.
Drawdown measures cumulative realized losses from peak, excluding open P&L.
