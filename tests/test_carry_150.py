import pandas as pd
import pytest
from scripts.carry_150 import simulate
from scripts.carry_75 import replay


def trade(start,end,a,b,side=1):
    path = pd.Series([a,b],index=pd.to_datetime([start,end]))
    return dict(entry=a,exit=b,side=side,start=path.index[0],end=path.index[1],
                month=path.index[0].to_period('M'),rate=side*.02,distance=.01,path=path)


def test_control_matches_existing():
    t=[trade('2020-01-02','2020-02-03',.7,.71), trade('2020-02-03','2020-03-02',.71,.69)]
    for buffer,mode in [(1,'base'),(2,'buffer')]:
        actual, _ = simulate(t,roll=False,buffer=buffer)
        reference, _ = replay(t,cash=150,mode=mode)
        for k in ['pf','ending','dd_pct','over_budget','carry']:
            assert actual[k]==pytest.approx(reference[k])


@pytest.mark.parametrize('end,side,save',[('2020-01-31',1,False),('2020-02-03',-1,False),('2020-02-03',1,True)])
def test_turnover(end,side,save):
    t=[trade('2020-01-02',end,.7,.71), trade('2020-02-03','2020-03-02',.71,.69,side)]
    stats,rows=simulate(t,roll=True,buffer=2)
    assert stats['rolled']==int(save)
    expected=min(x['units'] for x in rows)*.0003*(.7+.71) if save else 0
    assert rows[-1]['savings']==pytest.approx(expected)
    assert stats['ending']==pytest.approx(150+sum(x['gross'] for x in rows)+stats['carry']-stats['fees'])
    assert simulate(t,roll=True,buffer=2,step=1000)[0]['active_months']==0
