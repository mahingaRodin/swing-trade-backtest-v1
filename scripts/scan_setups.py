"""
scripts/scan_setups.py

Scans an ENTIRE historical CSV for every occurrence of the swing setup:
  confirmed swing leg and structure -> EMA/Fibonacci location ->
  two-or-more candle pullback and swing retest -> engulfing confirmation ->
  next-open entry -> structural SL and 1:2 R target.

For every match, it also plays the trade forward bar-by-bar to see whether
SL or TP was hit first (or neither, within a time-stop window), and prints
a summary: win rate, average R, expectancy. This IS a real backtest, in
the sense of "what would have happened" -- it is NOT evidence the strategy
is profitable going forward. Read the numbers as a starting hypothesis
test, not a verdict.

Usage:
    python scripts/scan_setups.py --file t-view_data_v2.csv
"""

import argparse
import sys
import os

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pandas as pd
from quant.data import load_newApp_csv
from quant.swings import detect_swings
from quant.fibonacci import fib_levels, zone
from quant.levels import find_levels, atr
from quant.patterns import retracement_run, is_confirmation
from quant.config import load_config


def levels_known_at(df, c, swing_n, tolerance_atr_mult):
    """Support/resistance levels using only swings confirmed by the close of bar c."""
    hist = df.iloc[:c + 1].copy()
    unknown = [hist.columns.get_loc("swing_high"), hist.columns.get_loc("swing_low")]
    hist.iloc[-swing_n:, unknown] = False      # last n bars: pivots not confirmed yet
    return find_levels(hist, tolerance_atr_mult=tolerance_atr_mult)


def leg_confirmed_by(swings_list, cutoff_idx):
    """Latest confirmed alternating swing-high/swing-low pair, using only
    swing points whose original index <= cutoff_idx (i.e. known by then)."""
    known = [s for s in swings_list if s["idx"] <= cutoff_idx]
    if len(known) < 2:
        return None
    last = known[-1]
    for i in range(len(known) - 2, -1, -1):
        prev = known[i]
        if prev["kind"] != last["kind"]:
            direction = "up" if last["kind"] == "high" else "down"
            return {
                "direction": direction,
                "start_price": prev["price"],
                "end_price": last["price"],
                "start_idx": prev["idx"],
                "end_idx": last["idx"],
            }
    return None


def latest_two_swing_prices(swings_list, cutoff_idx, kind):
    """Return the latest and previous swing prices of one kind known at cutoff."""
    known = [
        swing["price"] for swing in swings_list
        if swing["idx"] <= cutoff_idx and swing["kind"] == kind
    ]
    if len(known) < 2:
        return None
    return known[-1], known[-2]


def has_swing_structure(swings_list, cutoff_idx, direction):
    """Require higher highs/lows for buys or lower highs/lows for sells."""
    highs = latest_two_swing_prices(swings_list, cutoff_idx, "high")
    lows = latest_two_swing_prices(swings_list, cutoff_idx, "low")
    if highs is None or lows is None:
        return False
    latest_high, previous_high = highs
    latest_low, previous_low = lows
    if direction == "buy":
        return latest_high > previous_high and latest_low > previous_low
    return latest_high < previous_high and latest_low < previous_low


def pullback_retests_level(direction, pullback_extreme, level, tolerance):
    """Require a near-test of the prior swing level without crossing it."""
    if pullback_extreme is None or level is None:
        return False
    if direction == "buy":
        return level <= pullback_extreme <= level + tolerance
    return level - tolerance <= pullback_extreme <= level


