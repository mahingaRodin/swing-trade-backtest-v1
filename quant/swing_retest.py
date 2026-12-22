"""Causal swing-pullback-retest signals and cost-aware historical simulation."""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class RetestConfig:
    swing_bars: int = 5
    ema_period: int = 50
    atr_period: int = 14
    minimum_pullback_candles: int = 2
    maximum_bars_to_bounce: int = 50
    maximum_bars_to_retest: int = 50
    maximum_bars_to_confirmation: int = 20
    retest_mode: str = "range_intersects"
    allow_confirmation_on_retest_bar: bool = False
    invalidate_on_ema_cross: bool = True
    allow_longs: bool = True
    allow_shorts: bool = True
    cancel_on_opposite_setup: bool = True
    allow_multiple_setups: bool = False
    allow_reentry_from_setup: bool = False
    higher_timeframe_ema_period: int = 50
    require_higher_timeframe_trend: bool = True
    require_higher_timeframe_slope: bool = True
    minimum_confirmation_body_atr: float = 0.25
    minimum_confirmation_ema_distance_atr: float = 0.10
    stop_method: str = "swing_zone_buffer"
    stop_buffer_atr: float = 0.75
    atr_stop_multiplier: float = 1.5
    exit_method: str = "fixed_r"
    target_r: float = 2.0
    maximum_hold_bars: int = 60
    protect_after_one_r: bool = False

    def validate(self) -> None:
        positive = {
            "swing_bars": self.swing_bars,
            "ema_period": self.ema_period,
            "atr_period": self.atr_period,
            "minimum_pullback_candles": self.minimum_pullback_candles,
            "maximum_bars_to_bounce": self.maximum_bars_to_bounce,
            "maximum_bars_to_retest": self.maximum_bars_to_retest,
            "maximum_bars_to_confirmation": self.maximum_bars_to_confirmation,
            "maximum_hold_bars": self.maximum_hold_bars,
            "higher_timeframe_ema_period": self.higher_timeframe_ema_period,
        }
        invalid = [name for name, value in positive.items() if value < 1]
        if invalid:
            raise ValueError(f"These settings must be positive: {', '.join(invalid)}")
        if self.stop_method not in {"swing_zone_buffer", "atr"}:
            raise ValueError("stop_method must be swing_zone_buffer or atr.")
        if self.exit_method not in {"fixed_r", "opposite_signal"}:
            raise ValueError("exit_method must be fixed_r or opposite_signal.")
        numeric = (
            self.stop_buffer_atr,
            self.atr_stop_multiplier,
            self.target_r,
            self.minimum_confirmation_body_atr,
            self.minimum_confirmation_ema_distance_atr,
        )
        if not all(math.isfinite(value) for value in numeric):
            raise ValueError("Stop buffers, ATR multiplier, and target R must be finite.")
        if (
            self.stop_buffer_atr < 0
            or self.atr_stop_multiplier <= 0
            or self.target_r <= 0
            or self.minimum_confirmation_body_atr < 0
            or self.minimum_confirmation_ema_distance_atr < 0
        ):
            raise ValueError("Stop buffers, ATR multiplier, and target R must be valid.")
        if self.retest_mode not in {"range_intersects", "body_intersects", "close_in_zone"}:
            raise ValueError("retest_mode must be range_intersects, body_intersects, or close_in_zone.")


def calculate_ema(values: pd.Series, period: int) -> pd.Series:
    """EMA with SMA seed, matching the cBot implementation."""
    data = values.to_numpy(dtype=float)
    result = np.full(len(data), np.nan)
    if len(data) < period:
        return pd.Series(result, index=values.index)
    result[period - 1] = float(np.mean(data[:period]))
    alpha = 2.0 / (period + 1.0)
    for index in range(period, len(data)):
        result[index] = alpha * data[index] + (1.0 - alpha) * result[index - 1]
    return pd.Series(result, index=values.index)


def calculate_wilder_atr(bars: pd.DataFrame, period: int) -> pd.Series:
    """Wilder-smoothed ATR with an SMA seed."""
    high = bars["high"].to_numpy(dtype=float)
    low = bars["low"].to_numpy(dtype=float)
    close = bars["close"].to_numpy(dtype=float)
    true_range = high - low
    if len(close) > 1:
        true_range[1:] = np.maximum.reduce(
            (high[1:] - low[1:], np.abs(high[1:] - close[:-1]), np.abs(low[1:] - close[:-1]))
        )
    result = np.full(len(close), np.nan)
    if len(close) < period:
        return pd.Series(result, index=bars.index)
    result[period - 1] = float(np.mean(true_range[:period]))
    for index in range(period, len(close)):
        result[index] = (result[index - 1] * (period - 1) + true_range[index]) / period
    return pd.Series(result, index=bars.index)


