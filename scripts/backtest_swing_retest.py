"""Audit local OHLC data and backtest the cTrader research entry models."""

from __future__ import annotations

import argparse
from dataclasses import asdict

import json
import logging
import math
from pathlib import Path
import re
import sys
from typing import Any

import numpy as np
import pandas as pd

sys.path.append(str(Path(__file__).resolve().parents[1]))

from quant.breakout_reclaim import BREAKOUT_LOOKBACK, RECLAIM_WINDOW, generate_breakout_signals
from quant.daily_range_rejection import (
    MINIMUM_NET_REWARD_RISK,
    STRUCTURE_TARGET_DAILY_BARS,
    generate_daily_range_rejection_signals,
)
from quant.data import DataConfig, clean_ohlcv
from quant.rsi_pullback import RSI_OVERBOUGHT, RSI_OVERSOLD, RSI_PERIOD, generate_rsi_pullback_signals
from quant.swing_retest import (
    ExecutionConfig,
    RetestConfig,
    backtest_signals,
    generate_signals,
    summarize_trades,
)


def _column_name(raw: str) -> str:
    return raw.strip().lower()


def _parse_timestamps(values: pd.Series, unit: str, naive_timezone: str) -> tuple[pd.Series, str]:
    numeric = pd.to_numeric(values, errors="coerce")
    is_numeric = numeric.notna().all()
    chosen_unit = unit
    if unit == "auto":
        if is_numeric:
            magnitude = float(numeric.abs().median())
            chosen_unit = "s" if magnitude < 1e11 else "ms" if magnitude < 1e14 else "ns"
        else:
            chosen_unit = "iso"

    if chosen_unit in {"s", "ms", "ns"}:
        parsed = pd.to_datetime(numeric, unit=chosen_unit, errors="coerce", utc=True)
    elif chosen_unit == "iso":
        parsed = pd.to_datetime(values, errors="coerce")
        if getattr(parsed.dt, "tz", None) is None:
            parsed = parsed.dt.tz_localize(naive_timezone, ambiguous="NaT", nonexistent="NaT")
        parsed = parsed.dt.tz_convert("UTC")
    else:
        raise ValueError(f"Unsupported timestamp unit {chosen_unit!r}.")
    return parsed, chosen_unit


def _utc_bound(value: str, timezone: str) -> pd.Timestamp:
    timestamp = pd.Timestamp(value)
    if timestamp.tzinfo is None:
        timestamp = timestamp.tz_localize(timezone)
    return timestamp.tz_convert("UTC")


