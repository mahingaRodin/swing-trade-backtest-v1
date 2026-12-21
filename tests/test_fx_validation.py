import numpy as np
import pandas as pd
import pytest
from scripts.fx_validation import features, simulate


def sample():
    idx = pd.date_range('2026-01-01', '2026-02-03 18:00', freq='h', tz='UTC')
    df = pd.DataFrame(dict(open=1.1, close=1.1, high=1.1005, low=1.0995), index=idx)
    df.loc['2026-02-02 08:00', 'close'] = 1.1004
    df.loc['2026-02-02 09:00', ['high','low']] = [1.12,1.08]
    return df


def test_current_candle_does_not_change_entry():
    df = sample()
    t = pd.Timestamp('2026-02-02 09:00', tz='UTC')
    for adaptive in (False, True):
        cols = ['side','atr','prev']
        original = features(df, adaptive).loc[t, cols]
        changed = df.copy()
        changed.loc[t:, ['close','high']] = 2.
        pd.testing.assert_series_equal(original, features(changed, adaptive).loc[t, cols])


def test_small_account_skips_and_ambiguous_candle_loses():
    df = sample()
    assert simulate(df, 2026, False, capital=100)[0].empty
    trades, _ = simulate(df, 2026, False)
    first = trades.iloc[0]
    assert first.start.hour == 9 and first.reason == 'stop'
    assert -25 <= first.net < 0
    assert first.units % 1000 == 0
    assert first.net == pytest.approx((first.exit-first.entry)*first.units-first.costs)


def test_gap_prevents_entry():
    df = sample().drop(pd.Timestamp('2026-02-02 09:00', tz='UTC'))
    trades, _ = simulate(df, 2026, False)
    assert not (trades.side == 1).any()
