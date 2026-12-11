import numpy as np
import pandas as pd
import pytest

from quant.swing_retest import (
    ExecutionConfig,
    RetestConfig,
    backtest_signals,
    calculate_ema,
    calculate_higher_timeframe_trend,
    calculate_wilder_atr,
    candle_intersects_zone,
    generate_signals,
    is_swing_high,
    is_swing_low,
)


def frame(rows, start="2024-01-01"):
    return pd.DataFrame(
        rows,
        columns=["open", "high", "low", "close"],
        index=pd.date_range(start, periods=len(rows), freq="4h", tz="UTC"),
    )


def test_ema_uses_sma_seed_and_recursive_update():
    values = pd.Series([1.0, 2.0, 3.0, 4.0])

    actual = calculate_ema(values, 3)

    assert np.isnan(actual.iloc[0])
    assert np.isnan(actual.iloc[1])
    assert actual.iloc[2] == pytest.approx(2.0)
    assert actual.iloc[3] == pytest.approx(3.0)


def test_wilder_atr_uses_sma_seed_and_true_range():
    bars = frame([
        (10, 12, 9, 11),
        (11, 13, 10, 12),
        (12, 14, 11, 13),
    ])

    actual = calculate_wilder_atr(bars, 2)

    assert np.isnan(actual.iloc[0])
    assert actual.iloc[1] == pytest.approx(3.0)
    assert actual.iloc[2] == pytest.approx(3.0)


def test_higher_timeframe_trend_uses_previous_completed_daily_bar():
    closes = [10.0] * 6 + [12.0] * 6 + [8.0] * 6 + [9.0] * 6
    bars = frame([(close, close + 0.2, close - 0.2, close) for close in closes])

    trend = calculate_higher_timeframe_trend(bars, 2)
    sloped_trend = calculate_higher_timeframe_trend(
        bars,
        2,
        require_slope=True,
    )

    assert trend.iloc[12] == "long"
    assert trend.iloc[18] == "short"
    assert sloped_trend.iloc[18] == "short"


def test_swing_pivot_requires_unique_extreme_in_confirmed_window():
    bars = frame([
        (9, 10, 8, 9),
        (10, 12, 9, 11),
        (9, 11, 7, 8),
        (8, 10, 8, 9),
    ])

    assert is_swing_high(bars, 1, 1, 1)
    assert not is_swing_low(bars, 1, 1, 1)
    tied = frame([(9, 10, 8, 9), (10, 12, 9, 11), (9, 12, 7, 8)])
    assert not is_swing_high(tied, 1, 1, 1)


def test_retest_modes_accept_wick_or_body_intersections_as_configured():
    bar = pd.Series({"open": 9.0, "high": 10.0, "low": 8.5, "close": 9.5})

    assert candle_intersects_zone(bar, 8.8, 9.2, "range_intersects")
    assert candle_intersects_zone(bar, 8.8, 9.2, "body_intersects")
    assert not candle_intersects_zone(bar, 8.8, 9.2, "close_in_zone")


def test_completed_bar_signal_uses_next_bar_open_and_causal_swing_retest():
    bars = frame([
        (9.0, 10.0, 8.0, 9.5),
        (11.0, 12.0, 10.0, 11.5),
        (11.0, 11.6, 10.0, 10.6),
        (10.5, 10.7, 9.8, 10.0),
        (10.0, 10.1, 9.0, 9.2),
        (9.3, 9.8, 8.8, 9.5),
        (9.5, 9.7, 9.1, 9.4),
        (9.4, 10.0, 9.0, 9.8),
        (9.7, 10.5, 9.6, 10.2),
        (10.1, 10.4, 9.9, 10.0),
    ])
    settings = RetestConfig(
        swing_bars=1,
        ema_period=2,
        atr_period=2,
        maximum_bars_to_bounce=20,
        maximum_bars_to_retest=20,
        maximum_bars_to_confirmation=10,
        allow_shorts=False,
        require_higher_timeframe_trend=False,
        minimum_confirmation_body_atr=0.0,
        minimum_confirmation_ema_distance_atr=0.0,
        stop_buffer_atr=0.0,
    )

    signals, _ = generate_signals(bars, settings)

    assert len(signals) >= 1
    signal = next(item for item in signals if item["setup_id"] == "S000001")
    assert signal["signal_index"] == 8
    assert signal["entry_index"] == 9
    assert signal["bounce_index"] == 5
    assert signal["zone_bottom"] == pytest.approx(8.8)
    assert signal["zone_top"] == pytest.approx(9.5)


