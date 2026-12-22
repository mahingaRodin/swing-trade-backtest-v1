"""Offline London opening range test, GBPUSD. No order submission."""
import gzip
import os
from pathlib import Path

import numpy as np
import pandas as pd

OUT = Path(__file__).resolve().parents[1]/'data/processed/london_75'
RATE = 30 / 1_000_000
RISK = 0.0025
SCALE = 100000


def session(ticks, start, slip):
    """Integer quotes in 0.1 pip steps. One signal, next quote execution."""
    ms, bid, ask = ticks.T
    if len(ms) == 0:
        return 'empty'
    if (np.diff(ms)<0).any() or (ask<bid).any() or (bid<=0).any():
        raise ValueError('Bad quotes')
    hour = 3600000
    a,b,c,d = np.searchsorted(ms, start+hour*np.array([0,1,4,8]))
    if a==b or d>=len(ms) or ms[a]-start>60000 or start+hour-ms[b-1]>60000:
        return 'incomplete'
    hi, lo = bid[a:b].max(), bid[a:b].min()
    if hi<=lo:
        return 'flat'
    hits = np.flatnonzero((bid[b:c]>hi)|(bid[b:c]<lo))
    if not hits.size:
        return 'no_break'
    trigger = b + hits[0]
    i = trigger+1
    if i>=c or ask[i]-bid[i]>10 or ms[i]-ms[trigger]>5000:
        return 'quote_rejection'
    side = 1 if bid[trigger]>hi else -1
    entry = (ask[i] if side==1 else bid[i])+side*slip
    stop = lo if side==1 else hi
    distance = side*(entry-stop)
    if distance<=0:
        return 'reversed'
    quotes = bid if side==1 else ask
    changes = side*(quotes[i:d+1]-entry)
    exits = np.flatnonzero((changes<=-distance)|(changes>=2*distance))
    j = i+exits[0] if exits.size else d
    move = side*(quotes[j]-entry)
    reason = 'stop' if move<=-distance else 'target' if move>=2*distance else 'time'
    price = entry+side*min(2*distance,move)-side*slip
    fees = (entry+price)*RATE
    risk = (distance+slip+(entry+stop-side*slip)*RATE)/SCALE
    return dict(entry_ms=ms[i], exit_ms=ms[j], side=side, entry=entry/SCALE, exit=price/SCALE,
                spread_pips=(ask[i]-bid[i])/10, reason=reason, fee=fees/SCALE,
                risk=risk, net=(side*(price-entry)-fees)/SCALE,
                minimum_equity=1000*risk/RISK)


def account(candidates, step, capital=75., buffer_pips=0):
    cash = peak = capital
    dd = 0.
    ledger = []
    for trade in candidates:
        sizing_risk = trade['risk'] + buffer_pips * .0001
        units = int(cash*RISK/sizing_risk/step)*step
        if units<step:
            continue
        pnl = units*trade['net']
        budget = cash*RISK
        cash += pnl
        peak = max(peak,cash)
        dd = max(dd,100*(1-cash/peak))
        ledger.append(dict(**trade,units=units,budget=budget,pnl=pnl,balance=cash,
                           exceeded_budget=pnl < -budget-1e-9))
    nets = np.array([r['pnl'] for r in ledger])
    wins, losses = nets[nets>0], nets[nets<0]
    return dict(step=step, signals=len(candidates), trades=len(nets), skipped=len(candidates)-len(nets),
                end=cash, closed_dd_pct=dd, win_pct=100*len(wins)/len(nets) if len(nets) else None,
                pf=wins.sum()/-losses.sum() if len(losses) else None,
                avg_win=wins.mean() if len(wins) else None, avg_loss=losses.mean() if len(losses) else None,
                commissions=sum(r['fee']*r['units'] for r in ledger),
                exceeded=sum(r['exceeded_budget'] for r in ledger)), ledger


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    root = Path(os.environ['APPDATA'])/'Spotware/Cache/fusionmarkets/BacktestingCache'
    folder, = [p.parent for p in root.rglob('GBPUSD/t1/20250102.zticks')]
    results, audit = [], []
    for date in pd.bdate_range('2025-01-01','2025-12-31',tz='Europe/London'):
        with gzip.open(folder/date.strftime('%Y%m%d.zticks')) as file:
            ticks = np.frombuffer(file.read(),dtype='<i8').reshape(-1,3)
        valid = (ticks[:,1]>0) & (ticks[:,2]>=ticks[:,1])
        omitted = int((~valid).sum())
        ticks = ticks[valid]
        start = int((date+pd.Timedelta(hours=8)).timestamp()*1000)
        for slip in (2,20):
            trade = session(ticks,start,slip)
            audit.append(dict(omitted=omitted, date=date.date(), slip=slip/10, outcome=trade if isinstance(trade,str) else 'candidate'))
            if isinstance(trade,dict):
                results.append(dict(month=date.month, date=date.date(), slip=slip/10, **trade))
    pd.DataFrame(audit).to_csv(OUT/'audit.csv',index=False)
    pd.DataFrame(results).to_csv(OUT/'candidates.csv',index=False)
    rows = []
    for slip in (.2,2):
        series = [r for r in results if r['slip']==slip]
        for step in (1000,1):
            for first in range(9):
                sample = [r for r in series if not first or first<=r['month']<first+5]
                stats, ledger = account(sample,step)
                rows.append(dict(start_month=first or 'full',slip=slip,**stats))
                if not first and ledger:
                    pd.DataFrame(ledger).to_csv(OUT/f'trades-{slip}-{step}.csv',index=False)
    buffered = []
    for slip in (.2, 2):
        series = [r for r in results if r['slip']==slip]
        for first in range(9):
            subset = [r for r in series if not first or first<=r['month']<first+5]
            stats, _ = account(subset, 1, buffer_pips=2)
            buffered.append(dict(start_month=first or 'full',slip=slip,**stats))
    pd.DataFrame(buffered).round(6).to_csv(OUT/'buffer_sensitivity.csv',index=False)
    df = pd.DataFrame(rows)
    df.round(6).to_csv(OUT/'summary.csv',index=False)
    print(df.query("start_month=='full'").round(4).to_string(index=False))
    print(df.query("step==1 and start_month!='full'").groupby('slip').end.describe())


if __name__=='__main__':
    main()
