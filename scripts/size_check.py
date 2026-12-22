"""Recheck sizing and entry hypotheses on previously examined crypto proxies."""
import json
import numpy as np
import pandas as pd

from scripts.small_momentum import ASSETS, END, ROOT, SPLIT, features, load, order, setups
from quant.v2.execution import simulate
from quant.v2.validation import stats


def variants(x):
    b = features(x,'swing')
    known = ~b.regime.isin(['uncertain','extreme'])
    breakout = np.select([b.close>b.upper,b.close<b.lower],[1,-1])
    failed = np.select([(b.low<b.lower)&(b.close>b.lower)&(b.close>b.open),
                        (b.high>b.upper)&(b.close<b.upper)&(b.close<b.open)],[1,-1])
    yield 'pullback', setups(x)
    for name,side in [('breakout',breakout),('failed_break',failed)]:
        mask = known & (side!=0) & (side==b.confirm)
        if name=='breakout':
            mask &= side==b.trend
        yield name,b.assign(side=side)[mask]


def replay(rows,minimum):
    trades = simulate(rows,1,minimum_only=minimum)
    cash = 150.
    for t in trades:
        t['total_lots'] = t['lots']*t['units']
        t['total_quantity'] = t['quantity']*t['units']
        assert t['planned']<=cash*.005+1e-10 and t['total_lots']<=100
        assert t['margin']*t['units']<=cash+1e-10
        cash = t['balance']
    return trades


def main():
    out = ROOT.parents[1]/'processed'/'size_check'/pd.Timestamp.now(tz='UTC').strftime('%Y%m%dT%H%M%S')
    out.mkdir(parents=True)
    print(out,flush=True)
    audit,orders = {},[]
    for s in ASSETS:
        x = load(s,audit)
        for name,frame in variants(x):
            for r in frame.itertuples():
                for cost in (0,1,2):
                    result = order(x,s,r,'runner',cost,True,gap_stress=True)
                    if isinstance(result,dict):
                        orders.append(dict(**result,signal=name,cost=cost))
    (out/'audit.json').write_text(json.dumps(audit,indent=2))
    df = pd.DataFrame(orders).sort_values(['entry_time','symbol'])
    summary,windows,journal = [],[],[]
    for (signal,cost),group in df.groupby(['signal','cost']):
        for market in ('all','ETH'):
            g = group if market=='all' else group[group.symbol=='ETHUSD']
            train = list(g[g.entry_time<SPLIT].itertuples(index=False))
            test = list(g[g.entry_time>=SPLIT].itertuples(index=False))
            for minimum in (True,False):
                key = dict(signal=signal,cost=cost,market=market,minimum=minimum)
                early = stats(replay(train,minimum))
                trades = replay(test,minimum)
                summary.append(dict(**key,early=early['final'],early_n=early['n'],**stats(trades)))
                journal.extend(dict(**t,market=market,minimum=minimum,period='continuous') for t in trades)
                for start in pd.date_range(SPLIT,END-pd.DateOffset(months=5),freq='MS'):
                    end = start+pd.DateOffset(months=5)
                    closed = replay([r for r in test if start<=r.entry_time<end],minimum)
                    windows.append(dict(**key,start=start,**stats(closed)))
                    if end==END:
                        journal.extend(dict(**t,market=market,minimum=minimum,period='latest') for t in closed)
    for name,data in [('summary',summary),('windows',windows),('trades',journal)]:
        pd.DataFrame(data).to_csv(out/(name+'.csv'),index=False)


if __name__=='__main__':
    main()

