"""Fixed minimum CFD simulation. Public exchange proxies, no order submission."""
from math import ceil
from hashlib import sha256
import json
import numpy as np
import pandas as pd

from scripts.fetch_small import ROOT, ASSETS
from quant.v2.signals import features
from quant.v2.execution import simulate
from quant.v2.validation import stats, bootstrap

# Underlying per 0.01 lot, tick, scenario spread in basis points.
SPECS = {'ETH':(.01,.01,27), 'BTC':(.01,.01,4), 'LTC':(.01,.01,80),
         'BCH':(.01,.01,80), 'XLM':(100,.00001,35)}
RULES = {'original':(1.5,2,False), 'trend':(1.5,2,True),
         'shorter':(1.,1.5,False), 'runner':(2.,3.,False)}
SPLIT = pd.Timestamp('2025-01-01',tz='UTC')
END = pd.Timestamp('2026-12-01',tz='UTC')


def load(asset,audit):
    parts=[]
    for month in pd.period_range('2022-01','2026-11',freq='M'):
        path=ROOT/f'{asset}USDT-15m-{month}.zip'
        audit[path.name]=sha256(path.read_bytes()).hexdigest()
        df=pd.read_csv(path,header=None,usecols=range(5))
        df.index=pd.to_datetime(df.pop(0),unit='us' if month.year>=2025 else 'ms',utc=True)
        df.columns=['open','high','low','close']
        if not (df.index.strftime('%Y-%m')==str(month)).all():
            raise ValueError(path)
        parts.append(df)
    x=pd.concat(parts)
    if (not x.index.is_unique or not x.index.is_monotonic_increasing or not np.isfinite(x.values).all()
        or (x.low<=0).any() or (x.high<x[['open','close']].max(axis=1)).any()
        or (x.low>x[['open','close']].min(axis=1)).any() or not x.index.equals(x.index.floor('15min'))):
        raise ValueError(asset)
    audit[asset]=dict(rows=len(x),missing=len(pd.date_range('2022-01-01',END.tz_localize(None),
        freq='15min',inclusive='left'))-len(x))
    return x


def setups(x):
    b=features(x,'swing')
    c=b.close
    up=(b.e20>b.e50)&(b.e50>b.e200)&(b.low<=b.e20)&(c>b.e20)&(b.mom>0)&(b.z<2)
    down=(b.e20<b.e50)&(b.e50<b.e200)&(b.high>=b.e20)&(c<b.e20)&(b.mom<0)&(b.z>-2)
    b['side']=np.select([up,down],[1,-1])
    return b[(b.side!=0)&(b.side==b.trend)&(b.side==b.confirm)&~b.regime.isin(['uncertain','extreme'])]


def order(x,s,r,rule,cost,overnight=False,*,gap_stress=False):
    size,tick,bps=SPECS[s]
    mult,target_r,trend=RULES[rule]
    t=r.entry_time
    d=r.side
    if t.day_of_week>=5 or not 6<=t.hour<18 or (trend and r.regime not in ('bull','bear','weak')):
        return 'session_or_filter'
    i=x.index.searchsorted(t)
    if i<20 or i>=len(x) or x.index[i]!=t or t-x.index[i-20]!=pd.Timedelta(hours=5):
        return 'stale'
    # Bar opens at t. Stop and target use executable opposite-side quotes.
    ref=x.open.iat[i]
    half=ceil(ref*bps*cost/20000/tick)*tick
    slip=ceil(ref*.0002*cost/tick)*tick
    width=ceil(mult*r.atr/tick)*tick
    if 2*(half+slip)>.35*width:
        return 'cost'
    entry=ref+d*(half+slip)
    sl=ref-d*width
    tp=ref+d*ceil(width*target_r/tick)*tick
    risk=(width+half+2*slip)*size
    until=t.replace(hour=19,minute=45)
    if overnight:
        # No weekend, month, training or window crossover. Reserve full financing up front.
        friday=until+pd.Timedelta(days=4-t.day_of_week)
        month_end=until+pd.offsets.MonthEnd(0)
        until=min(t+pd.Timedelta(hours=47,minutes=45),friday,month_end)
    annual=.15 if d>0 else {'ETH':.10,'BTC':.075}.get(s,.15)
    daily=annual/365*entry*size*cost
    risk+=daily*(until.date()-t.date()).days
    j=x.index.searchsorted(until)
    gap = j-i!=(until-t).total_seconds()/900
    if j>=len(x) or x.index[j]!=until or (gap and not gap_stress):
        raise ValueError(f'Incomplete execution path {s} {t}')
    q=x.iloc[i:j+1]
    good=(q.high if d>0 else q.low).to_numpy()-d*half
    bad=(q.low if d>0 else q.high).to_numpy()-d*half
    hit=d*(bad-sl)<=0
    if gap:
        # Stress assumption: trigger the stop across any missing interval.
        hit[1:] |= (q.index[1:]-q.index[:-1])>pd.Timedelta(minutes=15)
    take=d*(good-tp)>=0
    which=np.flatnonzero(hit|take)
    k=which[0] if len(which) else len(q)-1
    if hit[k]:
        price=d*min(d*sl,d*q.open.iat[k]-half)
        reason='gap_stress' if gap and k and q.index[k]-q.index[k-1]>pd.Timedelta(minutes=15) else 'stop'
    elif take[k]:
        price=tp
        reason='target'
    else:
        price=q.close.iat[k]-d*half
        reason='time'
    price-=d*slip
    close_time=q.index[k]+pd.Timedelta(minutes=15)
    nights=(close_time.date()-t.date()).days+int(close_time.hour>=22)
    financing=daily*nights
    net=d*(price-entry)*size-financing
    worst=min(net,(d*(bad[:k]-entry)-slip).min(initial=0)*size-financing)
    best=max(net,(d*(good[:k]-entry)-slip).max(initial=0)*size)
    return dict(symbol=s+'USD',strategy=rule,side=d,entry_time=t,exit_time=q.index[k]+pd.Timedelta(minutes=15),
        quantity=size,lots=.01,entry=entry,price=price,sl=sl,tp=tp,reason=reason,financing=financing,fee=0.,slip=2*slip*size,
        spread=2*half*size,margin=entry*size/10,risk=risk,net=net,mae=worst,mfe=best,
        ambiguous=bool(hit[k] and take[k]))


