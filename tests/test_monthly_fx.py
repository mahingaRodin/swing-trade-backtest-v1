import pandas as pd
import numpy as np
import pytest
from scripts.monthly_fx import signals, run


def prices():
    dates = pd.bdate_range('2019-01-01', '2021-12-31')
    return pd.DataFrame({'GBPUSD': 1.2 + np.arange(len(dates))*.0002}, index=dates)


def test_first_fixing_excludes_current_month():
    x = prices()
    changed = x.copy()
    changed.loc['2021-01':] *= .5
    for old, new in zip(signals(x), signals(changed)):
        assert old.loc['2021-01-01','GBPUSD'] == new.loc['2021-01-01','GBPUSD']


def test_stop_executes_on_next_observation():
    x = prices()
    x.loc['2021-01-04', 'GBPUSD'] = 1.1
    x.loc['2021-01-05', 'GBPUSD'] = 1.09
    trades, stats = run(x, '2021', '2021')
    assert trades.iloc[0].reason == 'stop'
    assert trades.iloc[0].end == pd.Timestamp('2021-01-05')
    assert trades.iloc[0].exit == 1.09
    assert stats['net'] == pytest.approx(trades.gross.sum()-trades.costs.sum())


def test_lot_floor():
    t, s = run(prices(), '2021', '2021', 100)
    assert t.empty and s['skipped'] == 12 and s['net'] == 0
    t, _ = run(prices(), '2021', '2021', 100, step=1)
    assert (t.units < 1000).all() and len(t) == 12
