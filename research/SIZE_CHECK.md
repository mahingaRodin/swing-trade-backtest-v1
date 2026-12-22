# Position sizing on $150

**Reject deployment.** Reused history and public proxy prices. See [original assumptions](SMALL_MOMENTUM.md). The ETH gain of $3.17 covered January 2025 through November 2026.

Pullback uses the existing momentum signal. Breakout follows a close past the prior 20 H4 bars in the daily trend. Failed break reverses a wick beyond a channel boundary with a directional close back across that boundary. Both require H1 confirmation. All use a 2 ATR stop, target at three times that distance and up to 48 hours.

Minimum uses 0.01 lot. Scaled assumes unverified 0.01 lot increments, rounding down to stay within 0.5% equity risk initially $0.75 and existing limits. Costs use estimated spreads, slippage and financing. Doubling costs changes eligibility. A March 2023 gap is stressed as a stop at the worse of reopening quote or stop if exposed.

Shared portfolio, USD. Early covers 2022–24, continuous covers January 2025 through November 2026. Five-month results reset monthly with 19 overlapping windows. Latest covers July–November 2026. No independent holdout.

|Entry|Size|Cost|Early|Continuous|Trades|Mean 5m|Median|Latest|Profitable /19|
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
|breakout|scaled|0x|150.96|143.51|37|148.72|148.56|151.75|4|
|breakout|scaled|1x|144.65|143.27|33|148.31|147.91|151.18|3|
|breakout|scaled|2x|145.97|148.28|16|149.42|149.32|150.46|3|
|breakout|minimum|0x|150.61|149.34|56|149.84|149.65|150.33|6|
|breakout|minimum|1x|147.55|149.37|53|149.63|149.45|151.20|4|
|breakout|minimum|2x|148.40|149.60|16|149.68|149.67|150.50|2|
|failed_break|scaled|0x|149.45|152.92|56|150.51|150.62|150.62|13|
|failed_break|scaled|1x|143.54|151.60|49|150.12|150.23|149.79|12|
|failed_break|scaled|2x|142.76|149.77|8|149.78|149.86|149.24|4|
|failed_break|minimum|0x|148.25|151.01|56|150.30|150.19|149.93|13|
|failed_break|minimum|1x|146.47|150.10|49|149.95|149.98|149.65|9|
|failed_break|minimum|2x|144.13|149.79|8|149.86|149.94|149.37|4|
|pullback|scaled|0x|142.57|142.83|71|148.73|148.65|146.26|2|
|pullback|scaled|1x|142.50|142.50|55|148.26|148.49|146.17|1|
|pullback|scaled|2x|142.89|146.81|18|149.66|149.43|149.91|4|
|pullback|minimum|0x|149.28|151.20|73|150.60|150.38|149.55|14|
|pullback|minimum|1x|146.56|148.71|61|149.94|149.94|149.10|8|
|pullback|minimum|2x|145.41|149.32|18|150.05|149.81|149.91|7|

Run python -m scripts.fetch_small then python -m scripts.size_check. Journals in data/processed/size_check contain separate latest and continuous runs.