"""H4 channel breakout and reclaim signals for the cTrader research bot."""

from __future__ import annotations

import math
from typing import Any

import pandas as pd

from .swing_retest import (
    RetestConfig,
    calculate_ema,
    calculate_higher_timeframe_trend,
    calculate_wilder_atr,
)

BREAKOUT_LOOKBACK = 20
RECLAIM_WINDOW = 6


def generate_breakout_signals(
    bars: pd.DataFrame, config: RetestConfig,
) -> tuple[list[dict[str, Any]], pd.DataFrame]:
    config.validate()
    ema = calculate_ema(bars["close"], config.ema_period).to_numpy()
    atr = calculate_wilder_atr(bars, config.atr_period).to_numpy()
    trend = None
    if config.require_higher_timeframe_trend:
        trend = calculate_higher_timeframe_trend(
            bars, config.higher_timeframe_ema_period, config.require_higher_timeframe_slope,
        ).to_numpy()
    upper = bars["high"].shift(1).rolling(BREAKOUT_LOOKBACK).max().to_numpy()
    lower = bars["low"].shift(1).rolling(BREAKOUT_LOOKBACK).min().to_numpy()
    prices = bars[["open", "high", "low", "close"]].to_numpy()

    signals = []
    events = []
    pending = None
    for index in range(BREAKOUT_LOOKBACK, len(bars)):
        if not math.isfinite(ema[index]) or not math.isfinite(atr[index]) or atr[index] <= 0:
            continue
        open_price, high, low, close = prices[index]

        if pending is not None:
            setup = pending
            direction = setup["direction"]
            is_long = direction == "long"
            level = setup["level"]
            signed_distance = close - level if is_long else level - close
            if index - setup["breakout_index"] > RECLAIM_WINDOW:
                reason = "reclaim_timeout"
            elif signed_distance <= 0:
                reason = "close_back_inside_channel"
            elif trend is not None and trend[index] != direction:
                reason = "higher_timeframe_trend_changed"
            else:
                reason = None
            if reason is not None:
                events.append({
                    **setup, "event": "invalidated", "reason": reason,
                    "event_time": bars.index[index],
                })
                pending = None
            else:
                touched = low <= level if is_long else high >= level
                body = close - open_price if is_long else open_price - close
                ema_distance = close - ema[index] if is_long else ema[index] - close
                if (
                    touched and body > 0 and body >= config.minimum_confirmation_body_atr * atr[index]
                    and ema_distance > 0
                    and ema_distance >= config.minimum_confirmation_ema_distance_atr * atr[index]
                ):
                    signals.append({
                        **setup,
                        "signal_index": index,
                        "signal_time": bars.index[index],
                        "entry_index": index + 1,
                        "swing_index": setup["breakout_index"],
                        "bounce_index": index,
                        "zone_bottom": low,
                        "zone_top": high,
                        "ema": ema[index],
                        "atr": atr[index],
                        "confirmation_open": open_price,
                        "confirmation_high": high,
                        "confirmation_low": low,
                        "confirmation_close": close,
                    })
                    events.append({
                        **setup, "event": "signal", "reason": "channel_reclaim",
                        "event_time": bars.index[index],
                    })
                    pending = None
                continue

        if config.allow_longs and close > upper[index] and close > ema[index]:
            direction, level = "long", upper[index]
        elif config.allow_shorts and close < lower[index] and close < ema[index]:
            direction, level = "short", lower[index]
        else:
            continue
        if trend is None or trend[index] == direction:
            pending = {
                "setup_id": f"BR-{index}", "direction": direction,
                "level": level, "breakout_index": index,
            }
            events.append({
                **pending, "event": "breakout", "reason": "close_beyond_channel",
                "event_time": bars.index[index],
            })

    return signals, pd.DataFrame(events)