def run(rows,journal=None):
    return simulate(rows,1,journal=journal,minimum_only=True)


def main():
    out=ROOT.parents[1]/'processed'/'small'/pd.Timestamp.now(tz='UTC').strftime('%Y%m%dT%H%M%S')
    out.mkdir(parents=True)
    print(out,flush=True)
    audit,positions,windows,summary,training,rejects={ },[],[],[],[],[]
    inputs={}
    for s in ASSETS:
        x=load(s,audit)
        inputs[s]=(x,list(setups(x).itertuples()))
    (out/'audit.json').write_text(json.dumps(audit,indent=2))
    def collect(rule,cost,train):
        base=rule.removesuffix("_48h")
        orders=[]
        for s,(x,rows) in inputs.items():
            for r in rows:
                if (r.entry_time<SPLIT)!=train:
                    continue
                a=order(x,s,r,base,cost,rule!=base)
                if isinstance(a,str):
                    rejects.append((cost,'all',r.entry_time,s,rule,a))
                else:
                    orders.append(a)
        return list(pd.DataFrame(orders).sort_values(['entry_time','symbol']).itertuples(index=False))
    for rule in RULES:
        normal=run(collect(rule,1,True))
        stress=run(collect(rule,2,True))
        a,b=stats(normal),stats(stress)
        score=min(a['final'],b['final'])-150*max(a['dd'],b['dd']) if min(len(normal),len(stress))>=30 else -1e6
        training.append(dict(rule=rule,score=score,stress_final=b['final'],stress_n=b['n'],**a))
    winner=max(training,key=lambda v:v['score'])['rule']
    pd.DataFrame(training).to_csv(out/'training.csv',index=False)
    (out/'selected.txt').write_text(winner)
    for rule in dict.fromkeys(['original',winner,'original_48h',winner+'_48h']):
        for cost in [1,1.5,2]:
            orders=collect(rule,cost,False)
            for market in ['all',*ASSETS]:
                rows=[a for a in orders if market=='all' or a.symbol==market+'USD']
                journal=[]
                trades=run(rows,journal)
                rejects.extend((cost,market,*item) for item in journal)
                key=dict(rule=rule,cost=cost,market=market)
                positions.extend(dict(**key,**a) for a in trades)
                summary.append(dict(**key,**stats(trades),**bootstrap(trades)))
                for t in pd.date_range(SPLIT,END-pd.DateOffset(months=5),freq='MS'):
                    batch=[a for a in rows if t<=a.entry_time<t+pd.DateOffset(months=5)]
                    sub=run(batch)
                    windows.append(dict(**key,start=t,**stats(sub)))
                    if t==END-pd.DateOffset(months=5):
                        pd.DataFrame(sub).to_csv(out/f'latest_{rule}_{market}_{cost}.csv',index=False)
    for name,data in [('windows',windows),('summary',summary),('trades',positions)]:
        pd.DataFrame(data).to_csv(out/(name+'.csv'),index=False)
    pd.DataFrame(rejects,columns=['cost','market','time','symbol','rule','reason']).to_csv(out/'rejections.csv',index=False)
    print(winner)


if __name__=='__main__':
    main()
