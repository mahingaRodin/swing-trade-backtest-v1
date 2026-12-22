from types import SimpleNamespace

import pandas as pd
import pytest

from scripts.small_momentum import order, run


def market():
    index=pd.date_range('2026-07-27',periods=320,freq='15min',tz='UTC')
    x=pd.DataFrame(dict(open=1500.,high=1501.,low=1499.,close=1500.),index=index)
    signal=SimpleNamespace(entry_time=index[36],side=1,atr=20.,regime='bull')
    return x,signal


def test_one_minimum_only():
    x,r=market()
    a=order(x,'ETH',r,'runner',1)
    rows=pd.DataFrame([a,a]).itertuples(index=False)
    trades=run(rows)
    assert len(trades)==1 and trades[0]['units']==1
    assert trades[0]['quantity']==.01 and trades[0]['planned']<=.75
    assert run(pd.DataFrame([dict(a,risk=.751)]).itertuples(index=False))==[]


def test_roll_and_stop():
    x,r=market()
    b=order(x,'ETH',r,'runner',1,True)
    assert b['financing']==pytest.approx(2*.15*b['entry']*.01/365)
    assert b['exit_time']==r.entry_time+pd.Timedelta(hours=48)
    x.loc[r.entry_time,['high','low']]=[1700,1200]
    a=order(x,'ETH',r,'runner',1)
    assert a['ambiguous'] and a['net']==pytest.approx(-a['risk'])


def test_end_month_and_friday():
    x,r=market()
    x.index+=pd.Timedelta(days=4)
    r.entry_time=x.index[36]
    a=order(x,'ETH',r,'runner',1,True)
    assert a['exit_time']==pd.Timestamp('2026-07-31 20:00',tz='UTC')
    assert a['financing']==0


def test_scaled_order_floor_and_gap():
    from scripts.size_check import replay
    x,r=market()
    r.atr=15
    a=order(x,'ETH',r,'runner',1,True)
    rows=[*pd.DataFrame([a]).itertuples(index=False)]
    assert replay(rows,True)[0]['units']==1
    assert replay(rows,False)[0]['units']==2
    missing=x.drop(x.index[40])
    with pytest.raises(ValueError):
        order(missing,'ETH',r,'runner',1,True)
    b=order(missing,'ETH',r,'runner',1,True,gap_stress=True)
    assert b['reason']=='gap_stress' and b['net']<0