def calculate_higher_timeframe_trend(
    bars: pd.DataFrame,
    ema_period: int,
    require_slope: bool = False,
) -> pd.Series:
    """Return prior-completed-daily trend alignment for every H4 bar."""
    if ema_period < 1:
        raise ValueError("Higher-timeframe EMA period must be positive.")

    daily_close = bars["close"].resample("1D").last().dropna()
    daily_ema = calculate_ema(daily_close, ema_period)
    target_days = bars.index.normalize() - pd.Timedelta(days=1)
    prior_close = daily_close.reindex(target_days, method="ffill").to_numpy()
    prior_ema = daily_ema.reindex(target_days, method="ffill").to_numpy()
    previous_ema = daily_ema.shift(1).reindex(target_days, method="ffill").to_numpy()
    values = np.full(len(bars), "neutral", dtype=object)
    long_aligned = prior_close > prior_ema
    short_aligned = prior_close < prior_ema
    if require_slope:
        ema_slope = prior_ema - previous_ema
        long_aligned &= ema_slope > 0
        short_aligned &= ema_slope < 0
    values[long_aligned] = "long"
    values[short_aligned] = "short"
    return pd.Series(values, index=bars.index)


def is_swing_high(bars: pd.DataFrame, pivot_index: int, left: int, right: int) -> bool:
    if pivot_index - left < 0 or pivot_index + right >= len(bars):
        return False
    window = bars["high"].iloc[pivot_index - left:pivot_index + right + 1].to_numpy()
    value = float(bars["high"].iloc[pivot_index])
    return int(np.count_nonzero(window == value)) == 1 and value == float(np.max(window))


def is_swing_low(bars: pd.DataFrame, pivot_index: int, left: int, right: int) -> bool:
    if pivot_index - left < 0 or pivot_index + right >= len(bars):
        return False
    window = bars["low"].iloc[pivot_index - left:pivot_index + right + 1].to_numpy()
    value = float(bars["low"].iloc[pivot_index])
    return int(np.count_nonzero(window == value)) == 1 and value == float(np.min(window))


def candle_intersects_zone(bar: pd.Series, zone_bottom: float, zone_top: float, mode: str) -> bool:
    if mode == "range_intersects":
        return float(bar["low"]) <= zone_top and float(bar["high"]) >= zone_bottom
    if mode == "body_intersects":
        body_bottom = min(float(bar["open"]), float(bar["close"]))
        body_top = max(float(bar["open"]), float(bar["close"]))
        return body_bottom <= zone_top and body_top >= zone_bottom
    return zone_bottom <= float(bar["close"]) <= zone_top


def _setup_event(
    events: list[dict[str, Any]],
    setup: dict[str, Any],
    bars: pd.DataFrame,
    index: int,
    event: str,
    reason: str,
    **values: Any,
) -> None:
    events.append({
        "setup_id": setup["setup_id"],
        "direction": setup["direction"],
        "event": event,
        "reason": reason,
        "event_time": bars.index[index],
        "swing_index": setup["swing_index"],
        "bounce_index": setup.get("bounce_index"),
        "zone_bottom": setup.get("zone_bottom", np.nan),
        "zone_top": setup.get("zone_top", np.nan),
        **values,
    })


