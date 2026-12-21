# Prompt for the IDE on the other PC

Continue the swing-trading research in this repository. The trading bot runs in cTrader as a single C# source file, `ctrader/SwingRetestResearchBot.cs`. Keep it usable by pasting the complete file into cTrader Algo and building it. Python can support offline comparisons. The broker backtests and eventual demo run use the C# bot.

My goal is a GBPUSD swing strategy that improves on the baseline win rate, has a profit factor above 1 after costs on forward or reserved data, and has enough trades to make the result interpretable. Report drawdown, trade count, costs, and average win and loss alongside win rate and profit factor. Keep order submission restricted to Strategy Tester during research. Demo comes after the evidence supports a candidate. Live deployment is a separate decision after forward demo results.

## Start here

1. Read the repository instructions, `ctrader/README.md`, and the C# source. Run `git status --short` and verify that the copy includes `swing_retest_structure`, `daily_range_confirmation`, `daily_range_target`, and the **Log trade excursions** option. If any are absent, check whether changes from the first PC still need to be transferred.
2. Look for the full-year 2025 tick reports. Read the embedded JSON in each cTrader HTML report and verify that its data type is `tickDataFromServer`. Compare symbol, H4 timeframe, dates, commission, starting capital, and bot settings. The only intended bot parameter difference is **Entry model**.
3. If those reports are missing, run the two 2025 backtests below using cTrader where available. Compare entries, fills, exits, costs, spread rejections, and drawdown. Match setup comments and entry timestamps within each pair of reports. Preserve the reports and log before starting another run because cTrader can replace the last run’s local records.

The prior HTML exports were stored outside the repository under
`Documents/cTrader/reports_html` on the first PC. The useful comparison
files are `report_3.html` through `report_10.html` and `tick-check.html`.
Transfer those separately if available. The cBot loads inside cTrader
using only the C# source.

## What has already been tested

- The main benchmark is long-only `swing_retest`. `swing_retest_structure` adds a requirement for rising confirmed H4 swing highs and lows at the original signal. It adds no waiting candle. Both use the completed D1 EMA 50 trend filter in the comparison.
- In the uploaded 2021–2023 Fusion Markets M1 reports, the original swing retest made **+$511.18**, PF **3.35**, with **5 wins from 8 trades**. Structure filtering made **+$246.87**, PF **2.13**, with **3 wins from 6 trades**. It skipped two winners and kept all three losses.
- In the 1 Jan 2024–15 Dec 2026 Fusion Markets M1 comparison, the original made **−$264.72**, PF **0.73**, with **5 wins from 17 trades**. Structure filtering made **−$26.82**, PF **0.96**, with **5 wins from 14 trades**. It skipped three losses and kept all five winners.
- The two latest full-year 2025 reports supplied before this handoff were `report_9.html` and `report_10.html`. Both still report M1 server bars and a fixed 1-pip spread. The original made **−$303.04**, PF **0.35**, with **1 win from 7 trades**. Structure filtering made **−$220.83**, PF **0.42**, with **1 win from 6 trades**. All six shared trades matched, and the only removed trade lost $82.21.
- `tick-check.html` verified **server tick data** for **8–19 September 2025**, using `swing_retest_structure`. It produced one winner of **+$165.64**. Use that report to verify tester configuration. The full-year server-tick comparison had yet to be supplied at handoff.
- The prior-day range rejection, next-candle confirmation, H4 breakout/reclaim, RSI pullback, and market-structure target experiments are documented in `ctrader/README.md`. In particular, next-candle confirmation kept five losing setups and entered at worse prices, and the local BITSTAMP replay produced different trades from Fusion Markets. Use the broker reports for the strategy decision.

## Full-year 2025 tick comparison

In **cTrader Algo → Backtesting**, use Fusion Markets **GBPUSD H4**, **1 Jan–31 Dec 2025**, **$10,000 USD** starting capital, **Tick data from server**, and manual **30 USD per 1 million USD traded** commission. A tick report should show `tickDataFromServer`; the spread field can be empty because ticks supply bid and ask. Keep the bot’s **Maximum spread = 1 pip** so the two runs apply the same entry cap.

Run `swing_retest_structure` and `swing_retest` with longs enabled, shorts disabled, **Log trade excursions = Yes**, H4 EMA **50**, swing bars **5**, minimum pullback candles **2**, bounce and retest windows **50**, confirmation window **20**, retest mode `range_intersects`, D1 EMA **50** with trend and slope required, minimum confirmation body **0.25 ATR**, minimum EMA distance **0.10 ATR**, ATR **14**, stop method `swing_zone_buffer` with **0.75 ATR** buffer, exit method `fixed_r` at **2R**, **60** maximum holding bars, **1%** risk, **one** position and **2%** daily-loss lockout. Keep the sizing estimates at **2 pips** slippage and **0.02%** commission per side. Use the existing preset or the exported parameters for the other fields. Enable order submission inside Backtesting. Save each HTML report under a descriptive name and retain the corresponding log and events file.

## How to continue optimization

- Use the actual 2025 tick results first. Treat 2021–2026 as reviewed history. Compare the fixed baseline and one documented hypothesis at a time, then lock the rule before assessing a new period. Report failed trials, small samples, and settings changed. A high profit factor on a handful of trades is weak evidence. Investigate data and fill differences before attributing changes to the strategy.
- Research public trading models and cite their sources. Start with The Trading Channel’s material on market structure and ATR stops, research on FX support and resistance, and published guidance on backtest selection bias. If an online or pretrained ML model is worth testing, explain its training data, timestamps, inputs, reproducibility, and role before adding it. Use completed information only. Evaluate a model against the rule-based baseline with chronological splits and after costs. Keep any external model out of order execution while validating it. Avoid sending account details, credentials, or private reports to model services.
- Keep the existing stop and position-sizing safeguards when testing an entry change. If changing an exit, use the excursion logs and compare it in its own test. Compile the C# against the installed cTrader API, run relevant tests, and record dates, feed, settings, trade count, profit factor, net P&L, max drawdown, and the resulting decision. Provide the exact cTrader fields for the next run.

## Starting references

- [The Trading Channel on market structure, targets and ATR stops](https://www.youtube.com/watch?v=2h5ryPi6ZYo)
- [New York Fed research on FX support and resistance](https://www.newyorkfed.org/research/epr/00v06n2/0007osle.html)
- [Sullivan, Timmermann and White on selection bias in trading rules](https://www.kevinsheppard.com/files/teaching/mfe/advanced-econometrics/Sullivan_Timmermann_White.pdf#page=1)
- [cTrader settings and HTML report export](https://help.ctrader.com/ctrader-algo/documentation/cbots/backtest-a-cbot/)
