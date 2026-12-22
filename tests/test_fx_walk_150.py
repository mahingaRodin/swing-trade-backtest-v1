import numpy as np
import pandas as pd
import pytest

from scripts.fx_search_150 import PAIRS, RULES, choose, prepare, run, paths
from scripts.fx_walk_150 import pick, size_limit


def sample():
    dates = pd.bdate_range('2010-01-01','2019-02-01')
    prices = pd.DataFrame(
        {c:1 + np.arange(len(dates))*.0001 + .002*np.sin(np.arange(len(dates))/(i+1))
         for i,c in enumerate(PAIRS)}, index=dates)
    rates = pd.DataFrame(.02,index=pd.period_range('2009-01','2019-02',freq='M'),columns=PAIRS)
    return prices,rates


def test_choices_ignore_future():
    prices,rates = sample()
    first = prepare(prices,rates)
    i = prices.index.get_loc('2018-01-02')
    prices.iloc[i:] *= .5
    rates.loc['2017-12':] = -.03
    second = prepare(prices,rates)
    for rule in RULES:
        assert choose(first,i,rule)==choose(second,i,rule)
    grid=[('AUD','month',3),('trend','week',2)]
    assert pick(first,2018,grid)==pick(second,2018,grid)


def test_budget_and_gap_risk():
    a = (0,1,0,1,.7,.01,.02,np.array([0,1]),np.array([0.,-.03]))
    dates = pd.date_range('2025-01-01',periods=2)
    limit,required = size_limit(a)
    assert required == pytest.approx(1000*(.02+.7*.0006)/.0025)
    assert limit == 18
    stats,rows=run([a],dates,detail=True)
    assert rows[0]['units']==limit and stats['overruns']==1
    assert run([a],dates,step=1000)[0]['ending']==150


def test_saved_fees_require_same_currency():
    a=(0,1,0,1,1.,.01,.02,np.array([0,1]),np.zeros(2))
    b=(1,2,1,*a[3:])
    _,rows=run([a,b],pd.date_range('2025-01-01',periods=3),detail=True)
    assert rows[1]['fee']==pytest.approx(.0006*rows[1]['units'])


def test_no_entry_after_cutoff():
    tape=prepare(*sample())
    cutoff=pd.Timestamp('2018-01-01')
    for _,j,*_ in paths(tape,'AUD','month',3,pd.Timestamp('2016-01-01'),cutoff):
        assert tape[0][j]<=cutoff
