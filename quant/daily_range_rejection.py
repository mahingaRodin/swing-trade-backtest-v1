"""H4 rejection of a completed daily range in the prevailing D1 trend."""

from __future__ import annotations

import math
from typing import Any

import pandas as pd

from .swing_retest import RetestConfig, calculate_higher_timeframe_trend, calculate_wilder_atr

STRUCTURE_TARGET_DAILY_BARS = 5
MINIMUM_NET_REWARD_RISK = 1.5


def generate_daily_range_rejection_signals(
    bars: pd.DataFrame, config: RetestConfig,
    *, use_structure_target: bool = False,
) -> tuple[list[dict[str, Any]], pd.DataFrame]:
    config.validate()
    prices = bars[["open", "high", "low", "close"]].to_numpy(dtype=float)
    atr = calculate_wilder_atr(bars, config.atr_period).to_numpy()
    daily_ranges = bars.resample("1D").agg({"high": "max", "low": "min"}).dropna()
    days = bars.index.normalize()
    previous_days = daily_ranges.index.get_indexer(days - pd.Timedelta(days=1), method="ffill")
    daily_high = daily_ranges["high"].to_numpy()
    daily_low = daily_ranges["low"].to_numpy()
    if use_structure_target:
        recent_high = daily_ranges["high"].rolling(STRUCTURE_TARGET_DAILY_BARS).max().to_numpy()
        recent_low = daily_ranges["low"].rolling(STRUCTURE_TARGET_DAILY_BARS).min().to_numpy()
    trend = None
    if config.require_higher_timeframe_trend:
        trend = calculate_higher_timeframe_trend(
            bars, config.higher_timeframe_ema_period, config.require_higher_timeframe_slope,
        ).to_numpy()

    last_reference_day = {"long": -1, "short": -1}
    signals = []
    events = []
    for index, previous_day in enumerate(previous_days):
        if previous_day < 0 or not math.isfinite(atr[index]) or atr[index] <= 0:
            continue
        if use_structure_target and previous_day + 1 < STRUCTURE_TARGET_DAILY_BARS:
            continue
        range_low, range_high = daily_low[previous_day], daily_high[previous_day]
        open_price, high, low, close = prices[index]
        if not range_low < close < range_high:
            continue
        body = close - open_price
        minimum_body = config.minimum_confirmation_body_atr * atr[index]
        if (
            config.allow_longs and previous_day != last_reference_day["long"]
            and open_price >= range_low > low and body > 0 and body >= minimum_body
        ):
            direction, boundary = "long", range_low
        elif (
            config.allow_shorts and previous_day != last_reference_day["short"]
            and open_price <= range_high < high and body < 0 and -body >= minimum_body
        ):
            direction, boundary = "short", range_high
        else:
            continue
        if trend is not None and trend[index] != direction:
            continue

        last_reference_day[direction] = previous_day
        setup_id = f"DR-{index}"
        signals.append({
            "setup_id": setup_id,
            "direction": direction,
            "signal_index": index,
            "signal_time": bars.index[index],
            "entry_index": index + 1,
            "swing_index": index,
            "bounce_index": index,
            "zone_bottom": low,
            "zone_top": high,
            "ema": math.nan,
            "atr": atr[index],
            "confirmation_open": open_price,
            "confirmation_high": high,
            "confirmation_low": low,
            "confirmation_close": close,
        })
        if use_structure_target:
            target = recent_high[previous_day] if direction == "long" else recent_low[previous_day]
            signals[-1].update(structure_target=target, minimum_net_reward_risk=MINIMUM_NET_REWARD_RISK)
        events.append({
            "setup_id": setup_id,
            "direction": direction,
            "event": "signal",
            "reason": "prior_daily_range_rejection",
            "event_time": bars.index[index],
            "reference_day": daily_ranges.index[previous_day],
            "boundary": boundary,
        })
    return signals, pd.DataFrame(events)
