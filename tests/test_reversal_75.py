import numpy as np
import pytest
from scripts.reversal_75 import entry_rule, opportunity, cost
from scripts.reversal_ticks import replay


def bars():
    rows = np.empty((481, 5))
    rows[:,0] = np.arange(481)
    rows[:,1:] = [1.25,1.251,1.249,1.25]
    rows[64,1:] = [1.25,1.2515,1.2499,1.2514]
    return rows


def test_next_minute_and_ambiguous_exit():
    rows = bars()
    assert entry_rule(rows,False)[:2] == (65,1)
    assert entry_rule(rows,True)[:2] == (70,-1)
    rows[70,1:] = [1.25,1.252,1.247,1.25]
    t = opportunity(rows,True)
    assert t['reason']=='stop'
    assert cost(t,.2)['net'] == pytest.approx(-cost(t,.2)['risk'])


def test_missing_or_late_signal():
    rows = bars()
    assert entry_rule(rows[1:],True) is None
    rows[65:96,4] = 1.2515
    assert entry_rule(rows,True) is None


def test_bid_ask_reversal_and_gap():
    rows = bars()
    ticks=[]
    for m,o,h,l,c in rows:
        for i,x in enumerate((o,h,l,c)):
            mid=round(x*100000)
            ticks.append([int(m)*60000+i*1000,mid-1,mid+1])
    ticks[70*4+1][1:] = [125199,125201]
    result = replay(np.array(ticks),0,2)
    assert result['entry_ms']==70*60000
    assert result['entry']==1.24997
    assert result['exit']==1.25203
    assert result['reason']=='stop'
    assert result['net'] < -result['risk']
