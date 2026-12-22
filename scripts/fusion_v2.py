"""Independent quote replay of 2025 GBPUSD entries and archive clock audit."""
import argparse
import gzip
from pathlib import Path
import numpy as np
import pandas as pd
from quant.v2.signals import load,spec
from quant.v2.execution import simulate
from quant.v2.validation import stats


def replay(r,quotes,p):
    stamps,bid,ask = quotes.T
    i = stamps.searchsorted(r.entry_time.value//10**6)
    end = stamps.searchsorted(r.entry_time.replace(hour=20,minute=0).value//10**6)
    if i>=end or stamps[i]-r.entry_time.value//10**6>=60000:
        return None
    d = r.side
    slip = p['slip']
    spread = (ask[i]-bid[i])/1e5
    if spread>p['max_spread']:
        return None
    entry = (ask[i] if d>0 else bid[i])/1e5+d*slip
    distance = abs(r.target-r.sl)/3
    ref = (ask[i]+bid[i])/2e5
    sl,target = ref-d*distance,ref+d*2*distance
    if d*(entry-sl)<=spread+p['min_stop'] or d*(target-entry)<=0:
        return None
    rate = p['commission']
    cost = spread+2*slip+rate*2*entry
    if cost>p['max_cost_fraction']*abs((ask[i]+bid[i])/2e5-sl):
        return None
    prices = (bid if d>0 else ask)[i:end]/1e5
    hit = np.flatnonzero((d*(prices-sl)<=0)|(d*(prices-target)>=0))
    j = hit[0] if len(hit) else len(prices)-1
    price = d*min(d*prices[j],d*target)-d*slip
    fee = rate*(entry+price)
    path = d*(prices[:j+1]-d*slip-entry)-rate*(entry+prices[:j+1]-d*slip)
    risk = d*(entry-sl)+slip+rate*(entry+sl-d*slip)
    return dict(symbol='GBPUSD',strategy=r.strategy,side=d,entry_time=pd.to_datetime(stamps[i],unit='ms',utc=True),
        exit_time=pd.to_datetime(stamps[i+j],unit='ms',utc=True),entry=entry,price=price,sl=sl,target=target,
        risk=risk,net=d*(price-entry)-fee,margin=entry*p['margin_rate'],fee=fee,slip=2*slip,
        mae=path.min(),mfe=path.max(),ambiguous=False)


def main(folder,cache):
    x = load('GBPUSD',{}).close
    labels = pd.read_csv(folder/'labels.csv',parse_dates=['entry_time'])
    df = labels[(labels.symbol=='GBPUSD')&labels.allowed&(labels.entry_time.dt.year==2025)
                &labels.strategy.isin(['mean2','breakout','momentum','sweep','retest'])]
    df = df.sort_values(['entry_time','score','strategy'],ascending=[True,False,True])
    audit,orders = [],[]
    p = spec('GBPUSD')
    for day in pd.bdate_range('2025-01-01','2025-12-31',tz='UTC'):
        with gzip.open(cache/f'{day:%Y%m%d}.zticks') as f:
            a = np.frombuffer(f.read(),dtype='<i8').reshape(-1,3)
        a = a[(a[:,1]>0)&(a[:,2]>=a[:,1])]
        rows = df[df.entry_time.dt.normalize()==day]
        if not len(a):
            if len(rows):
                raise ValueError(day)
            continue
        if (np.diff(a[:,0])<0).any():
            raise ValueError('unordered quotes')
        mid = pd.Series((a[:,1]+a[:,2])/2e5,index=pd.to_datetime(a[:,0],unit='ms',utc=True)).resample('min').last()
        aligned = x.reindex(mid.index)
        raw = x.reindex((mid.index.tz_localize(None)+pd.Timedelta(hours=5)).tz_localize('Europe/London').tz_convert('UTC'))
        audit.append(dict(date=day,corrected_pips=(mid-aligned).abs().median()*1e4,
            original_pips=pd.Series(np.abs(mid.values-raw.values)).median()*1e4,n=len(rows)))
        for row in rows.itertuples(index=False):
            order = replay(row,a,p)
            if order:
                orders.append(order)
    pd.DataFrame(audit).to_csv(folder/'clock.csv',index=False)
    table = pd.DataFrame(orders)
    table.to_csv(folder/'fusion_candidates.csv',index=False)
    out = []
    for step in [1,1000]:
        for first in range(9):
            batch = table if not first else table[table.entry_time.dt.month.between(first,first+4)]
            trades = simulate(batch.itertuples(index=False),step)
            out.append(dict(step=step,first=first,**stats(trades)))
    pd.DataFrame(out).to_csv(folder/'fusion.csv',index=False)


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('folder',type=Path)
    parser.add_argument('cache',type=Path)
    args = parser.parse_args()
    main(args.folder,args.cache)