def generate_signals(
    bars: pd.DataFrame, config: RetestConfig
) -> tuple[list[dict[str, Any]], pd.DataFrame]:
    """Generate completed-bar signals and a stage-by-stage setup decision log."""
    config.validate()
    required = {"open", "high", "low", "close"}
    if not required.issubset(bars.columns):
        raise ValueError(f"Bars must contain {sorted(required)}.")
    if not isinstance(bars.index, pd.DatetimeIndex) or bars.index.tz is None:
        raise ValueError("Bars must have a timezone-aware DatetimeIndex.")
    if not bars.index.is_monotonic_increasing or bars.index.has_duplicates:
        raise ValueError("Bars must be chronologically sorted with unique timestamps.")

    ema = calculate_ema(bars["close"], config.ema_period)
    atr = calculate_wilder_atr(bars, config.atr_period)
    higher_trend = (
        calculate_higher_timeframe_trend(
            bars,
            config.higher_timeframe_ema_period,
            config.require_higher_timeframe_slope,
        )
        if config.require_higher_timeframe_trend
        else pd.Series("neutral", index=bars.index, dtype="object")
    )
    signals: list[dict[str, Any]] = []
    events: list[dict[str, Any]] = []
    pivots: list[dict[str, Any]] = []
    setups: list[dict[str, Any]] = []
    next_setup_id = 1

    def cancel_setup(setup: dict[str, Any], index: int, reason: str) -> None:
        setup["stage"] = "done"
        _setup_event(events, setup, bars, index, "invalidated", reason)

    for index in range(len(bars)):
        if index < config.swing_bars * 2:
            continue
        pivot_index = index - config.swing_bars
        new_pivots = []
        if is_swing_high(bars, pivot_index, config.swing_bars, config.swing_bars):
            new_pivots.append({
                "kind": "high", "index": pivot_index, "confirmed_at": index,
                "price": float(bars["high"].iloc[pivot_index]),
            })
        if is_swing_low(bars, pivot_index, config.swing_bars, config.swing_bars):
            new_pivots.append({
                "kind": "low", "index": pivot_index, "confirmed_at": index,
                "price": float(bars["low"].iloc[pivot_index]),
            })
        pivots.extend(new_pivots)

        # A newly confirmed pivot can seed a setup only when EMA direction agrees.
        for pivot in new_pivots:
            direction = "long" if pivot["kind"] == "high" else "short"
            enabled = config.allow_longs if direction == "long" else config.allow_shorts
            trend_ok = (
                not pd.isna(ema.iloc[index])
                and (bars["close"].iloc[index] > ema.iloc[index] if direction == "long"
                     else bars["close"].iloc[index] < ema.iloc[index])
            )
            higher_trend_ok = (
                not config.require_higher_timeframe_trend
                or higher_trend.iloc[index] == direction
            )
            if not enabled or not trend_ok or not higher_trend_ok:
                continue
            if config.cancel_on_opposite_setup:
                for existing in setups:
                    if existing["stage"] != "done" and existing["direction"] != direction:
                        cancel_setup(existing, index, "opposite_direction_setup")
            active = [setup for setup in setups if setup["stage"] != "done"]
            if active and not config.allow_multiple_setups:
                _setup_event(
                    events,
                    {"setup_id": f"S{next_setup_id:06d}", "direction": direction,
                     "swing_index": pivot["index"]},
                    bars, index, "rejected", "another_setup_is_active",
                )
                next_setup_id += 1
                continue

            setup = {
                "setup_id": f"S{next_setup_id:06d}",
                "direction": direction,
                "stage": "pullback",
                "swing_index": pivot["index"],
                "swing_confirmed_at": index,
                "last_processed_index": index,
                "pullback_count": 0,
                "pullback_qualified_at": None,
                "bounce_index": None,
                "bounce_confirmed_at": None,
                "zone_bottom": None,
                "zone_top": None,
                "retest_seen": False,
                "first_retest_index": None,
                "last_signal_index": None,
            }
            _setup_event(events, setup, bars, index, "candidate_created", "confirmed_swing")
            next_setup_id += 1

            # The right-hand pivot bars are known by confirmation time and can
            # legitimately count toward a pullback; no earlier signal is emitted.
            count = 0
            for scan_index in range(pivot["index"] + 1, index + 1):
                row = bars.iloc[scan_index]
                pullback = (
                    float(row["close"]) < float(row["open"])
                    if direction == "long"
                    else float(row["close"]) > float(row["open"])
                )
                count = count + 1 if pullback else 0
                setup["pullback_count"] = count
                if count == config.minimum_pullback_candles and setup["pullback_qualified_at"] is None:
                    setup["pullback_qualified_at"] = scan_index
            setup["last_processed_index"] = index
            if setup["pullback_qualified_at"] is not None:
                setup["stage"] = "bounce"
                _setup_event(events, setup, bars, index, "pullback_qualified", "minimum_consecutive_candles")
            setups.append(setup)

        for setup in list(setups):
            if setup["stage"] == "done":
                continue
            direction = setup["direction"]
            if index - setup["swing_index"] > config.maximum_bars_to_bounce and setup["stage"] in {"pullback", "bounce"}:
                cancel_setup(setup, index, "bounce_timeout")
                continue

            if setup["stage"] == "pullback" and index > setup["last_processed_index"]:
                row = bars.iloc[index]
                pullback = (
                    float(row["close"]) < float(row["open"])
                    if direction == "long"
                    else float(row["close"]) > float(row["open"])
                )
                setup["pullback_count"] = setup["pullback_count"] + 1 if pullback else 0
                if setup["pullback_count"] >= config.minimum_pullback_candles:
                    setup["pullback_qualified_at"] = index - config.minimum_pullback_candles + 1
                    setup["stage"] = "bounce"
                    _setup_event(events, setup, bars, index, "pullback_qualified", "minimum_consecutive_candles")
                setup["last_processed_index"] = index

            if setup["stage"] == "bounce":
                expected_kind = "low" if direction == "long" else "high"
                eligible = [
                    pivot for pivot in pivots
                    if pivot["kind"] == expected_kind
                    and pivot["index"] > setup["pullback_qualified_at"]
                    and pivot["confirmed_at"] <= index
                ]
                if eligible:
                    bounce = min(eligible, key=lambda value: value["index"])
                    pivot_bar = bars.iloc[bounce["index"]]
                    setup["bounce_index"] = bounce["index"]
                    setup["bounce_confirmed_at"] = bounce["confirmed_at"]
                    if direction == "long":
                        setup["zone_bottom"] = float(pivot_bar["low"])
                        setup["zone_top"] = max(float(pivot_bar["open"]), float(pivot_bar["close"]))
                    else:
                        setup["zone_bottom"] = min(float(pivot_bar["open"]), float(pivot_bar["close"]))
                        setup["zone_top"] = float(pivot_bar["high"])
                    setup["stage"] = "retest"
                    setup["zone_active_from"] = index + 1
                    _setup_event(
                        events, setup, bars, index, "bounce_confirmed",
                        "first_confirmed_swing_after_pullback",
                    )

            if setup["stage"] not in {"retest", "confirmation"} or index < setup["zone_active_from"]:
                continue

            row = bars.iloc[index]
            close = float(row["close"])
            ema_value = float(ema.iloc[index]) if not pd.isna(ema.iloc[index]) else math.nan
            invalidated = (
                close < setup["zone_bottom"] if direction == "long"
                else close > setup["zone_top"]
            )
            if invalidated:
                cancel_setup(setup, index, "close_beyond_retest_zone")
                continue
            ema_crossed = (
                close < ema_value if direction == "long"
                else close > ema_value
            ) if math.isfinite(ema_value) else False
            if config.invalidate_on_ema_cross and ema_crossed:
                cancel_setup(setup, index, "ema_invalidation")
                continue

            if index - setup["bounce_confirmed_at"] > config.maximum_bars_to_retest and not setup["retest_seen"]:
                cancel_setup(setup, index, "retest_timeout")
                continue
            if setup["retest_seen"] and index - setup["first_retest_index"] > config.maximum_bars_to_confirmation:
                cancel_setup(setup, index, "confirmation_timeout")
                continue

            retest = candle_intersects_zone(
                row, setup["zone_bottom"], setup["zone_top"], config.retest_mode
            )
            if retest and not setup["retest_seen"]:
                setup["retest_seen"] = True
                setup["first_retest_index"] = index
                setup["stage"] = "confirmation"
                _setup_event(events, setup, bars, index, "retest", config.retest_mode)

            if not setup["retest_seen"]:
                continue
            if index == setup["first_retest_index"] and not config.allow_confirmation_on_retest_bar:
                continue
            bullish = close > float(row["open"])
            bearish = close < float(row["open"])
            confirmation = bullish if direction == "long" else bearish
            trend_ok = close > ema_value if direction == "long" else close < ema_value
            if not confirmation:
                continue
            if not trend_ok:
                if config.invalidate_on_ema_cross:
                    cancel_setup(setup, index, "ema_confirmation_filter")
                else:
                    _setup_event(events, setup, bars, index, "rejected", "confirmation_ema_filter")
                continue
            atr_value = float(atr.iloc[index])
            if not math.isfinite(atr_value) or atr_value <= 0:
                continue
            confirmation_body = abs(close - float(row["open"]))
            if confirmation_body < config.minimum_confirmation_body_atr * atr_value:
                _setup_event(events, setup, bars, index, "rejected", "confirmation_body_filter")
                continue
            ema_distance = abs(close - ema_value)
            if ema_distance < config.minimum_confirmation_ema_distance_atr * atr_value:
                _setup_event(events, setup, bars, index, "rejected", "confirmation_ema_distance_filter")
                continue

            if setup["last_signal_index"] == index:
                continue
            signal = {
                "setup_id": setup["setup_id"],
                "direction": direction,
                "signal_index": index,
                "signal_time": bars.index[index],
                "entry_index": index + 1,
                "swing_index": setup["swing_index"],
                "bounce_index": setup["bounce_index"],
                "zone_bottom": setup["zone_bottom"],
                "zone_top": setup["zone_top"],
                "ema": ema_value,
                "atr": float(atr.iloc[index]) if not pd.isna(atr.iloc[index]) else math.nan,
                "confirmation_open": float(row["open"]),
                "confirmation_high": float(row["high"]),
                "confirmation_low": float(row["low"]),
                "confirmation_close": close,
            }
            signals.append(signal)
            setup["last_signal_index"] = index
            _setup_event(events, setup, bars, index, "signal", "completed_directional_confirmation")
            if not config.allow_reentry_from_setup:
                setup["stage"] = "done"
    return signals, pd.DataFrame(events)


