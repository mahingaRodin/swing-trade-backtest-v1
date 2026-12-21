# cTrader swing research bot

`SwingRetestResearchBot.cs` is a cTrader Automate cBot for the trend-aligned
swing-pullback-retest model. It is separate from the existing Fibonacci/Pine
strategy. The bot defaults to signal logging. Real-money execution is blocked.

## Demo forward test

Load `presets/demo.cbotset` on a USD demo account for GBPUSD H4. It opts
into demo orders with the original long-only entry, a 2R target, a one-pip
entry spread cap and a two-pip market range. It skips entries if the symbol
already has a position or pending order. Run only one bot on this pair.
The two historical presets keep demo execution disabled.

The demo estimates 0.25% equity risk per trade ($25 at $10,000 or $0.25
at $100). It rounds volume down and skips a trade below the broker minimum.
Stops can slip. A 1% equity drop from the daily reference blocks new entries
without closing open trades. The reference resets at UTC rollover or on
restart. Avoid restarting while a position is open because the bot cannot
restore its time stop. Keep cTrader running for a local instance.

The demo uses tighter sizing and a different order type from the historical
comparison. Evaluate fills, costs and skipped trades separately.

## Market structure target experiment

`daily_range_target` uses the daily-range rejection entry and the 0.75 ATR
stop buffer below the rejection low for longs or above the rejection high
for shorts. It targets the high or low of the last five completed daily bars.
The cBot skips entries with less than 1.5 times estimated risk in net
reward at the adverse entry price allowed by its market-range order. Use
`swing_zone_buffer` and `fixed_r` for the stop and exit settings. This mode
uses the daily price level as its target, so the regular target multiple
does not affect it. The five-day rule is a mechanical adaptation of Steven
Hart's use of a prior structure level as the target and an ATR buffer
beyond the swing for the stop.
[The Trading Channel tutorial](https://www.youtube.com/watch?v=2h5ryPi6ZYo) ·
[cTrader market-range order API](https://help.ctrader.com/ctrader-algo/references/General/Robot/ExecuteMarketRangeOrder/)

The local BITSTAMP GBPUSD H4 replay compared both modes long-only with a
0.50 ATR minimum body, D1 EMA 50 and slope, 1% risk, a 2% daily-loss entry
block, the same stop, and the same estimated costs. Each window started
with $10,000.

| Window | Target | Closed trades | Win rate | Profit factor | Net P&L |
| --- | --- | ---: | ---: | ---: | ---: |
| 2021–2023 | Fixed 2R | 8 | 50.0% | 2.19 | +$369.77 |
| 2021–2023 | Prior daily structure | 2 | 0.0% | 0.00 | −$124.92 |
| 2024–2 Sep 2026 | Fixed 2R | 12 | 58.3% | 1.91 | +$427.13 |
| 2024–2 Sep 2026 | Prior daily structure | 1 | 0.0% | 0.00 | −$94.18 |

The structure target rejected 19 of 22 signals for insufficient estimated
net reward. The fixed-2R local control earned $369.77 over 2021–2023.
The existing Fusion Markets test of that control lost $592.28 over the
same dates. Feed and execution differences are material. These periods
have been reviewed before, and the new variant has only a local replay.
The result supports keeping order submission in Strategy Tester.

### Trade comparison for the 2021–2023 fixed-2R control

The exported Fusion Markets cTrader report verified `daily_range_rejection`
on GBPUSD H4 with longs only, D1 EMA 50, a 0.50 ATR minimum body,
a 0.75 ATR stop buffer, 2R target, and 1% risk. It used server M1 bars,
a 1-pip fixed spread and $30 commission per USD million traded. This
repeat run returned −$588.12, a 0.25 profit factor, and 2 wins in 11 trades.
The earlier run returned −$592.28. The reason for the $4.16 difference
between those cTrader runs is unverified.

The cBot journal showed 12 signals, 11 fills and one skip at the
concurrent-position cap. The simulator recorded nine stop-loss exits,
one take-profit exit and one position closed at the test cutoff. The
gross result was −$566.56 before $8.74 in commissions and $12.82 in swaps.
The local replay had 8 trades, 4 wins and +$369.77. None of the broker entry
timestamps fell within 24 hours of a local entry. The closest pair was
33 hours apart.

BITSTAMP bars opened on four-hour UTC boundaries and included 845 Saturday
bars in this window. Fusion Markets entries followed different H4
boundaries, and cTrader used its native completed D1 bars. The local replay
builds daily ranges from H4 candles at UTC midnight. These differences can
change the signals before fill and cost differences come into play. The
comparison isolates the mismatch to the trade sets and leaves the
contributions of price feed, candle construction and indicator warm-up
unresolved.

## Fusion Markets cTrader comparison through 15 December 2026

The supplied screenshots show the long-only `swing_retest` baseline. The
installed C# cBot was then run in cTrader Strategy Tester on Fusion Markets
GBPUSD H4 with `daily_range_rejection`, longs enabled and shorts disabled.
The observed tester settings were server M1 opening prices, a fixed
1-pip spread, $30 commission per USD million traded and a $10,000 starting
balance. The cBot settings used 1% risk, the 0.75 ATR structural-stop
buffer, a 2R target, a 60-bar time stop, a one-position maximum and a 2%
daily-loss entry block.

| Period | Entry model | Closed trades | Win rate | Profit factor | Net P&L | Max equity drawdown |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 2024 | Swing retest | 3 | 66.7% | 2.27 | +$119.58 | 1.88% |
| 2024 | Daily range rejection | 13 | 23.1% | 0.57 | −$380.74 | 5.85% |
| 2025 | Swing retest | 7 | 14.3% | 0.35 | −$304.65 | 4.49% |
| 2025 | Daily range rejection | 15 | 26.7% | 0.68 | −$306.16 | 6.68% |
| 2026 through 15 Dec | Swing retest | 7 | 28.6% | 0.77 | −$99.74 | 2.24% |
| 2026 through 15 Dec | Daily range rejection | 10 | 40.0% | 1.21 | +$111.58 | 2.72% |
| 1 Jan 2024–15 Dec 2026 | Swing retest | 17 | 29.4% | 0.72 | −$270.25 | 6.67% |
| 1 Jan 2024–15 Dec 2026 | Daily range rejection, 0.25 ATR minimum body | 39 | 28.2% | 0.72 | −$644.13 | 11.13% |
| 1 Jan 2024–15 Dec 2026 | Daily range rejection, 0.50 ATR minimum body | 22 | 31.8% | 0.87 | −$167.60 | 5.87% |

Net P&L is from cTrader's Trade statistics table. The annual runs each
start with $10,000. The full-period runs carry equity and positions across
year boundaries. Raising the minimum candle body was a single same-sample
test of stronger rejection confirmation. It improved the full-period loss
and drawdown but stayed below a profit factor of 1. It remains a research
setting. The source defaults were retained.

### Historical check of the 0.50 ATR setting

The 0.50 ATR long-only range rejection setting was selected using
2024–2026 results. It was then tested with its settings fixed from
1 January 2021 through 31 December 2023 on the Fusion Markets GBPUSD H4
feed. The original long-only swing retest used its 0.25 ATR confirmation.
Both C# runs used the same tester costs, data mode, risk and exits as above.

| Entry model | Closed trades | Wins | Win rate | Profit factor | Net P&L | Max equity drawdown |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Swing retest | 8 | 5 | 62.5% | 3.33 | +$508.33 | 2.23% |
| Daily range rejection, 0.50 ATR minimum body | 11 | 2 | 18.2% | 0.25 | −$592.28 | 7.79% |

Range rejection failed the profit-factor screen of greater than 1 after
costs. Swing retest passed in the older period on eight trades and lost
money over 2024–2026. These are retrospective results. Forward validation
would use observations after the selection date. Repeatedly choosing
rules after viewing the historical check would introduce selection bias.
[Sullivan, Timmermann and White on data snooping in trading rules](https://www.kevinsheppard.com/files/teaching/mfe/advanced-econometrics/Sullivan_Timmermann_White.pdf#page=1) ·
[Bailey et al. on backtest overfitting](https://www.davidhbailey.com/dhbpapers/backtest-prob.pdf)

## GBP/USD H4 2025 comparison

All four models used the same BITSTAMP H4 bars, completed D1 EMA 50 trend and
slope filter, $10,000 starting balance, 1% risk, 0.75 ATR structural-stop
buffer, 2R target, 60-bar time stop, one-position limit and 2% UTC-day
equity-loss entry block. The replay modeled a 1-pip full spread, 2 pips of
slippage per fill and 0.02% commission per side. Pre-2025 bars were available
for warm-up. Price data and exits were capped at the end of 2025 UTC.

| Entry model | Signals | Closed trades | Wins | Win rate | Net P&L | Profit factor | Max drawdown |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Swing retest | 19 | 17 | 5 | 29.4% | −$556.80 | 0.44 | 8.70% |
| Breakout/reclaim | 24 | 17 | 3 | 17.6% | −$936.08 | 0.26 | 9.36% |
| RSI pullback | 103 | 69 | 15 | 21.7% | −$2,565.76 | 0.42 | 27.11% |
| Daily range rejection | 22 | 16 | 5 | 31.3% | −$247.81 | 0.75 | 5.01% |

Daily range rejection had the highest win rate and profit factor in this
comparison. All three candidates fell short of the profit factor goal of
greater than 1, so swing retest stays the default research model. The RSI
run had one position open at the data cutoff. The previously reported
cTrader broker-feed result of −$489.40, 0.02 profit factor and 7 trades is
a separate reference from these local OHLC replays.

In the combined range-rejection run, the seven long trades earned $55.66
at a 1.15 profit factor and the nine short trades lost $303.47 at a 0.50
profit factor. This split comes from the same 2025 run and has seven long
trades behind the higher figure.

Reproduce the local comparison from the repository root:

```powershell
$data = "t-view\BITSTAMP_GBPUSD, 240_e573d.csv"
foreach ($model in "swing_retest", "breakout_reclaim", "rsi_pullback", "daily_range_rejection") {
    .\.venv\Scripts\python.exe scripts\backtest_swing_retest.py `
        --entry-model $model --file $data --start 2025-01-01 --data-end 2026-01-01 `
        --out-dir "data\processed\entry_model_2025\$model"
}
```

### Breakout/reclaim rules

Set **Entry model** to `breakout_reclaim` to reproduce the candidate.
An H4 close beyond the high or low of the previous 20 completed H4 bars
arms a setup. The H4 close and the last completed D1 close must align with
their EMA 50 filters. During the next six H4 bars, a candle must touch the
original channel boundary and close outside it in the breakout direction.
A close at or inside that boundary, a D1 trend change, or expiry cancels
the setup. The reclaim candle must meet the same directional body and H4
EMA-distance thresholds as the baseline. A qualifying reclaim attempts
entry on the next H4 bar, with the stop anchored beyond the reclaim wick.

Published range-break and time-series momentum research motivated the
candidate. The window and reclaim rule are specific to this experiment.
[Range-break study](https://support-and-resistance.technicalanalysis.org.uk/BrockLakonishokLeBaron1992.pdf#page=2) ·
[Time-series momentum study](https://fairmodel.econ.yale.edu/ec439/jpde.pdf#page=1)

### RSI pullback rules

Set **Entry model** to `rsi_pullback` to reproduce the candidate. In a
completed D1 EMA 50 uptrend, wait for H4 Wilder RSI(2) to cross above 10
after reaching 10 or lower. In a D1 downtrend, wait for it to cross below
90 after reaching 90 or higher. The D1 trend and slope filter applies at
the crossover, and entry uses the next H4 bar. The structural stop uses
the low for longs or high for shorts across the extreme RSI sequence and
its recovery bar, plus the existing 0.75 ATR buffer. The candidate uses
the D1 trend filter, with entry confirmation driven by RSI.
[StockCharts overview of the RSI(2) setup](https://chartschool.stockcharts.com/table-of-contents/trading-strategies-and-models/trading-strategies/rsi-2)

### Daily range rejection rules

Set **Entry model** to `daily_range_rejection`. In a completed D1 EMA 50
uptrend, a long signal requires an H4 candle to open at or above the
previous completed daily low, trade below it, and close bullish inside the
previous daily range. In a downtrend, a short signal mirrors this around
the previous daily high. The candle body must be at least 0.25 ATR with
the default settings. Only the first qualifying signal per direction for
each reference day can attempt entry. Entry is on the next H4 bar and the
existing 0.75 ATR stop buffer is applied beyond the rejection wick.
Research on intraday FX support and resistance motivated testing the
range boundary as an entry condition.
[New York Fed study on FX support and resistance](https://www.newyorkfed.org/research/epr/00v06n2/0007osle.html)

### Daily range rejection with next-candle confirmation

To compare entries against the Fusion Markets fixed-2R report, set **Entry
model** to `daily_range_confirmation` and use the report's other settings.
For a long, the H4 candle immediately after the rejection must close above
the rejection high and hold above its low. The short rule mirrors this.
The D1 trend must still align when the confirmation closes. Entry then
uses the next H4 open. With the structural stop method, the stop uses the
original rejection wick and the ATR measured on that rejection candle.

The Fusion Markets GBPUSD H4 replay for 2021–2023 changed only the entry
model. The confirmation rule closed five trades, all at the stop, for
−$446.52 and a 0.00 profit factor. Max equity drawdown was 4.64%.
The original rule closed 11 trades with two wins, −$588.12, a 0.25
profit factor and 7.75% max equity drawdown.

All five confirmed setups were losses in the original run and exited at
the same timestamps in both runs. Confirmation raised the long entry
prices by 2.3 to 51.5 pips and excluded both original winners. The same
five setups lost $449.93 in the original run. The smaller overall loss
came mainly from trading fewer setups.

### Trade excursion diagnostics

Enable **Log trade excursions** in Strategy Tester to write each protected
position’s best and worst observed price moves to the **Logs** tab. The
values are in units of initial stop risk, before commissions and swap.
The bot observes bid for longs and ask for shorts at the tester's available
price updates. The log identifies each position and records the exit reason
or indicates that the position was open when the test ended. Compare the
log with the HTML report to see which trades moved into profit and how they
closed.

The first diagnostic report ran long-only `swing_retest` on Fusion Markets
GBPUSD H4 in 2021–2023 with a 0.25 ATR minimum body and a 2R target. It
returned +$511.18, a 3.35 profit factor, five wins in eight trades and
2.22% maximum equity drawdown. The three take-profit exits won. Two
stop-loss exits showed no observed favorable move. Three trades hit the
time limit. Two of those were profitable, and the third reached +1.868R
before closing at a net loss of $42.21. The report covers the older period.
Run the same diagnostics on 1 January 2024 through 15 December 2026 to
examine the period in which the baseline lost money.

The diagnostic run for 1 January 2024 through 15 December 2026 returned
−$264.72, a 0.73 profit factor, five wins in 17 trades and 6.64% maximum
equity drawdown. It recorded 11 stop-loss exits, four targets and two
time stops. Eight of the 12 losing trades peaked below +0.5R. Three
losers reached at least +1R and lost $216.16 combined. In a simple
accounting illustration, replacing those three losses with zero net
P&L puts the run at −$48.56. This calculation does not simulate stop
changes, earlier exits, re-entries, costs or position sizing.

### Swing retest with a market structure filter

Set **Entry model** to `swing_retest_structure` to test the original swing
retest with an additional entry condition. For longs, the two latest
confirmed H4 swing highs and the two latest confirmed H4 swing lows must
each rise. Shorts require both pairs to fall. The cBot checks the pivots
already confirmed on the signal candle and uses the existing entry timing.
Retest rules, risk sizing and exits follow the selected baseline settings.
Run this candidate using the same Fusion Markets dates and inputs as the
2024–2026 diagnostic report. This period is suitable for development.

The long-only Fusion Markets GBPUSD H4 test from 1 January 2024 through
15 December 2026 changed only the entry model. The filter kept all five
baseline winners and screened out three losing trades. It closed 14 trades
with a 35.7% win rate, 0.96 profit factor, −$26.82 net P&L and 5.05% max
equity drawdown. The original swing retest closed 17 trades with a 29.4%
win rate, 0.73 profit factor, −$264.72 and 6.64% max equity drawdown. All
14 retained trades kept their original entry timestamps. The larger
balance after the skipped losses increased size on two later losses. This
run fell short of a profit factor above 1.

The same rule and tester settings on 1 January 2021 through 31 December
2023 produced 6 closed trades, 3 wins, a 50.0% win rate, 2.13 profit
factor, +$246.87 net P&L and 3.00% max equity drawdown. The original swing
retest closed 8 trades with 5 wins, a 62.5% win rate, 3.35 profit factor,
+$511.18 and 2.22% max equity drawdown. The filter kept all three original
losses and removed two winners worth $264.31. The six retained trades had
identical entries, sizes and net P&L. The filter improved one reviewed
period and weakened the other.

The two standalone 2025 reports both used server M1 opening prices and a
fixed 1-pip spread. The original swing retest made 7 trades with 1 win,
a 0.35 profit factor and −$302.97. The structure filter made 6 trades
with 1 win, a 0.42 profit factor and −$220.77. Both had 4.48% max equity
drawdown. The six shared trades had identical fills, sizes and net P&L.
The difference was a single $82.20 loss that the filter skipped on
29 December. Server-tick results for this comparison are pending.

### Bar timing

The cBot evaluates the latest completed H4 candle on the next bar's first
tick. This corrects the earlier use of the penultimate candle in
`OnBarClosed()`, whose collection already omits the forming candle.
Historical trend alignment uses the completed higher-timeframe bar for
each H4 candle's timestamp. The local replay builds D1 candles from H4
data at UTC day boundaries, while cTrader uses its broker feed.
[cTrader bar-event documentation](https://help.ctrader.com/ctrader-algo/documentation/cbots/cbot-bar-events/)

## Swing-retest rules

The default rules are:

1. A confirmed swing high can seed a LONG setup only when the closed candle is
   above EMA 50 and the prior completed daily bar is above its EMA 50. A
   confirmed swing low requires the prior completed daily bar below its EMA 50.
   The daily EMA must also slope in the trade direction.
2. The setup needs at least two consecutive pullback candles: bearish for a
   LONG and bullish for a SHORT.
3. The first confirmed swing low after a LONG pullback, or swing high after a
   SHORT pullback, defines the retest zone. The zone spans the pivot candle's
   wick and body: low-to-body-top for LONG, body-bottom-to-high for SHORT.
4. By default, any candle-range intersection counts as a retest. A close
   beyond the zone edge invalidates the setup. A later directional candle
   must confirm while still aligned with EMA 50.
5. A directional confirmation candle must have a body of at least 0.25 ATR and
   close at least 0.10 ATR away from EMA 50. A market order is attempted at the
   next bar's open. No signal is backdated to an earlier swing confirmation.

Defaults are five bars on each side for swing confirmation, 50 bars to find a
bounce, 50 bars to retest, and 20 bars to confirm. Same-bar retest and
confirmation are disabled.

## Stops, exits, risk, and safeguards

- Stop: beyond the retest-zone edge by 0.75 ATR (default), or optionally 1.5
  ATR from the next-bar reference entry.
- Exit: fixed 2R target (default), or close on a confirmed opposite signal.
  The protective stop remains active with either exit method.
- Time stop: request a market close at the open after 60 completed holding
  bars.
- Risk budget: 1% of current account equity per trade, rounded down to
  cTrader's symbol volume step. Pip and volume limits are read from cTrader.
- Safeguards: GBPUSD expected symbol, H4 expected timeframe, USD account
  currency matching the symbol quote asset, maximum 1 open bot position,
  maximum 1-pip spread, and a 2% UTC-day equity-loss entry block. The daily
  loss block does not liquidate open positions. Startup stops if an existing
  same-label position cannot be safely time-managed by this instance.
- Costs: the 2-pip-per-fill slippage and 0.02%-per-side commission parameters
  are conservative sizing estimates. cTrader Strategy Tester/broker settings
  determine actual simulated fills and commissions; configure those separately
  to match the broker. The slippage parameter does not alter order fills.

The cBot first sends the market order with protective stop/target distances,
then adjusts them to the structural prices after the fill. If the adjustment
fails, it reports the error and requests a close. Check cTrader logs and test
on the intended broker feed before relying on any result.

## Entry and exit chartshots

The cBot subscribes to `Positions.Opened` and `Positions.Closed`, filters for
its own label and symbol, and saves PNGs under
`Documents\cAlgo\Data\cBots\<cBot Name>\Chartshots\<Symbol>_<TimeFrame>\`.
This is the restricted .NET 6 file-operations directory; files are written
using a relative path. Names include the UTC timestamp, `ENTRY` or `EXIT`,
position ID, and trade type. `Capture chartshots` is enabled by default;
screenshots are supplementary and never control order handling. File/API
errors are logged without propagating through the trade event handler.

Chartshots require a visible chart. Visual cTrader backtests can capture them;
non-visual/headless runs are skipped when the chart is not visible, and any
unsupported-operation or file errors are logged. Use visual mode when you
need screenshots for historical trades. cTrader CLI/Cloud chartshot support
is not assumed.

In visual mode, the cBot draws locked lines for the actual fill, structural
stop and fixed target, and labels the filled volume at the entry bar. Drawing
failures are logged and order handling continues. Silent/headless runs skip
the drawing.

## Create and backtest in cTrader Desktop

1. Open **Automate**, create a new cBot named `SwingRetestResearchBot`, and
   replace its generated class with the contents of
   `SwingRetestResearchBot.cs`.
2. Build in cTrader. The bot uses `AccessRights.None` and writes chartshots
   under the cBot's own data directory.
3. Select the broker's GBPUSD symbol and H4 timeframe in Strategy Tester.
   Keep **Allow order submission = false** for signal-only logging. Set it to
   **true** with **Enable demo execution** off for historical test trades. Never
   attach an enabled instance to a live account while validating. Enable
   **Capture chartshots** and use visual mode if you want entry/exit PNGs.
4. Use the broker's available history and configure spread, commission, and
   slippage in Strategy Tester to match the intended comparison. Compare those
   results with the local CSV results separately; the BITSTAMP export is not
   the cTrader broker feed. For a 2-pip spread comparison, raise **Maximum
   spread** to 2 pips; its default 1-pip cap otherwise blocks those entries.
5. Inspect the event log for setup creation, rejection/invalidation, spread
   and daily-loss blocks, order failures, attached protection, and time exits.

## Local CSV backtest

From the repository root, run the independent Python backtester on the
available TradingView export:

```powershell
$python = ".\.venv\Scripts\python.exe"
$data = "t-view\BITSTAMP_GBPUSD, 240_e573d.csv"

& $python scripts\backtest_swing_retest.py --file "$data" --symbol BITSTAMP:GBPUSD `
  --timeframe 4h --timestamp-column time --volume-column Volume `
  --full-spread-pips 0.5 --out-dir "research\swing_retest_backtest\half_pip"

& $python scripts\backtest_swing_retest.py --file "$data" --symbol BITSTAMP:GBPUSD `
  --timeframe 4h --timestamp-column time --volume-column Volume `
  --full-spread-pips 1.0 --out-dir "research\swing_retest_backtest\one_pip"

& $python scripts\backtest_swing_retest.py --file "$data" --symbol BITSTAMP:GBPUSD `
  --timeframe 4h --timestamp-column time --volume-column Volume `
  --full-spread-pips 2.0 --maximum-spread-pips 2.0 `
  --out-dir "research\swing_retest_backtest\two_pips"
```

The optional `--start` and `--end` bounds select signal confirmation times;
all available bars remain loaded for indicator warm-up and trade exits. The
backtester expects a USD account and USD-quoted instrument for its current
position-sizing approximation. It does not infer FX conversions.

Run 0.5-, 1-, and 2-pip scenarios in separate output folders. For a 2-pip
scenario, raise `--maximum-spread-pips` to `2.0`; otherwise the default
one-pip spread safeguard correctly rejects every entry. Inspect
`data_quality.json` and `assumptions.json` before interpreting results.

Outputs include `summary.json`, `trades.csv`, `setup_log.csv`,
`equity_curve.csv`, `drawdown.csv`, `summary_by_year.csv`,
`summary_by_direction.csv`, `data_quality.json`, and `assumptions.json`.
Bars with invalid OHLC are dropped and timestamp duplicates are resolved by
keeping the last row; gaps are reported, never filled.

The currently available BITSTAMP GBPUSD 4-hour file contains 12,853 valid
bars, no duplicate timestamps or invalid OHLC rows, and 633 irregular
intervals. With the default fixed-2R rules and 1-pip full spread, the local
run produced 115 trades, a 34.8% win rate, a 0.74 profit factor, and
approximately -$1,446 net P&L on a $10,000 starting balance. At 0.5 pips the
result was approximately -$1,437 (PF 0.74); at 2 pips with the spread cap
raised to 2 pips, it was approximately -$1,794 (PF 0.67). On the 2024-01-01
through 2026-09-02 signal window, with the full earlier history retained for
warm-up, the 1-pip run produced 51 trades, a 25.5% win rate, a 0.52 profit
factor, and approximately -$1,324 net P&L. These are historical research
results, not evidence of profitability. The sample's data gaps and difference
from broker history matter, and the strategy has not established a predictive
edge. In the full-period 1-pip run, LONGs were near breakeven (about +$89,
PF 1.03), while SHORTs lost about $1,534 (PF 0.49); this split is diagnostic,
not a reason to tune on the same sample.

## Python/cBot differences

The Python model applies spread, slippage, and commission to modeled fills;
uses stop-first resolution when stop and target both touch within one OHLC
bar; and marks any remaining open trade at data end. The cBot uses the
Strategy Tester's broker feed, spread, commissions, and fill simulation.
Neither OHLC backtest can recover unknown intrabar price ordering or reproduce
live execution exactly. Review each trade and compare against cTrader's own
history before drawing conclusions.