def simulate_outcome(df, entry_idx, entry, stop, target, direction, max_bars=60,
                      slippage_price=0.0, fee_pct=0.0):
    """
    Walk forward from entry_idx, applying slippage on both fills and a
    round-trip fee, both expressed back in R terms so they're comparable
    across trades of different price distances.

    slippage_price: fixed price units of adverse slippage, applied once on
                     entry and once on the exit fill (worst case: both directions).
    fee_pct:         fraction (e.g. 0.0002 = 0.02%) of notional, charged on
                     BOTH the entry and the exit -- a full round trip.

    Returns ('WIN'|'LOSS'|'TIME_STOP'|'OPEN', R_multiple_after_costs, bars_held).
    """
    risk = abs(entry - stop)
    if risk == 0:
        return "SKIP", 0.0, 0

    # entry fill is worse than the signal price by slippage_price
    entry_filled = entry + slippage_price if direction == "buy" else entry - slippage_price
    fee_r = (entry_filled * fee_pct * 2) / risk  # both legs charged, converted to R

    bars_available = max(0, min(max_bars, len(df) - entry_idx))
    for k in range(entry_idx, entry_idx + bars_available):
        bar = df.iloc[k]
        if direction == "buy":
            if bar["low"] <= stop:
                exit_filled = stop - slippage_price
                r = (exit_filled - entry_filled) / risk - fee_r
                return "LOSS", r, k - entry_idx
            if bar["high"] >= target:
                exit_filled = target - slippage_price
                r = (exit_filled - entry_filled) / risk - fee_r
                return "WIN", r, k - entry_idx
        else:
            if bar["high"] >= stop:
                exit_filled = stop + slippage_price
                r = (entry_filled - exit_filled) / risk - fee_r
                return "LOSS", r, k - entry_idx
            if bar["low"] <= target:
                exit_filled = target + slippage_price
                r = (entry_filled - exit_filled) / risk - fee_r
                return "WIN", r, k - entry_idx

    if bars_available < max_bars:
        return "OPEN", 0.0, bars_available

    close = df.iloc[entry_idx + max_bars - 1]["close"]
    if direction == "buy":
        exit_filled = close - slippage_price
        r = (exit_filled - entry_filled) / risk - fee_r
    else:
        exit_filled = close + slippage_price
        r = (entry_filled - exit_filled) / risk - fee_r
    return "TIME_STOP", r, max_bars


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default=None, help="Path to a YAML config (e.g. config/base.yaml) -- "
                                                          "sets defaults for the flags below, which can still "
                                                          "be overridden individually on the command line.")
    parser.add_argument("--file", required=True)
    parser.add_argument("--swing-n", type=int, default=5)
    parser.add_argument("--sl-buffer-atr", type=float, default=0.25)
    parser.add_argument("--sl-tolerance-atr", type=float, default=0.15,
                         help="Support/resistance clustering tolerance, in ATR multiples")
    parser.add_argument("--retest-tolerance-atr", type=float, default=0.15,
                        help="Maximum distance from the prior swing level, in ATR multiples")
    parser.add_argument("--ema-period", type=int, default=50)
    parser.add_argument("--min-retracement-candles", type=int, default=2)
    parser.add_argument("--rr-target", type=float, default=2.0, help="Reward:risk multiple for TP")
    parser.add_argument("--max-hold-bars", type=int, default=60)
    parser.add_argument("--slippage-price", type=float, default=0.0,
                         help="Adverse slippage in raw price units, e.g. 0.0002 for GBPUSD ~2 pips")
    parser.add_argument("--fee-pct", type=float, default=0.0,
                         help="Fee as a fraction of notional PER SIDE, e.g. 0.0002 for 0.02%%")
    parser.add_argument("--out", default="research/scan_results.csv")
    parser.add_argument("--start-date", default=None, help="Only use bars from this date onward (YYYY-MM-DD)")
    parser.add_argument("--end-date", default=None, help="Only use bars up to this date (YYYY-MM-DD)")

    # two-pass parse: if --config is given, its values become the defaults,
    # then any flags explicitly passed on the command line still win.
    known_args, _ = parser.parse_known_args()
    if known_args.config:
        cfg = load_config(known_args.config)
        key_map = {  # yaml key -> argparse dest
            "swing_n": "swing_n", "sl_buffer_atr": "sl_buffer_atr",
            "sl_tolerance_atr": "sl_tolerance_atr", "rr_target": "rr_target",
            "retest_tolerance_atr": "retest_tolerance_atr", "ema_period": "ema_period",
            "min_retracement_candles": "min_retracement_candles",
            "max_hold_bars": "max_hold_bars", "slippage_price": "slippage_price",
            "fee_pct": "fee_pct",
        }
        defaults = {key_map[k]: v for k, v in cfg.items() if k in key_map}
        parser.set_defaults(**defaults)

    args = parser.parse_args()
    if args.ema_period < 1:
        parser.error("--ema-period must be at least 1")
    if args.min_retracement_candles < 1:
        parser.error("--min-retracement-candles must be at least 1")
    if args.retest_tolerance_atr < 0:
        parser.error("--retest-tolerance-atr must be non-negative")

    df = load_newApp_csv(args.file)
    if args.start_date:
        df = df[df.index >= pd.Timestamp(args.start_date, tz="UTC")]
    if args.end_date:
        df = df[df.index <= pd.Timestamp(args.end_date, tz="UTC")]
    df = detect_swings(df, n=args.swing_n)
    atr_series = atr(df)
    ema_series = df["close"].ewm(span=args.ema_period, adjust=False).mean()

    swings_list = []
    for i, (ts, row) in enumerate(df.iterrows()):
        if row["swing_high"]:
            swings_list.append({"idx": i, "kind": "high", "price": row["high"], "time": ts})
        if row["swing_low"]:
            swings_list.append({"idx": i, "kind": "low", "price": row["low"], "time": ts})

    results = []
    for c in range(args.swing_n + 4, len(df) - 1):
        cutoff = c - args.swing_n  # swings are only "known" n bars after they occur
        leg = leg_confirmed_by(swings_list, cutoff)
        if leg is None:
            continue

        direction = "buy" if leg["direction"] == "up" else "sell"
        want_retracement_kind = "bearish" if direction == "buy" else "bullish"

        retracement_count, pullback_extreme = retracement_run(
            df, c, want_retracement_kind
        )
        if retracement_count < args.min_retracement_candles:
            continue
        if not is_confirmation(df, c, direction):
            continue
        if not has_swing_structure(swings_list, cutoff, direction):
            continue
        ema_value = ema_series.iloc[c]
        if direction == "buy" and df["close"].iloc[c] >= ema_value:
            continue
        if direction == "sell" and df["close"].iloc[c] <= ema_value:
            continue

        current_atr = atr_series.iloc[c] if pd.notna(atr_series.iloc[c]) else df["close"].iloc[:c+1].std() * 0.01
        swing_kind = "low" if direction == "buy" else "high"
        prior_swings = latest_two_swing_prices(swings_list, cutoff, swing_kind)
        prior_swing_level = prior_swings[0] if prior_swings is not None else None
        if not pullback_retests_level(
            direction,
            pullback_extreme,
            prior_swing_level,
            current_atr * args.retest_tolerance_atr,
        ):
            continue

        levels = fib_levels(leg)
        retracement_close = df.iloc[c - 1]["close"]
        if zone(levels, retracement_close, leg["direction"]) != ("discount" if direction == "buy" else "premium"):
            continue

        entry_idx = c + 1
        entry = df.iloc[entry_idx]["open"]
        sr_levels = levels_known_at(df, c, args.swing_n, args.sl_tolerance_atr)

        if direction == "buy":
            supports = [l["price"] for l in sr_levels if l["kind"] == "support" and l["price"] < entry]
            if not supports:
                continue
            stop = max(supports) - current_atr * args.sl_buffer_atr
            risk = entry - stop
            if risk <= 0:
                continue
            target = entry + args.rr_target * risk
        else:
            resistances = [l["price"] for l in sr_levels if l["kind"] == "resistance" and l["price"] > entry]
            if not resistances:
                continue
            stop = min(resistances) + current_atr * args.sl_buffer_atr
            risk = stop - entry
            if risk <= 0:
                continue
            target = entry - args.rr_target * risk

        outcome, r_multiple, bars_held = simulate_outcome(
            df, entry_idx, entry, stop, target, direction, max_bars=args.max_hold_bars,
            slippage_price=args.slippage_price, fee_pct=args.fee_pct
        )
        if outcome == "SKIP":
            continue

        results.append({
            "confirmation_time": df.index[c],
            "direction": direction,
            "entry": entry,
            "stop": stop,
            "target": target,
            "risk_price": risk,
            "outcome": outcome,
            "r_multiple": r_multiple,
            "bars_held": bars_held,
        })

    out_df = pd.DataFrame(results)
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    out_df.to_csv(args.out, index=False)

    print("=" * 60)
    print(f"Scanned {len(df)} bars, found {len(out_df)} setups matching the rules.")
    if len(out_df) == 0:
        print("No setups found -- try a different --swing-n or check the rule logic against a manual example.")
        return

    closed = out_df[out_df["outcome"].isin(["WIN", "LOSS", "TIME_STOP"])]
    wins = closed[closed["r_multiple"] > 0]
    losses = closed[closed["r_multiple"] < 0]
    target_wins = closed[closed["outcome"] == "WIN"]
    stop_losses = closed[closed["outcome"] == "LOSS"]
    time_stops = closed[closed["outcome"] == "TIME_STOP"]
    still_open = out_df[out_df["outcome"] == "OPEN"]

    win_rate = len(wins) / len(closed) if len(closed) else float("nan")
    avg_r = closed["r_multiple"].mean() if len(closed) else float("nan")
    avg_win_r = wins["r_multiple"].mean() if len(wins) else float("nan")
    avg_loss_r = losses["r_multiple"].mean() if len(losses) else float("nan")
    expectancy = avg_r
    gross_profit = wins["r_multiple"].sum()
    gross_loss = abs(losses["r_multiple"].sum())
    profit_factor = gross_profit / gross_loss if gross_loss else float("inf")

    print(f"By direction: {out_df['direction'].value_counts().to_dict()}")
    print(f"Closed trades: {len(closed)}  (target hits: {len(target_wins)}, "
          f"stop hits: {len(stop_losses)}, time-stops: {len(time_stops)}, "
          f"incomplete: {len(still_open)})")
    print(f"Win rate (positive net R): {win_rate:.1%}")
    print(f"Avg R (closed trades): {avg_r:.2f}")
    print(f"Avg win / loss: {avg_win_r:.2f}R / {avg_loss_r:.2f}R")
    print(f"Profit factor: {profit_factor:.2f}")
    print(f"Expectancy: {expectancy:.2f}R per trade")
    print()
    print(f"Full trade log written to: {args.out}")
    print()
    print(f"Assumptions: slippage={args.slippage_price}, fee={args.fee_pct:.4%} per side, "
          f"SL buffer={args.sl_buffer_atr}x ATR, R:R target={args.rr_target}.")
    print("Reminder: this is what these exact rules did on this exact historical "
          "file, under these assumptions. It is not a claim about future performance.")


if __name__ == "__main__":
    main()
