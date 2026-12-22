import pandas as pd
import numpy as np
import pytest
from scripts.carry_75 import indicators, opportunities, replay
from scripts.carry_uncertainty import intervals


def test_lag():
    days = pd.bdate_range('2019-01-01','2021-12-31')
    price = pd.Series(1+np.arange(len(days))*.0001,index=days)
    rates = pd.Series(.02,index=pd.period_range('2018-01','2022-01',freq='M'))
    f = indicators(price,rates)
    price.loc['2021-01':] = .8
    rates.loc['2020-12':] = -.03
    g = indicators(price,rates)
    pd.testing.assert_series_equal(f.loc['2021-01'],g.loc['2021-01'])
    assert g.loc['2021-02','rate']==-.03


def test_lagged_stop_and_sizing():
    index = pd.to_datetime(['2020-02-03','2020-02-04','2020-02-05','2020-03-02'])
    price = pd.Series([1.,.985,.98,1.01],index=index)
    first = pd.Period('2020-02','M')
    f = pd.DataFrame(dict(rate=[.02],trend=[-.02],distance=[.01]),index=[first])
    assert not opportunities(price,f,first,first+1,True)
    signals = opportunities(price,f,first,first+1,False)
    assert signals[0]['end']==index[2]
    assert replay(signals,step=1000)[0]['trades']==0
    stats,log = replay(signals)
    assert stats['ending']==pytest.approx(75+stats['gross']+stats['carry']-stats['fees'])
    assert replay(signals,mode='buffer')[1][0]['units'] < log[0]['units']
    assert replay(signals,mode='no_credit')[0]['carry'] < 0
    assert stats['over_budget']==1


def test_bootstrap_aligned():
    v=np.sin(np.arange(130)*.16)/1000
    bands=intervals(np.column_stack([v,-v]),draws=400)
    np.testing.assert_allclose(bands[0],-bands[1,[0,2,1]])
