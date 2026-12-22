"""Compare FX rules under fixed $150 capital, 0.25% sizing budget. Offline only."""
from itertools import product
import numpy as np
import pandas as pd

from scripts.carry_75 import data, ROOT, BUDGET
from scripts.carry_150 import CAPITAL

OUT = ROOT/'data/processed/fx_search_150'
PAIRS = ['AUD','NZD','GBP','EUR']
RULES = ['AUD','strong_carry','aligned','trend','reversion']
START = pd.Timestamp('2001-01-01')
SPLIT = pd.Timestamp('2016-01-01')
END = pd.Timestamp('2026-11-02')


def prepare(prices, rates):
    p = prices[PAIRS]
    # Use only the previous fixing for signal strength and volatility.
    vol = p.diff().rolling(60).std().shift(1)
    normalized = vol/p.shift(1)
    policy = rates[PAIRS].reindex(p.index.to_period('M')-2).to_numpy()
    trend = p.pct_change(252,fill_method=None).shift(1).to_numpy()
    short = p.pct_change(20,fill_method=None).shift(1).to_numpy()
    return p.index, p.to_numpy(), vol.to_numpy(), normalized.to_numpy(), policy, trend, short


def schedule(index,frequency,start,end):
    first,last = index.searchsorted([start,end])
    if last>=len(index):
        raise ValueError('End fixing unavailable')
    dates = index[first:last]
    if frequency=='month':
        labels = dates.to_period('M')
    elif frequency=='half':
        labels = dates.month*2+(dates.day>=16).astype(int)
    else:
        labels = dates.to_period('W-FRI')
    change = np.flatnonzero(labels[1:]!=labels[:-1])+first+1
    return np.r_[first,change,last]


def choose(prepared,i,rule):
    _,_,_,v,r,t,s=prepared
    rate, trend = r[i], t[i]
    if rule=='AUD':
        score = np.array([rate[0],0.,0.,0.])
    elif rule=='strong_carry':
        score = rate/v[i]
    elif rule=='aligned':
        score = np.where(rate*trend>0,rate/v[i],0.)
    elif rule=='trend':
        score = trend/v[i]
    elif rule=='reversion':
        score = -s[i]/v[i]
    else:
        raise ValueError(rule)
    if not np.isfinite(score).all():
        raise ValueError('Invalid signal')
    k = int(np.argmax(abs(score)))
    return k,int(np.sign(score[k]))


def paths(prepared,rule,frequency,width,start,end):
    dates,p,vol,_,policy,_,_ = prepared
    ix = schedule(dates,frequency,start,end)
    for i,j in zip(ix,ix[1:]):
        k,side = choose(prepared,i,rule)
        if not side:
            continue
        distance = width*vol[i,k]
        change = side*(p[i:j+1,k]-p[i,k])
        stop = np.flatnonzero(change<=-distance)
        if stop.size:
            j = min(j,i+int(stop[0])+1)
        days = (dates[i:j+1]-dates[i]).days.to_numpy()
        yield (i,j,k,side,p[i,k],distance,side*policy[i,k],days,change[:j-i+1])


def run(stream, dates, stress=False, step=1, detail=False, buffer_history=None):
    cash = peak = CAPITAL
    dd = 0.
    charge = .0015 if stress else .0006
    previous = None
    net, ledger = [], []
    breaches = 0
    for i,j,k,side,entry,distance,carry,days,change in stream:
        # Charge negative rate differentials even in the no-credit stress case.
        annual = min(carry,0)-.03 if stress else carry-.015
        # Buffer must be chosen from exits already observed at this fixing.
        buffer = 2. if buffer_history is None else max(1.25,max(buffer_history[-60:],default=2.))
        sizing = buffer*distance+entry*(charge+max(-annual,0)*35/365)
        if buffer_history is not None:
            buffer_history.append(max(0.,-change[-1]/distance))
        units = int(min(cash*BUDGET/sizing,cash/entry)/step)*step
        if not units:
            previous = None
            continue
        fee = entry*units*charge
        if previous and previous[:3]==(i,k,side):
            fee -= min(units,previous[3])*charge*(entry+previous[4])/2
        marks = cash+units*(change+entry*annual*days/365)-fee
        for value in marks:
            peak = max(peak,value)
            dd = max(dd,1-value/peak)
        gain = marks[-1]-cash
        net.append(gain)
        breaches += int(gain < -cash*BUDGET)
        if detail:
            ledger.append(dict(start=dates[i],end=dates[j],instrument=PAIRS[k]+'USD',side=side,
                               units=units,buffer=buffer,budget=cash*BUDGET,gross=units*change[-1],fee=fee,
                               interest=entry*units*annual*days[-1]/365,net=gain,equity=marks[-1]))
        cash = marks[-1]
        previous = (j,k,side,units,entry)
    x = np.array(net)
    w,l = x[x>0],x[x<0]
    return dict(ending=cash,dd_pct=dd*100,periods=len(net),overruns=breaches,
                win_pct=100*len(w)/len(net) if net else None,
                avg_win=w.mean() if w.size else None,avg_loss=l.mean() if l.size else None,
                pf=w.sum()/-l.sum() if l.size else None),ledger