@dataclass(frozen=True)
class ExecutionConfig:
    starting_balance: float = 10_000.0
    account_currency: str = "USD"
    quote_currency: str = "USD"
    risk_percent: float = 1.0
    pip_size: float = 0.0001
    full_spread_pips: float = 1.0
    slippage_price_per_fill: float = 0.0002
    commission_percent_per_side: float = 0.02
    minimum_volume: float = 1_000.0
    maximum_volume: float = 1_000_000.0
    volume_step: float = 1_000.0
    maximum_concurrent_positions: int = 1
    maximum_daily_loss_percent: float = 2.0
    maximum_spread_pips: float = 1.0
    disable_new_entries: bool = False

    def validate(self) -> None:
        numeric = (
            self.starting_balance,
            self.risk_percent,
            self.pip_size,
            self.full_spread_pips,
            self.slippage_price_per_fill,
            self.commission_percent_per_side,
            self.minimum_volume,
            self.maximum_volume,
            self.volume_step,
            self.maximum_daily_loss_percent,
            self.maximum_spread_pips,
        )
        if not all(math.isfinite(value) for value in numeric):
            raise ValueError("Execution settings must all be finite numbers.")
        if self.starting_balance <= 0 or self.risk_percent <= 0:
            raise ValueError("Starting balance and risk percent must be positive.")
        if self.account_currency.upper() != self.quote_currency.upper():
            raise ValueError(
                "Position sizing currently requires account currency to match "
                "the symbol quote currency; no FX conversion is guessed."
            )
        if (
            self.pip_size <= 0
            or self.volume_step <= 0
            or self.minimum_volume <= 0
            or self.maximum_volume < self.minimum_volume
        ):
            raise ValueError("Pip size and volume settings are invalid.")
        if self.full_spread_pips < 0 or self.slippage_price_per_fill < 0:
            raise ValueError("Spread and slippage cannot be negative.")
        if self.commission_percent_per_side < 0 or self.maximum_daily_loss_percent <= 0:
            raise ValueError("Commission must be non-negative and daily-loss limit positive.")
        if self.maximum_concurrent_positions < 1 or self.maximum_spread_pips < 0:
            raise ValueError("Position and spread safeguards are invalid.")