def test_confirmation_quality_filters_reject_small_body_and_near_ema_candle():
    bars = frame([
        (9.0, 10.0, 8.0, 9.5),
        (11.0, 12.0, 10.0, 11.5),
        (11.0, 11.6, 10.0, 10.6),
        (10.5, 10.7, 9.8, 10.0),
        (10.0, 10.1, 9.0, 9.2),
        (9.3, 9.8, 8.8, 9.5),
        (9.5, 9.7, 9.1, 9.4),
        (9.4, 10.0, 9.0, 9.8),
        (9.7, 10.5, 9.6, 10.2),
        (10.1, 10.4, 9.9, 10.0),
    ])
    settings = RetestConfig(
        swing_bars=1,
        ema_period=2,
        atr_period=2,
        maximum_bars_to_bounce=20,
        maximum_bars_to_retest=20,
        maximum_bars_to_confirmation=10,
        allow_shorts=False,
        require_higher_timeframe_trend=False,
        minimum_confirmation_body_atr=100.0,
        minimum_confirmation_ema_distance_atr=0.0,
        stop_buffer_atr=0.0,
    )

    signals, _ = generate_signals(bars, settings)

    assert signals == []


def test_backtest_uses_stop_first_for_ambiguous_bar_and_records_costs():
    bars = frame([
        (10.0, 10.2, 9.8, 10.0),
        (10.0, 12.5, 8.5, 10.5),
    ])
    signal = {
        "setup_id": "S1",
        "direction": "long",
        "signal_index": 0,
        "signal_time": bars.index[0],
        "entry_index": 1,
        "swing_index": 0,
        "bounce_index": 0,
        "zone_bottom": 9.0,
        "zone_top": 9.5,
        "ema": 10.0,
        "atr": 1.0,
        "confirmation_open": 9.5,
        "confirmation_high": 10.1,
        "confirmation_low": 9.4,
        "confirmation_close": 10.0,
    }
    strategy = RetestConfig(stop_buffer_atr=0.0, target_r=2.0, maximum_hold_bars=5)
    execution = ExecutionConfig(
        starting_balance=10_000,
        risk_percent=1,
        pip_size=0.01,
        full_spread_pips=10,
        slippage_price_per_fill=0.0,
        commission_percent_per_side=0.0,
        minimum_volume=1,
        maximum_volume=1000,
        volume_step=1,
        maximum_spread_pips=10,
    )

    trades, _, _ = backtest_signals(bars, [signal], strategy, execution)

    assert len(trades) == 1
    trade = trades.iloc[0]
    assert trade["entry_time"] == bars.index[1]
    assert trade["exit_reason"] == "STOP"
    assert trade["exit_price"] < trade["stop_price"]
    assert trade["net_pnl"] < 0
    assert trade["total_costs"] > 0


def test_open_trade_remains_marked_at_end_instead_of_fabricated_exit():
    bars = frame([
        (10.0, 10.2, 9.8, 10.0),
        (10.0, 10.5, 9.8, 10.2),
    ])
    signal = {
        "setup_id": "S1",
        "direction": "long",
        "signal_index": 0,
        "signal_time": bars.index[0],
        "entry_index": 1,
        "swing_index": 0,
        "bounce_index": 0,
        "zone_bottom": 9.0,
        "zone_top": 9.5,
        "ema": 10.0,
        "atr": 1.0,
        "confirmation_open": 9.5,
        "confirmation_high": 10.1,
        "confirmation_low": 9.4,
        "confirmation_close": 10.0,
    }
    execution = ExecutionConfig(
        pip_size=0.01, minimum_volume=1, maximum_volume=1000,
        volume_step=1, full_spread_pips=0, slippage_price_per_fill=0,
        commission_percent_per_side=0,
    )

    trades, _, _ = backtest_signals(
        bars, [signal], RetestConfig(stop_buffer_atr=0.0), execution
    )

    assert trades.iloc[0]["exit_reason"] == "OPEN_AT_DATA_END"
    assert pd.isna(trades.iloc[0]["exit_time"])


