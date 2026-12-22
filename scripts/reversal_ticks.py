"""Replay the locked reversal rule on the 2025 Fusion Markets tick cache."""
from pathlib import Path
import gzip
import os

import pandas as pd
import numpy as np

from scripts.reversal_75 import OUT, entry_rule
from scripts.london_75 import SCALE, RATE, account


def replay(ticks, start, slip):
    ticks = ticks[(ticks[:,1]>0)&(ticks[:,2]>=ticks[:,1])]
    ms,bid,ask = ticks.T
    a,b,d = np.searchsorted(ms,start+60000*np.array([0,240,480]))
    if a==b or d>=len(ms):
        return None
    minute = (ms[a:b]-start)//60000
    mid = (bid[a:b]+ask[a:b])/(2*SCALE)
    first = np.r_[0,np.flatnonzero(np.diff(minute))+1]
    last = np.r_[first[1:],len(mid)]-1
    rows = np.column_stack([minute[first],mid[first],np.maximum.reduceat(mid, first),
                            np.minimum.reduceat(mid, first),mid[last]])
    decision = entry_rule(rows,True)
    if decision is None:
        return None
    k,side,distance = decision
    i = a+first[k]
    if ask[i]-bid[i]>10:
        return None
    reference = (ask[i]+bid[i])/2
    entry = (ask[i] if side==1 else bid[i])+side*slip
    distance = round(distance*SCALE,4)
    stop = reference-side*distance
    target = reference+side*2*distance
    quotes = bid if side==1 else ask
    change = side*(quotes[i:d+1]-reference)
    hits = np.flatnonzero((change<=-distance)|(change>=2*distance))
    j = i+hits[0] if hits.size else d
    move = side*(quotes[j]-reference)
    reason = 'time' if j==d else 'stop' if move<=-distance else 'target'
    price = (target if reason=='target' else quotes[j])-side*slip
    fee = RATE*(entry+price)
    return dict(entry_ms=ms[i],exit_ms=ms[j],side=side,entry=entry/SCALE,exit=price/SCALE,
                reason=reason,fee=fee/SCALE,net=(side*(price-entry)-fee)/SCALE,
                risk=(side*(entry-stop)+slip+RATE*(entry+stop-side*slip))/SCALE)


if __name__=='__main__':
    OUT.mkdir(exist_ok=True,parents=True)
    cache=Path(os.environ['APPDATA'])/'Spotware/Cache/fusionmarkets/BacktestingCache'
    folder, = [p.parent for p in cache.rglob('GBPUSD/t1/20250102.zticks')]
    signals = {2:[],20:[]}
    for date in pd.bdate_range('2025-01-01','2025-12-31',tz='Europe/London'):
        with gzip.open(folder/date.strftime('%Y%m%d.zticks')) as stream:
            ticks=np.frombuffer(stream.read(),dtype='<i8').reshape(-1,3)
        for slip in signals:
            trade = replay(ticks,int((date+pd.Timedelta(hours=8)).timestamp()*1000),slip)
            if trade:
                signals[slip].append(dict(day=date.date(),**trade))
    summaries=[]
    for slip, orders in signals.items():
        for step in (1,1000):
            for first in range(9):
                batch = [t for t in orders if not first or first<=t['day'].month<first+5]
                stats,log = account(batch,step,buffer_pips=2)
                summaries.append(dict(first=first,slip=slip/10,**stats))
                if not first and log:
                    pd.DataFrame(log).to_csv(OUT/f'fusion-{slip}-{step}.csv',index=False)
    df=pd.DataFrame(summaries)
    df.round(6).to_csv(OUT/'fusion.csv',index=False)
    print(df.query('first==0').round(4).to_string(index=False))
    print(df.query('first>0 and step==1').groupby('slip').end.agg(['mean','min','max']))