def select(prepared):
    rows=[]
    for rule,freq,width in product(RULES,['month','half','week'],[2,3,4]):
        row=dict(rule=rule,frequency=freq,width=width)
        scores=[]
        eligible=True
        for y in (2001,2006,2011):
            seq=list(paths(prepared,rule,freq,width,pd.Timestamp(y,1,1),pd.Timestamp(y+5,1,1)))
            for stress in (False,True):
                x,_=run(seq,prepared[0],stress)
                row[str(y)+('_stress' if stress else '_base')]=x['ending']
                scores.append(x['ending']-CAPITAL)
                eligible &= (x['periods']>=20 and x['dd_pct']<=4 and x['overruns']<=.05*x['periods'])
        rows.append(dict(**row,eligible=eligible,score=np.mean(scores)))
    table=pd.DataFrame(rows).sort_values('score',ascending=False)
    return table


if __name__=='__main__':
    prepared=prepare(*data())
    OUT.mkdir(exist_ok=True,parents=True)
    screen=select(prepared)
    screen.to_csv(OUT/'screen.csv',index=False)
    print(screen.head(6).round(3).to_string(index=False))
    print('Eligible:',screen.eligible.sum())
    best=screen[screen.eligible].iloc[0] if screen.eligible.any() else screen.iloc[0]
    print('Candidate',best.to_dict())
    comparisons,windows=[],[]
    from functools import lru_cache
    @lru_cache(None)
    def warmup(start):
        return tuple(prior(start))
    def prior(start):
        history = list(paths(prepared,'AUD','month',3,start-pd.DateOffset(years=5),start))
        return [max(0.,-r[-1][-1]/r[5]) for r in history]
    for name,args in [('control',('AUD','month',3)),('adaptive',('AUD','month',3)),('candidate',(best.rule,best.frequency,best.width))]:
        seq=list(paths(prepared,*args,SPLIT,END))
        for scenario,stress,step in [('base',False,1),('stress',True,1),('minimum',False,1000)]:
            result,ledger=run(seq,prepared[0],stress,step,True,list(warmup(SPLIT)) if name=="adaptive" else None)
            comparisons.append(dict(model=name,scenario=scenario,**result))
            if ledger:
                pd.DataFrame(ledger).to_csv(OUT/f'{name}_{scenario}.csv',index=False)
            for start in pd.date_range(SPLIT,END-pd.DateOffset(months=5),freq='MS'):
                stop=start+pd.DateOffset(months=5)
                sample=paths(prepared,*args,start,stop)
                stats,_=run(sample,prepared[0],stress,step,buffer_history=list(warmup(start)) if name=="adaptive" else None)
                windows.append(dict(model=name,scenario=scenario,start=start,until=stop,**stats))
    summary=pd.DataFrame(comparisons)
    summary.to_csv(OUT/'summary.csv',index=False)
    print(summary.round(4).to_string(index=False))
    w=pd.DataFrame(windows)
    w.to_csv(OUT/'windows.csv',index=False)
    print(w.groupby(['model','scenario']).ending.agg(['mean','min','max','median',lambda a:(a>150).sum()]))