def test_atr_stop_uses_configured_distance_from_next_bar_fill():
    bars = frame([
        (10.0, 10.2, 9.8, 10.0),
        (10.1, 11.0, 9.9, 10.5),
        (10.5, 11.0, 10.0, 10.6),
    ])
    signal = {
        "setup_id": "S1",
        "direction": "long",
        "signal_index": 0,
        "signal_time": bars.index[0],
        "entry_index": 1,
        "swing_index": 0,
        "bounce_index": 0,
        "zone_bottom": 9.8,
        "zone_top": 10.0,
        "ema": 10.0,
        "atr": 1.0,
        "confirmation_open": 9.5,
        "confirmation_high": 10.1,
        "confirmation_low": 9.4,
        "confirmation_close": 10.0,
    }
    execution = ExecutionConfig(
        starting_balance=10_000,
        risk_percent=1,
        pip_size=0.01,
        full_spread_pips=0,
        slippage_price_per_fill=0,
        commission_percent_per_side=0,
        minimum_volume=1,
        maximum_volume=1000,
        volume_step=1,
        maximum_spread_pips=0,
    )

    trades, _, _ = backtest_signals(
        bars, [signal],
        RetestConfig(stop_method="atr", atr_stop_multiplier=1.5, target_r=2.0),
        execution,
    )

    assert trades.iloc[0]["stop_price"] == pytest.approx(8.6)
    assert trades.iloc[0]["target_price"] == pytest.approx(13.1)


def test_opposite_signal_closes_existing_trade_at_next_bar_open():
    bars = frame([
        (10.0, 10.2, 9.8, 10.0),
        (10.0, 10.5, 9.5, 10.4),
        (10.5, 11.0, 10.0, 10.7),
    ])
    long_signal = {
        "setup_id": "S1",
        "direction": "long",
        "signal_index": 0,
        "signal_time": bars.index[0],
        "entry_index": 1,
        "swing_index": 0,
        "bounce_index": 0,
        "zone_bottom": 9.0,
        "zone_top": 9.5,
        "ema": 10.0,
        "atr": 1.0,
        "confirmation_open": 9.5,
        "confirmation_high": 10.1,
        "confirmation_low": 9.4,
        "confirmation_close": 10.0,
    }
    short_signal = {
        **long_signal,
        "setup_id": "S2",
        "direction": "short",
        "signal_index": 1,
        "signal_time": bars.index[1],
        "entry_index": 2,
        "zone_bottom": 10.5,
        "zone_top": 11.5,
    }
    execution = ExecutionConfig(
        starting_balance=10_000,
        risk_percent=1,
        pip_size=0.01,
        full_spread_pips=0,
        slippage_price_per_fill=0,
        commission_percent_per_side=0,
        minimum_volume=1,
        maximum_volume=1000,
        volume_step=1,
        maximum_spread_pips=0,
    )

    trades, _, _ = backtest_signals(
        bars, [long_signal, short_signal],
        RetestConfig(exit_method="opposite_signal", stop_buffer_atr=0.5),
        execution,
    )

    closed = trades[trades["exit_reason"] == "OPPOSITE_SIGNAL"]
    assert len(closed) == 1
    assert closed.iloc[0]["exit_time"] == bars.index[2]
    assert closed.iloc[0]["exit_price"] == pytest.approx(bars.iloc[2]["open"])
    assert len(trades) == 2


def test_time_stop_executes_at_next_bar_open_after_hold_limit():
    bars = frame([
        (10.0, 10.2, 9.8, 10.0),
        (10.0, 10.5, 9.5, 10.4),
        (10.6, 11.0, 10.2, 10.5),
    ])
    signal = {
        "setup_id": "S1",
        "direction": "long",
        "signal_index": 0,
        "signal_time": bars.index[0],
        "entry_index": 1,
        "swing_index": 0,
        "bounce_index": 0,
        "zone_bottom": 9.0,
        "zone_top": 9.5,
        "ema": 10.0,
        "atr": 1.0,
        "confirmation_open": 9.5,
        "confirmation_high": 10.1,
        "confirmation_low": 9.4,
        "confirmation_close": 10.0,
    }
    execution = ExecutionConfig(
        starting_balance=10_000,
        risk_percent=1,
        pip_size=0.01,
        full_spread_pips=0,
        slippage_price_per_fill=0,
        commission_percent_per_side=0,
        minimum_volume=1,
        maximum_volume=1000,
        volume_step=1,
        maximum_spread_pips=0,
    )

    trades, _, _ = backtest_signals(
        bars, [signal],
        RetestConfig(stop_buffer_atr=0.0, maximum_hold_bars=1),
        execution,
    )

    assert trades.iloc[0]["exit_reason"] == "TIME_STOP"
    assert trades.iloc[0]["exit_time"] == bars.index[2]
    assert trades.iloc[0]["exit_price"] == pytest.approx(bars.iloc[2]["open"])
