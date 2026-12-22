# GBPUSD opening-range reversal, $75

**Reject.** Neither a smaller order increment nor more trades produced
reliable after-cost profits. No cTrader instance or order was changed.

## Reproduction

Use Python with NumPy, pandas, tzdata and DuckDB (tested with 2.0.1).
Run these from the project root, in order.

    python -m scripts.get_dukas_m1
    python -m scripts.reversal_75
    python -m scripts.reversal_ticks
    python -m pytest -q

The downloader uses [a community Dukascopy minute archive](https://huggingface.co/datasets/loppy03/fx-ticks-dukascopy)
pinned to commit 9746ad5152dd3e2ee265fa20188c6d4956fa9a75.
The separate tick check uses the locally cached 2025 Fusion Markets GBPUSD
feed. Output files are under data/processed/reversal_75. The five-month
windows overlap. Each resets to $75. In fusion.csv first=0 denotes the
whole year. Step 1 is hypothetical and step 1000 matches the cTrader log.

## Rules

Measure the London 08:00–09:00 range. Trigger on a five-minute close at
least two pips outside it. Control enters in that direction on the next
minute. Reversal waits up to 30 minutes for a five-minute close strictly
inside, then enters the other way next minute. No entries at or after noon.
Require complete minute coverage from 08:00 through entry. One attempt/day.
Stop distance is half the opening range or eight pips, whichever is greater.
Target twice the stop distance. Exit at 16:00. Risk sizing reserves 0.25% of
equity including costs and two additional pips for overshoots. No deposits.

Minute bars are treated as reference prices. Model one pip round-trip spread,
$30 per million USD per side commission and 0.2 pip slippage each way,
then stress at 2 pips each way. Stops take priority in ambiguous minutes.
Three later control trades used last available marks where the close was
missing. The 2025 offline replay uses tick midpoints for signals and
recorded executable sides for fills, with a one-pip entry spread cap.
One-sided or crossed records are omitted. This feed was reviewed previously.
Drawdowns are closed balance only. Gaps can exceed budget.

## Results at hypothetical one-unit increments and 0.2 pip slippage

| Sample | Rule | Trades | Win rate | Profit factor | Ending USD | Drawdown |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 2015–17 | Breakout | 728 | 35.99% | 0.79 | 60.39 | 22.40% |
| 2015–17 | Reversal | 379 | 33.25% | 0.70 | 63.85 | 15.78% |
| 2018–19 | Breakout | 487 | 35.93% | 0.77 | 64.52 | 14.57% |
| 2018–19 | Reversal | 238 | 38.66% | 0.84 | 71.45 | 5.88% |
| 2025 | Reversal | 102 | 30.39% | 0.72 | 71.86 | 4.51% |

The 2025 mean winner was $0.257 and mean loss $0.157. Commissions cost
$1.04. The five-month mean was $73.93, with a range of $72.76–$74.92.
Under stress the mean was $72.62. Annual stress balance was $68.83.
At the recorded minimum, all simulations had zero orders. An eight-pip
stop on 1,000 units already risks $0.80 before costs against an initial
$0.1875 budget. No evidence here supports increasing the budget.