def _floor_step(value: float, step: float) -> float:
    return math.floor((value + 1e-12) / step) * step


def backtest_signals(
    bars: pd.DataFrame,
    signals: list[dict[str, Any]],
    strategy: RetestConfig,
    execution: ExecutionConfig,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Execute signals at next-bar open with conservative OHLC stop handling."""
    strategy.validate()
    execution.validate()
    if bars.empty:
        raise ValueError("Cannot backtest an empty bar series.")

    half_spread = execution.full_spread_pips * execution.pip_size / 2.0
    signal_by_entry: dict[int, list[dict[str, Any]]] = {}
    for signal in signals:
        signal_by_entry.setdefault(signal["entry_index"], []).append(signal)

    cash = execution.starting_balance
    active: list[dict[str, Any]] = []
    trade_rows: list[dict[str, Any]] = []
    equity_rows: list[dict[str, Any]] = []
    pending_signal_events: list[dict[str, Any]] = []
    daily_start_equity = execution.starting_balance
    current_day = None
    daily_loss_blocked = False

    def equity_at(price: float) -> float:
        equity = cash
        for position in active:
            if position["direction"] == "long":
                liquidation_price = price - half_spread - execution.slippage_price_per_fill
                gross = position["units"] * (liquidation_price - position["entry_fill"])
            else:
                liquidation_price = price + half_spread + execution.slippage_price_per_fill
                gross = position["units"] * (position["entry_fill"] - liquidation_price)
            hypothetical_exit_fee = position["units"] * liquidation_price * (
                execution.commission_percent_per_side / 100.0
            )
            equity += gross - hypothetical_exit_fee
        return equity

    equity_rows.append({
        "timestamp": bars.index[0],
        "balance": cash,
        "equity": cash,
        "drawdown": 0.0,
        "open_positions": 0,
        "daily_start_equity": cash,
    })

    for index, (timestamp, bar) in enumerate(bars.iterrows()):
        day = timestamp.date()
        if current_day != day:
            current_day = day
            daily_start_equity = equity_at(float(bar["open"]))
            daily_loss_blocked = False

        open_price = float(bar["open"])

        # Resolve gaps at the bar open before intrabar ranges are examined.
        for position in list(active):
            if position["direction"] == "long":
                executable_open = open_price - half_spread
                stop_gap = executable_open <= position["stop"]
                target_gap = math.isfinite(position["target"]) and executable_open >= position["target"]
            else:
                executable_open = open_price + half_spread
                stop_gap = executable_open >= position["stop"]
                target_gap = math.isfinite(position["target"]) and executable_open <= position["target"]
            if stop_gap or target_gap:
                reason = "STOP_GAP" if stop_gap else "TARGET_GAP"
                level = open_price if stop_gap else position["target"]
                _close_trade(
                    position, level, timestamp, reason, execution, half_spread,
                    trade_rows,
                )
                cash += position["realized_delta"]
                active.remove(position)

        for position in list(active):
            if position.get("time_stop_pending", False):
                _close_trade(
                    position, open_price, timestamp, "TIME_STOP",
                    execution, half_spread, trade_rows,
                )
                cash += position["realized_delta"]
                active.remove(position)

        for signal in signal_by_entry.get(index, []):
            if strategy.exit_method == "opposite_signal":
                for position in list(active):
                    if position["direction"] != signal["direction"]:
                        _close_trade(
                            position, open_price, timestamp, "OPPOSITE_SIGNAL",
                            execution, half_spread, trade_rows,
                        )
                        cash += position["realized_delta"]
                        active.remove(position)

            reason = None
            if execution.disable_new_entries:
                reason = "entries_disabled"
            elif daily_loss_blocked:
                reason = "daily_loss_limit"
            elif len(active) >= execution.maximum_concurrent_positions:
                reason = "maximum_concurrent_positions"
            elif execution.full_spread_pips > execution.maximum_spread_pips:
                reason = "maximum_spread"
            elif not math.isfinite(signal["atr"]) or signal["atr"] <= 0:
                reason = "atr_unavailable"
            if reason:
                pending_signal_events.append({
                    "setup_id": signal["setup_id"], "direction": signal["direction"],
                    "event": "rejected", "reason": reason, "event_time": timestamp,
                    "signal_time": signal["signal_time"],
                })
                continue

            direction = signal["direction"]
            entry_fill = (
                open_price + half_spread + execution.slippage_price_per_fill
                if direction == "long"
                else open_price - half_spread - execution.slippage_price_per_fill
            )
            if strategy.stop_method == "swing_zone_buffer":
                stop = (
                    signal["zone_bottom"] - signal["atr"] * strategy.stop_buffer_atr
                    if direction == "long"
                    else signal["zone_top"] + signal["atr"] * strategy.stop_buffer_atr
                )
            else:
                stop = (
                    entry_fill - signal["atr"] * strategy.atr_stop_multiplier
                    if direction == "long"
                    else entry_fill + signal["atr"] * strategy.atr_stop_multiplier
                )
            if (direction == "long" and entry_fill <= stop) or (
                direction == "short" and entry_fill >= stop
            ):
                pending_signal_events.append({
                    "setup_id": signal["setup_id"], "direction": direction,
                    "event": "rejected", "reason": "entry_open_crossed_stop",
                    "event_time": timestamp, "signal_time": signal["signal_time"],
                })
                continue

            risk_distance = abs(entry_fill - stop)
            risk_budget = cash * execution.risk_percent / 100.0
            round_trip_cost_per_unit = (
                2.0 * half_spread + 2.0 * execution.slippage_price_per_fill
                + 2.0 * entry_fill * execution.commission_percent_per_side / 100.0
            )
            structure_target = signal.get("structure_target")
            if structure_target is not None:
                reward_distance = (
                    structure_target - entry_fill if direction == "long" else entry_fill - structure_target
                )
                net_reward_risk = (
                    (reward_distance - round_trip_cost_per_unit)
                    / (risk_distance + round_trip_cost_per_unit)
                )
                if net_reward_risk < signal["minimum_net_reward_risk"]:
                    pending_signal_events.append({
                        "setup_id": signal["setup_id"], "direction": direction,
                        "event": "rejected", "reason": "insufficient_net_reward_risk",
                        "event_time": timestamp, "signal_time": signal["signal_time"],
                        "target": structure_target, "net_reward_risk": net_reward_risk,
                    })
                    continue
            units = _floor_step(
                min(
                    risk_budget / (risk_distance + round_trip_cost_per_unit),
                    execution.maximum_volume,
                ),
                execution.volume_step,
            )
            if units < execution.minimum_volume:
                pending_signal_events.append({
                    "setup_id": signal["setup_id"], "direction": direction,
                    "event": "rejected", "reason": "below_minimum_volume",
                    "event_time": timestamp, "signal_time": signal["signal_time"],
                    "calculated_units": units,
                })
                continue
            target = (
                entry_fill + strategy.target_r * risk_distance
                if direction == "long"
                else entry_fill - strategy.target_r * risk_distance
            ) if strategy.exit_method == "fixed_r" else math.nan
            if structure_target is not None:
                target = structure_target
            entry_fee = units * entry_fill * execution.commission_percent_per_side / 100.0
            cash -= entry_fee
            position = {
                "setup_id": signal["setup_id"],
                "direction": direction,
                "units": units,
                "entry_index": index,
                "entry_time": timestamp,
                "entry_fill": entry_fill,
                "initial_stop": stop,
                "stop": stop,
                "target": target,
                "risk_budget": risk_budget,
                "entry_fee": entry_fee,
                "spread_cost": units * half_spread,
                "slippage_cost": units * execution.slippage_price_per_fill,
                "commission_cost": entry_fee,
                "gross_pnl": 0.0,
                "net_pnl": -entry_fee,
                "bars_held": 0,
                "signal": signal,
                "closed": False,
            }
            active.append(position)
            pending_signal_events.append({
                "setup_id": signal["setup_id"], "direction": direction,
                "event": "accepted", "reason": "next_bar_market_entry",
                "event_time": timestamp, "signal_time": signal["signal_time"],
                "units": units, "entry_fill": entry_fill, "stop": stop,
                "target": target, "risk_budget": risk_budget,
            })

        # Within a bar, unknown stop/target ordering resolves conservatively to stop.
        for position in list(active):
            position["bars_held"] += 1
            if position["direction"] == "long":
                stop_hit = float(bar["low"]) - half_spread <= position["stop"]
                target_hit = math.isfinite(position["target"]) and float(bar["high"]) - half_spread >= position["target"]
            else:
                stop_hit = float(bar["high"]) + half_spread >= position["stop"]
                target_hit = math.isfinite(position["target"]) and float(bar["low"]) + half_spread <= position["target"]

            if stop_hit or target_hit:
                reason = "STOP" if stop_hit else "TARGET"
                level = position["stop"] if stop_hit else position["target"]
                _close_trade(position, level, timestamp, reason, execution, half_spread, trade_rows)
                cash += position["realized_delta"]
                active.remove(position)
            elif position["bars_held"] >= strategy.maximum_hold_bars:
                position["time_stop_pending"] = True
            elif strategy.protect_after_one_r:
                # Only a completed close can arm the new stop for the following bar.
                sign = 1 if position["direction"] == "long" else -1
                entry = position["entry_fill"]
                initial_r = abs(entry - position["initial_stop"])
                if sign * (float(bar["close"]) - entry) - half_spread >= initial_r:
                    position["stop"] = entry + sign * 0.25 * initial_r

        mark = equity_at(float(bar["close"]))
        equity_rows.append({
            "timestamp": timestamp,
            "balance": cash,
            "equity": mark,
            "drawdown": 0.0,
            "open_positions": len(active),
            "daily_start_equity": daily_start_equity,
        })
        if mark <= daily_start_equity * (1.0 - execution.maximum_daily_loss_percent / 100.0):
            daily_loss_blocked = True

    # Keep open trades visible and marked to market; do not pretend they closed.
    if len(bars):
        timestamp = bars.index[-1]
        close = float(bars["close"].iloc[-1])
        for position in active:
            if position["direction"] == "long":
                liquidation = close - half_spread - execution.slippage_price_per_fill
                gross_unrealized = position["units"] * (liquidation - position["entry_fill"])
            else:
                liquidation = close + half_spread + execution.slippage_price_per_fill
                gross_unrealized = position["units"] * (position["entry_fill"] - liquidation)
            exit_fee = position["units"] * liquidation * execution.commission_percent_per_side / 100.0
            trade_rows.append(_trade_row(
                position, timestamp, liquidation, "OPEN_AT_DATA_END",
                gross_unrealized, position["net_pnl"] + gross_unrealized - exit_fee,
                position["spread_cost"] + position["units"] * half_spread,
                position["slippage_cost"] + position["units"] * execution.slippage_price_per_fill,
                position["commission_cost"] + exit_fee,
                close_time=None,
            ))

    for signal in signals:
        if signal["entry_index"] >= len(bars):
            pending_signal_events.append({
                "setup_id": signal["setup_id"], "direction": signal["direction"],
                "event": "rejected", "reason": "no_following_entry_bar",
                "event_time": signal["signal_time"], "signal_time": signal["signal_time"],
            })

    equity = pd.DataFrame(equity_rows)
    if not equity.empty:
        peaks = equity["equity"].cummax()
        equity["drawdown"] = equity["equity"] - peaks
    trades = pd.DataFrame(trade_rows)
    setups = pd.DataFrame(pending_signal_events)
    return trades, setups, equity


def _close_trade(
    position: dict[str, Any],
    level: float,
    timestamp: pd.Timestamp,
    reason: str,
    execution: ExecutionConfig,
    half_spread: float,
    rows: list[dict[str, Any]],
) -> None:
    if position["direction"] == "long":
        exit_fill = level - half_spread - execution.slippage_price_per_fill
        gross = position["units"] * (exit_fill - position["entry_fill"])
    else:
        exit_fill = level + half_spread + execution.slippage_price_per_fill
        gross = position["units"] * (position["entry_fill"] - exit_fill)
    exit_fee = position["units"] * exit_fill * execution.commission_percent_per_side / 100.0
    net = gross - exit_fee
    position["realized_delta"] = net
    position["gross_pnl"] += gross
    position["net_pnl"] += net
    position["spread_cost"] += position["units"] * half_spread
    position["slippage_cost"] += position["units"] * execution.slippage_price_per_fill
    position["commission_cost"] += exit_fee
    rows.append(_trade_row(
        position, timestamp, exit_fill, reason, position["gross_pnl"],
        position["net_pnl"], position["spread_cost"], position["slippage_cost"],
        position["commission_cost"], close_time=timestamp,
    ))
    position["closed"] = True


def _trade_row(
    position: dict[str, Any],
    timestamp: pd.Timestamp,
    exit_price: float,
    reason: str,
    gross: float,
    net: float,
    spread_cost: float,
    slippage_cost: float,
    commission_cost: float,
    *,
    close_time: pd.Timestamp | None,
) -> dict[str, Any]:
    signal = position["signal"]
    duration = (
        (close_time - position["entry_time"]).total_seconds() / 3600.0
        if close_time is not None else np.nan
    )
    return {
        "setup_id": position["setup_id"],
        "direction": position["direction"],
        "signal_time": signal["signal_time"],
        "entry_time": position["entry_time"],
        "entry_price": position["entry_fill"],
        "stop_price": position["stop"],
        "initial_stop_price": position["initial_stop"],
        "target_price": position["target"],
        "exit_time": close_time if close_time is not None else pd.NaT,
        "mark_time": timestamp,
        "exit_price": exit_price,
        "exit_reason": reason,
        "volume_units": position["units"],
        "gross_pnl": gross,
        "spread_cost": spread_cost,
        "slippage_cost": slippage_cost,
        "commission_cost": commission_cost,
        "total_costs": spread_cost + slippage_cost + commission_cost,
        "net_pnl": net,
        "initial_risk_budget": position["risk_budget"],
        "net_r": net / position["risk_budget"] if position["risk_budget"] else np.nan,
        "bars_held": position["bars_held"],
        "duration_hours": duration,
        "ema_at_signal": signal["ema"],
        "atr_at_signal": signal["atr"],
        "swing_index": signal["swing_index"],
        "bounce_index": signal["bounce_index"],
        "retest_zone_bottom": signal["zone_bottom"],
        "retest_zone_top": signal["zone_top"],
        "confirmation_open": signal["confirmation_open"],
        "confirmation_high": signal["confirmation_high"],
        "confirmation_low": signal["confirmation_low"],
        "confirmation_close": signal["confirmation_close"],
    }


def summarize_trades(trades: pd.DataFrame, equity: pd.DataFrame) -> dict[str, Any]:
    """Calculate reproducible headline metrics from completed trade rows."""
    closed = trades[trades["exit_reason"] != "OPEN_AT_DATA_END"] if not trades.empty else trades
    if closed.empty:
        gross_profit = gross_loss = net_profit = costs = 0.0
        wins = losses = breakeven = 0
        win_rate = profit_factor = average_win = average_loss = math.nan
        avg_duration = median_duration = math.nan
    else:
        net = closed["net_pnl"].astype(float)
        gross_profit = float(closed.loc[closed["gross_pnl"] > 0, "gross_pnl"].sum())
        gross_loss = float(closed.loc[closed["gross_pnl"] < 0, "gross_pnl"].sum())
        net_profit = float(net.sum())
        costs = float(closed["total_costs"].sum())
        wins = int((net > 0).sum())
        losses = int((net < 0).sum())
        breakeven = int((net == 0).sum())
        win_rate = wins / len(closed)
        gross_wins = float(net[net > 0].sum())
        gross_losses = abs(float(net[net < 0].sum()))
        profit_factor = gross_wins / gross_losses if gross_losses else math.inf
        average_win = float(net[net > 0].mean()) if wins else math.nan
        average_loss = float(net[net < 0].mean()) if losses else math.nan
        durations = closed["duration_hours"].dropna()
        avg_duration = float(durations.mean()) if not durations.empty else math.nan
        median_duration = float(durations.median()) if not durations.empty else math.nan

    if equity.empty:
        max_drawdown = max_drawdown_pct = 0.0
    else:
        values = equity["equity"].astype(float)
        drawdown = values - values.cummax()
        max_drawdown = float(-drawdown.min())
        max_drawdown_pct = float((drawdown / values.cummax()).min() * -100.0)

    return {
        "trade_count": int(len(closed)),
        "open_at_data_end": int((trades["exit_reason"] == "OPEN_AT_DATA_END").sum()) if not trades.empty else 0,
        "wins": wins,
        "losses": losses,
        "breakeven": breakeven,
        "win_rate": win_rate,
        "gross_profit": gross_profit,
        "gross_loss": gross_loss,
        "total_costs": costs,
        "net_profit": net_profit,
        "average_win": average_win,
        "average_loss": average_loss,
        "profit_factor": profit_factor,
        "maximum_drawdown": max_drawdown,
        "maximum_drawdown_percent": max_drawdown_pct,
        "average_duration_hours": avg_duration,
        "median_duration_hours": median_duration,
        "long_trades": int((closed["direction"] == "long").sum()) if not closed.empty else 0,
        "short_trades": int((closed["direction"] == "short").sum()) if not closed.empty else 0,
    }
