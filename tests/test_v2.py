from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from quant.v2.execution import outcome,simulate
from quant.v2.signals import signals,spec
from quant.v2.validation import stats


@pytest.mark.parametrize('mode',['swing','intraday'])
def test_append_only(mode):
    rng = np.random.default_rng(14)
    idx = pd.date_range('2023-01-01',periods=9000,freq='15min',tz='UTC')
    x = 1.2+np.cumsum(rng.normal(0,.0002,len(idx)))
    df = pd.DataFrame(dict(open=x,close=x+.0001,high=x+.0003,low=x-.0003),index=idx)
    cut = idx[7200]
    def past(data):
        s = signals(data,'EURUSD',mode)
        return s[s.entry_time<=cut].reset_index(drop=True)
    assert len(past(df))>0
    pd.testing.assert_frame_equal(past(df.iloc[:7200]),past(df))


@pytest.mark.parametrize('s',['WTI','BRENT'])
def test_unknown(s):
    with pytest.raises(ValueError):
        spec(s)


def example():
    idx = pd.date_range('2025-01-07 09:59',periods=601,freq='min',tz='UTC')
    prices = np.tile([1.2,1.2,1.2,1.2,.00004],(601,1))
    r = SimpleNamespace(entry_time=idx[1],side=1,atr=.001,strategy='breakout')
    return r,(idx,prices),spec('EURUSD')


def test_barriers():
    r,tape,p = example()
    tape[1][1,1:3] = [1.21,1.19]
    a = outcome(r,tape,p)
    assert a['ambiguous'] and a['net']==pytest.approx(-a['risk'])
    assert outcome(r,tape,p,optimistic=True)['net']>0
    assert outcome(r,tape,p,events=[r.entry_time])['reject']=='event'


def test_gap_and_flat():
    r,tape,p = example()
    assert outcome(r,tape,p)['net']<0
    tape[1][2,:4] = 1.19
    a = outcome(r,tape,p)
    assert a['net']<-a['risk']


def test_shared_cap_and_lock():
    r,tape,p = example()
    a = outcome(r,tape,p)
    rows = pd.DataFrame([dict(a,symbol=s,strategy='momentum') for s in ['EURUSD','GBPUSD']])
    assert not simulate(rows.itertuples(index=False),1000)
    t = simulate(rows.itertuples(index=False),1)
    assert len(t)==1 and t[0]['planned']<=.75
    rows.loc[0,'mae']=-.05
    rows.loc[1,'entry_time']+=pd.Timedelta(days=1)
    assert simulate(rows.itertuples(index=False),1)[0]['locked']
    assert len(simulate(rows.itertuples(index=False),1))==1
    assert stats([])['final']==150



def test_partial_lots_and_costs():
    r,tape,p = example()
    a = outcome(r,tape,p,profile='partial')
    b = outcome(r,tape,p)
    assert a['net']==pytest.approx(b['net'])
    rows = pd.DataFrame([dict(a,symbol='EURUSD',strategy='breakout')])
    t = simulate(rows.itertuples(index=False),1)
    assert len(t)==1 and t[0]['units']%10==0
    assert outcome(r,tape,p,cost=2)['net']<b['net']


def test_cooldown_and_reduced_risk():
    r,tape,p = example()
    a = outcome(r,tape,p)
    a.update(net=-a['risk'],mae=-a['risk'],symbol='GBPUSD',strategy='breakout')
    rows = pd.DataFrame([dict(a,entry_time=a['entry_time']+pd.Timedelta(days=i),
        exit_time=a['exit_time']+pd.Timedelta(days=i)) for i in range(5)])
    journal = []
    t = simulate(rows.itertuples(index=False),1,journal=journal)
    assert t[2]['planned'] < t[0]['planned']*.51
    assert journal[0][-1]=='cooldown' and len(t)==4


def test_rolling_counts():
    r,tape,p = example()
    a = outcome(r,tape,p)
    trades = [dict(a,pnl=1 if i<12 else -1,dd=0,units=1) for i in range(16)]
    s = stats(trades)
    assert s['rolling_count']==2 and s['consistent']==.5 and s['loss_run']==4
