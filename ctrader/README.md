# cTrader swing-retest research bot

`SwingRetestResearchBot.cs` is a cTrader Automate cBot for the trend-aligned
swing-pullback-retest model. It is separate from the existing Fibonacci/Pine
strategy. The bot does not submit orders by default.

## Entry model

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

In visual mode, the cBot also draws a locked `ChartRiskReward` object at the
entry bar. The object shows the actual fill, structural stop, target, and
calculated volume. It is supplementary; drawing failures are logged and never
interrupt order handling. Silent/headless runs skip the drawing because no
visible chart exists.

## Create and backtest in cTrader Desktop

1. Open **Automate**, create a new cBot named `SwingRetestResearchBot`, and
   replace its generated class with the contents of
   `SwingRetestResearchBot.cs`.
2. Build in cTrader. The source has not been compiled in this workspace:
   cTrader Desktop and the .NET SDK are not installed here, so the installed
   Automate/API version must be confirmed by building in your cTrader instance.
   The bot uses `AccessRights.None`; .NET 6 cTrader file operations restrict
   writes to the cBot's own data directory.
3. Select the broker's GBPUSD symbol and H4 timeframe in Strategy Tester.
   Keep **Allow order submission = false** for signal-only logging. Set it to
   **true only in Strategy Tester** to generate historical test trades; never
   attach an enabled instance to a live account while validating. Enable
   **Capture chartshots** and use visual mode if you want entry/exit PNGs.
4. Use the broker's available history and configure spread, commission, and
   slippage in Strategy Tester to match the intended comparison. Compare those
   results with the local CSV results separately; the BITSTAMP export is not
   the cTrader broker feed. For a 2-pip spread comparison, raise **Maximum
   spread** to 2 pips; its default 1-pip cap otherwise blocks those entries.
5. Inspect the event log for setup creation, rejection/invalidation, spread
   and daily-loss blocks, order failures, attached protection, and time exits.
   Verify order volume and stop levels on demo before any later use.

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
