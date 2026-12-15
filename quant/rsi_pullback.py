"""Trend-aligned H4 RSI pullback signals for the cTrader research bot."""

from __future__ import annotations

import math
from typing import Any

import numpy as np
import pandas as pd

from .swing_retest import RetestConfig, calculate_higher_timeframe_trend, calculate_wilder_atr

RSI_PERIOD = 2
RSI_OVERSOLD = 10.0
RSI_OVERBOUGHT = 90.0


def calculate_wilder_rsi(closes: np.ndarray) -> np.ndarray:
    rsi = np.full(len(closes), np.nan)
    changes = np.diff(closes)
    if len(changes) < RSI_PERIOD:
        return rsi

    gains = np.maximum(changes, 0)
    losses = np.maximum(-changes, 0)
    average_gain = gains[:RSI_PERIOD].mean()
    average_loss = losses[:RSI_PERIOD].mean()
    for index in range(RSI_PERIOD, len(closes)):
        if index > RSI_PERIOD:
            average_gain = (average_gain * (RSI_PERIOD - 1) + gains[index - 1]) / RSI_PERIOD
            average_loss = (average_loss * (RSI_PERIOD - 1) + losses[index - 1]) / RSI_PERIOD
        total = average_gain + average_loss
        rsi[index] = 100.0 * average_gain / total if total else 50.0
    return rsi


def generate_rsi_pullback_signals(
    bars: pd.DataFrame, config: RetestConfig,
) -> tuple[list[dict[str, Any]], pd.DataFrame]:
    config.validate()
    prices = bars[["open", "high", "low", "close"]].to_numpy(dtype=float)
    rsi = calculate_wilder_rsi(prices[:, 3])
    atr = calculate_wilder_atr(bars, config.atr_period).to_numpy()
    trend = None
    if config.require_higher_timeframe_trend:
        trend = calculate_higher_timeframe_trend(
            bars, config.higher_timeframe_ema_period, config.require_higher_timeframe_slope,
        ).to_numpy()

    signals = []
    events = []
    for index in range(RSI_PERIOD + 1, len(bars)):
        if not math.isfinite(atr[index]) or atr[index] <= 0:
            continue
        previous, current = rsi[index - 1], rsi[index]
        if config.allow_longs and previous <= RSI_OVERSOLD < current:
            direction = "long"
            threshold = RSI_OVERSOLD
        elif config.allow_shorts and current < RSI_OVERBOUGHT <= previous:
            direction = "short"
            threshold = RSI_OVERBOUGHT
        else:
            continue
        if trend is not None and trend[index] != direction:
            continue

        first = index - 1
        while first > RSI_PERIOD:
            prior_rsi = rsi[first - 1]
            if (prior_rsi > threshold if direction == "long" else prior_rsi < threshold):
                break
            first -= 1

        open_price, high, low, close = prices[index]
        setup_id = f"RSI-{index}"
        signals.append({
            "setup_id": setup_id,
            "direction": direction,
            "signal_index": index,
            "signal_time": bars.index[index],
            "entry_index": index + 1,
            "swing_index": first,
            "bounce_index": index,
            "zone_bottom": prices[first:index + 1, 2].min(),
            "zone_top": prices[first:index + 1, 1].max(),
            "ema": math.nan,
            "atr": atr[index],
            "confirmation_open": open_price,
            "confirmation_high": high,
            "confirmation_low": low,
            "confirmation_close": close,
        })
        events.append({
            "setup_id": setup_id,
            "direction": direction,
            "event": "signal",
            "reason": "rsi_returned_from_extreme",
            "event_time": bars.index[index],
            "previous_rsi": previous,
            "rsi": current,
        })
    return signals, pd.DataFrame(events)