def load_bars(args: argparse.Namespace) -> tuple[pd.DataFrame, dict[str, Any]]:
    source = Path(args.file)
    if not source.is_file():
        raise FileNotFoundError(f"OHLC CSV does not exist: {source}")
    raw = pd.read_csv(source)
    if raw.empty:
        raise ValueError(f"OHLC CSV has no rows: {source}")
    rows_in_source = len(raw)
    normalized = {_column_name(column): column for column in raw.columns}
    mapping = {
        "timestamp": args.timestamp_column,
        "open": args.open_column,
        "high": args.high_column,
        "low": args.low_column,
        "close": args.close_column,
    }
    if args.volume_column:
        mapping["volume"] = args.volume_column
    missing = [target for target, source_name in mapping.items()
               if target != "volume" and _column_name(source_name) not in normalized]
    if missing:
        raise ValueError(
            f"Missing required mapped columns {missing}; CSV columns are {list(raw.columns)}."
        )

    prepared = pd.DataFrame()
    time_values = raw[normalized[_column_name(args.timestamp_column)]]
    timestamps, timestamp_unit = _parse_timestamps(
        time_values, args.timestamp_unit, args.input_timezone
    )
    prepared["timestamp"] = timestamps
    for target in ("open", "high", "low", "close"):
        source_column = normalized[_column_name(mapping[target])]
        prepared[target] = pd.to_numeric(raw[source_column], errors="coerce")
    volume_source = normalized.get(_column_name(args.volume_column)) if args.volume_column else None
    if volume_source is not None:
        prepared["volume"] = pd.to_numeric(raw[volume_source], errors="coerce")

    invalid_time = prepared["timestamp"].isna()
    skipped_timestamp_rows = int(invalid_time.sum())
    prepared = prepared.loc[~invalid_time].copy()
    timeframe = args.timeframe.strip().lower()
    if not re.fullmatch(r"\d+(m|h|d|w)", timeframe):
        raise ValueError("Timeframe must use a supported form such as 4h, 1d, or 30m.")
    timeframe_minutes = int(timeframe[:-1]) * {
        "m": 1, "h": 60, "d": 1440, "w": 10080
    }[timeframe[-1]]
    if timeframe_minutes < 1:
        raise ValueError("Timeframe must be positive.")
    pandas_timeframe = (
        f"{timeframe_minutes}min" if timeframe_minutes < 60
        else f"{timeframe_minutes // 60}h" if timeframe_minutes % 60 == 0
        else f"{timeframe_minutes}min"
    )

    cleaner = DataConfig(
        timestamp_col="timestamp",
        required_columns=("open", "high", "low", "close"),
        timezone="UTC",
        gap_factor=args.gap_factor,
        expect_24_7=args.expect_24_7,
        duplicate_keep="last",
    )
    bars, quality = clean_ohlcv(
        prepared,
        timeframe=pandas_timeframe,
        config=cleaner,
    )
    quality.source = str(source.resolve())
    quality.log_summary()

    if bars.empty:
        raise ValueError("No valid bars remain after cleaning.")

    quality_output = {
        "source": str(source.resolve()),
        "declared_symbol": args.symbol,
        "declared_timeframe": timeframe,
        "timestamps_represent": args.timestamp_semantics,
        "input_timezone_for_naive_values": args.input_timezone,
        "timestamp_unit_used": timestamp_unit,
        "first_timestamp_utc": bars.index[0].isoformat(),
        "last_timestamp_utc": bars.index[-1].isoformat(),
        "rows_in_source": rows_in_source,
        "rows_with_valid_timestamps": quality.n_rows_loaded,
        "rows_after_cleaning": quality.n_rows_final,
        "rows_skipped_invalid_timestamp": skipped_timestamp_rows,
        "duplicate_rows_dropped": quality.n_duplicates_dropped,
        "invalid_ohlc_rows_dropped": quality.n_invalid_ohlc_dropped,
        "irregular_intervals_reported": [
            {
                "left": gap.left_timestamp.isoformat(),
                "right": gap.right_timestamp.isoformat(),
                "actual_seconds": gap.actual_delta.total_seconds(),
                "estimated_missing_bars": gap.missing_bars_estimate,
            }
            for gap in quality.gaps
        ],
        "data_messages": quality.messages,
    }
    return bars, quality_output


def _json_safe(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating, float)):
        if not math.isfinite(float(value)):
            return None
        return float(value)
    if isinstance(value, (pd.Timestamp,)):
        return value.isoformat()
    if pd.isna(value):
        return None
    return value


def _write_json(path: Path, value: Any) -> None:
    path.write_text(
        json.dumps(_json_safe(value), indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )


def _group_metrics(trades: pd.DataFrame, column: str) -> pd.DataFrame:
    if trades.empty:
        return pd.DataFrame(columns=[column, "trades", "wins", "losses", "net_pnl", "profit_factor"])
    closed = trades[trades["exit_reason"] != "OPEN_AT_DATA_END"].copy()
    if closed.empty:
        return pd.DataFrame(columns=[column, "trades", "wins", "losses", "net_pnl", "profit_factor"])
    results = []
    for key, group in closed.groupby(column):
        pnl = group["net_pnl"].astype(float)
        wins = pnl[pnl > 0]
        losses = pnl[pnl < 0]
        gross_loss = abs(float(losses.sum()))
        results.append({
            column: key,
            "trades": int(len(group)),
            "wins": int(len(wins)),
            "losses": int(len(losses)),
            "net_pnl": float(pnl.sum()),
            "profit_factor": float(wins.sum() / gross_loss) if gross_loss else math.inf,
        })
    return pd.DataFrame(results)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--file", required=True, help="Local CSV file; no data is downloaded.")
    parser.add_argument("--symbol", default="BITSTAMP:GBPUSD", help="User-confirmed dataset label.")
    parser.add_argument("--timeframe", default="4h", help="User-confirmed bar size, e.g. 4h.")
    parser.add_argument("--timestamp-column", default="time")
    parser.add_argument("--open-column", default="open")
    parser.add_argument("--high-column", default="high")
    parser.add_argument("--low-column", default="low")
    parser.add_argument("--close-column", default="close")
    parser.add_argument("--volume-column", default="Volume", help="Use an empty string when absent.")
    parser.add_argument("--timestamp-unit", choices=("auto", "s", "ms", "ns", "iso"), default="auto")
    parser.add_argument("--input-timezone", default="UTC", help="Timezone for naive timestamps.")
    parser.add_argument("--timestamp-semantics", choices=("bar_open", "bar_close"), default="bar_open")
    parser.add_argument("--gap-factor", type=float, default=1.5)
    parser.add_argument("--expect-24-7", action="store_true", help="Treat weekends as expected trading intervals.")
    parser.add_argument("--start", help="Inclusive signal date/time; naive values use the input timezone.")
    parser.add_argument("--end", help="Inclusive signal date/time; naive values use the input timezone.")
    parser.add_argument("--data-end", help="Exclusive price-data cutoff, including trade exits.")
    parser.add_argument(
        "--entry-model",
        choices=("swing_retest", "breakout_reclaim", "rsi_pullback", "daily_range_rejection", "daily_range_target"),
        default="swing_retest",
    )

    parser.add_argument("--swing-bars", type=int, default=5)
    parser.add_argument("--ema-period", type=int, default=50)
    parser.add_argument("--atr-period", type=int, default=14)
    parser.add_argument("--higher-timeframe-ema-period", type=int, default=50)
    parser.add_argument(
        "--require-higher-timeframe-trend",
        action=argparse.BooleanOptionalAction,
        default=True,
    )
    parser.add_argument(
        "--require-higher-timeframe-slope",
        action=argparse.BooleanOptionalAction,
        default=True,
    )
    parser.add_argument("--minimum-confirmation-body-atr", type=float, default=0.25)
    parser.add_argument("--minimum-confirmation-ema-distance-atr", type=float, default=0.10)
    parser.add_argument("--minimum-pullback-candles", type=int, default=2)
    parser.add_argument("--maximum-bars-to-bounce", type=int, default=50)
    parser.add_argument("--maximum-bars-to-retest", type=int, default=50)
    parser.add_argument("--maximum-bars-to-confirmation", type=int, default=20)
    parser.add_argument("--retest-mode", choices=("range_intersects", "body_intersects", "close_in_zone"),
                        default="range_intersects")
    parser.add_argument("--allow-confirmation-on-retest-bar", action="store_true")
    parser.add_argument("--invalidate-on-ema-cross", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--allow-longs", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--allow-shorts", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--cancel-on-opposite-setup", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--allow-multiple-setups", action="store_true")
    parser.add_argument("--allow-reentry-from-setup", action="store_true")
    parser.add_argument("--stop-buffer-atr", type=float, default=0.75)
    parser.add_argument("--stop-method", choices=("swing_zone_buffer", "atr"), default="swing_zone_buffer")
    parser.add_argument("--atr-stop-multiplier", type=float, default=1.5)
    parser.add_argument("--exit-method", choices=("fixed_r", "opposite_signal"), default="fixed_r")
    parser.add_argument("--target-r", type=float, default=2.0)
    parser.add_argument("--maximum-hold-bars", type=int, default=60)

    parser.add_argument("--starting-balance", type=float, default=10_000.0)
    parser.add_argument("--account-currency", default="USD")
    parser.add_argument("--quote-currency", default="USD")
    parser.add_argument("--risk-percent", type=float, default=1.0)
    parser.add_argument("--pip-size", type=float, default=0.0001)
    parser.add_argument("--full-spread-pips", type=float, default=1.0)
    parser.add_argument("--slippage-price-per-fill", type=float, default=0.0002)
    parser.add_argument("--commission-percent-per-side", type=float, default=0.02)
    parser.add_argument("--minimum-volume", type=float, default=1_000.0)
    parser.add_argument("--maximum-volume", type=float, default=1_000_000.0)
    parser.add_argument("--volume-step", type=float, default=1_000.0)
    parser.add_argument("--maximum-concurrent-positions", type=int, default=1)
    parser.add_argument("--maximum-daily-loss-percent", type=float, default=2.0)
    parser.add_argument("--maximum-spread-pips", type=float, default=1.0)
    parser.add_argument("--disable-new-entries", action="store_true")
    parser.add_argument("--out-dir", default="research/swing_retest_backtest")
    return parser


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    args = build_parser().parse_args()
    if args.gap_factor <= 0:
        raise SystemExit("--gap-factor must be positive.")
    bars, quality = load_bars(args)
    data_end = _utc_bound(args.data_end, args.input_timezone) if args.data_end else None
    if data_end is not None:
        bars = bars.loc[bars.index < data_end]
        if bars.empty:
            raise SystemExit("--data-end excludes all price data.")
    strategy = RetestConfig(
        swing_bars=args.swing_bars,
        ema_period=args.ema_period,
        atr_period=args.atr_period,
        minimum_pullback_candles=args.minimum_pullback_candles,
        maximum_bars_to_bounce=args.maximum_bars_to_bounce,
        maximum_bars_to_retest=args.maximum_bars_to_retest,
        maximum_bars_to_confirmation=args.maximum_bars_to_confirmation,
        retest_mode=args.retest_mode,
        allow_confirmation_on_retest_bar=args.allow_confirmation_on_retest_bar,
        invalidate_on_ema_cross=args.invalidate_on_ema_cross,
        allow_longs=args.allow_longs,
        allow_shorts=args.allow_shorts,
        cancel_on_opposite_setup=args.cancel_on_opposite_setup,
        allow_multiple_setups=args.allow_multiple_setups,
        allow_reentry_from_setup=args.allow_reentry_from_setup,
        higher_timeframe_ema_period=args.higher_timeframe_ema_period,
        require_higher_timeframe_trend=args.require_higher_timeframe_trend,
        require_higher_timeframe_slope=args.require_higher_timeframe_slope,
        minimum_confirmation_body_atr=args.minimum_confirmation_body_atr,
        minimum_confirmation_ema_distance_atr=args.minimum_confirmation_ema_distance_atr,
        stop_method=args.stop_method,
        stop_buffer_atr=args.stop_buffer_atr,
        atr_stop_multiplier=args.atr_stop_multiplier,
        exit_method=args.exit_method,
        target_r=args.target_r,
        maximum_hold_bars=args.maximum_hold_bars,
    )
    execution = ExecutionConfig(
        starting_balance=args.starting_balance,
        account_currency=args.account_currency,
        quote_currency=args.quote_currency,
        risk_percent=args.risk_percent,
        pip_size=args.pip_size,
        full_spread_pips=args.full_spread_pips,
        slippage_price_per_fill=args.slippage_price_per_fill,
        commission_percent_per_side=args.commission_percent_per_side,
        minimum_volume=args.minimum_volume,
        maximum_volume=args.maximum_volume,
        volume_step=args.volume_step,
        maximum_concurrent_positions=args.maximum_concurrent_positions,
        maximum_daily_loss_percent=args.maximum_daily_loss_percent,
        maximum_spread_pips=args.maximum_spread_pips,
        disable_new_entries=args.disable_new_entries,
    )
    if args.entry_model != "swing_retest":
        if quality["declared_timeframe"] != "4h" or args.timestamp_semantics != "bar_open":
            raise SystemExit(f"{args.entry_model} requires 4h bars with open timestamps.")
    model_parameters = {}
    if args.entry_model == "breakout_reclaim":
        signals, setup_log = generate_breakout_signals(bars, strategy)
        model_parameters = {
            "breakout_lookback": BREAKOUT_LOOKBACK,
            "reclaim_window": RECLAIM_WINDOW,
        }
    elif args.entry_model == "rsi_pullback":
        signals, setup_log = generate_rsi_pullback_signals(bars, strategy)
        model_parameters = {
            "rsi_period": RSI_PERIOD, "rsi_oversold": RSI_OVERSOLD, "rsi_overbought": RSI_OVERBOUGHT,
        }
    elif args.entry_model in ("daily_range_rejection", "daily_range_target"):
        use_structure_target = args.entry_model == "daily_range_target"
        if use_structure_target and (strategy.stop_method != "swing_zone_buffer" or strategy.exit_method != "fixed_r"):
            raise SystemExit("daily_range_target requires --stop-method swing_zone_buffer and --exit-method fixed_r.")
        signals, setup_log = generate_daily_range_rejection_signals(
            bars, strategy, use_structure_target=use_structure_target,
        )
        model_parameters = {
            "reference_range": "previous completed D1 high and low",
            "maximum_signals_per_direction_per_reference_day": 1,
        }
        if use_structure_target:
            model_parameters.update(
                structure_target_daily_bars=STRUCTURE_TARGET_DAILY_BARS,
                minimum_net_reward_risk=MINIMUM_NET_REWARD_RISK,
            )
    else:
        signals, setup_log = generate_signals(bars, strategy)
    start = _utc_bound(args.start, args.input_timezone) if args.start else None
    end = _utc_bound(args.end, args.input_timezone) if args.end else None
    if start is not None and end is not None and start > end:
        raise SystemExit("--start must be earlier than or equal to --end.")
    if start is not None or end is not None:
        signals = [
            signal for signal in signals
            if (start is None or signal["signal_time"] >= start)
            and (end is None or signal["signal_time"] <= end)
        ]
        if not setup_log.empty:
            event_times = pd.to_datetime(setup_log["event_time"], utc=True)
            selected_events = pd.Series(True, index=setup_log.index)
            if start is not None:
                selected_events &= event_times >= start
            if end is not None:
                selected_events &= event_times <= end
            setup_log = setup_log.loc[selected_events].copy()
    trades, execution_log, equity = backtest_signals(bars, signals, strategy, execution)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    complete_setup_log = pd.concat([setup_log, execution_log], ignore_index=True, sort=False)
    trades.to_csv(out_dir / "trades.csv", index=False)
    complete_setup_log.to_csv(out_dir / "setup_log.csv", index=False)
    equity.to_csv(out_dir / "equity_curve.csv", index=False)
    if not equity.empty:
        equity.loc[:, ["timestamp", "drawdown"]].to_csv(out_dir / "drawdown.csv", index=False)

    summary = summarize_trades(trades, equity)
    summary.update({
        "signal_count": len(signals),
        "entry_model": args.entry_model,
        "setup_log_rows": len(complete_setup_log),
        "data_symbol_label": args.symbol,
        "timeframe": args.timeframe,
    })
    _write_json(out_dir / "summary.json", summary)
    _write_json(out_dir / "data_quality.json", quality)
    _write_json(out_dir / "assumptions.json", {
        "strategy": asdict(strategy),
        "entry_model": args.entry_model,
        "signal_start_inclusive": start,
        "signal_end_inclusive": end,
        "data_end_exclusive": data_end,
        **model_parameters,
        "execution": asdict(execution),
        "data": quality,
        "position_sizing": (
            "GBP/USD USD-account approximation: risk budget divided by stop "
            "distance plus modeled spread, slippage and round-trip commission; "
            "volume rounded down to configured units/step."
        ),
        "timestamp_semantics": args.timestamp_semantics,
        "execution_model": "mid OHLC with half-spread/slippage on each fill; stop wins if both stop and target touch in one bar",
        "daily_loss_guard": "blocks new entries after close-to-close marked equity breaches the UTC-day threshold; does not force-close open trades",
        "symbol_contract_assumption": "volume is GBP units and quote/account currency are both USD; other currency conversion is not modeled",
        "limitations": [
            "The local data vendor may differ from cTrader's broker feed.",
            "No historical bid/ask series, financing, partial fills, or intrabar ordering is present in OHLC.",
            "An open position at the data end is marked to market, not counted as a closed trade.",
            "The strategy is research software and has no demonstrated predictive edge.",
        ],
    })
    closed = trades[trades["exit_reason"] != "OPEN_AT_DATA_END"] if not trades.empty else trades
    if not closed.empty:
        year_data = closed.copy()
        year_data["year"] = pd.to_datetime(year_data["entry_time"], utc=True).dt.year
        _group_metrics(year_data, "year").to_csv(out_dir / "summary_by_year.csv", index=False)
        _group_metrics(closed, "direction").to_csv(out_dir / "summary_by_direction.csv", index=False)
    else:
        pd.DataFrame(columns=["year", "trades", "wins", "losses", "net_pnl", "profit_factor"]).to_csv(
            out_dir / "summary_by_year.csv", index=False
        )
        _group_metrics(closed, "direction").to_csv(out_dir / "summary_by_direction.csv", index=False)

    print(json.dumps(_json_safe(summary), indent=2, allow_nan=False))
    print(f"\nOutputs written to: {out_dir.resolve()}")
    print("Inspect data_quality.json, assumptions.json and setup_log.csv before interpreting metrics.")


if __name__ == "__main__":
    main()
