"""Monthly interest differential hypothesis. Research only. Run python -m scripts.carry_75."""
from pathlib import Path
import hashlib
import urllib.request

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT/'data/raw/daily_fx'
OUT = ROOT/'data/processed/carry_75'
SOURCES = {'bis':'https://data.bis.org/static/bulk/WS_CBPOL_csv_flat.zip',
           'ecb':'https://www.ecb.europa.eu/stats/eurofxref/eurofxref-hist.zip'}
AREAS = {'GBP':'GB','EUR':'XM','AUD':'AU','NZD':'NZ','NOK':'NO','SEK':'SE'}
BUDGET = .0025


def data():
    RAW.mkdir(parents=True,exist_ok=True)
    for name,url in SOURCES.items():
        path = RAW/(name+'.zip')
        if not path.exists():
            urllib.request.urlretrieve(url,path)
        print(name,hashlib.sha256(path.read_bytes()).hexdigest())
    x = pd.read_csv(RAW/'ecb.zip',index_col=0,parse_dates=[0]).sort_index().loc['1999':'2026-11']
    x['EUR'] = 1
    spot = pd.DataFrame({c:x.USD/x[c] for c in AREAS})
    r = pd.read_csv(RAW/'bis.zip',usecols=[3,4,5,6])
    r.columns = ['freq','country','month','value']
    r = r[r.freq.str.startswith('M')].copy()
    r['country'] = r.country.str[:2]
    rates = r.pivot(index='month',columns='country',values='value')
    rates.index = pd.PeriodIndex(rates.index,freq='M')
    diff = pd.DataFrame({c:(rates[area]-rates.US)/100 for c,area in AREAS.items()})
    if spot.isna().any().any() or (spot<=0).any().any() or not spot.index.is_unique:
        raise ValueError('Bad prices')
    return spot,diff


def indicators(price,diff):
    months = price.index.to_period('M')
    last = price.groupby(months).last()
    # January uses November policy rates and the last completed December price.
    out = pd.DataFrame(index=last.index)
    out['rate'] = diff.reindex(last.index-2).to_numpy()
    out['trend'] = last.diff(12).shift()
    out['distance'] = (price.diff().rolling(60).std().shift()*3).groupby(months).first()
    return out


def opportunities(price, features, first, until, confirm):
    months = price.index.to_period('M')
    starts = np.flatnonzero(~months.duplicated())
    trades = []
    for i,j in zip(starts,starts[1:]):
        month = months[i]
        if month<first or month>=until:
            continue
        rate,trend,distance = features.loc[month,['rate','trend','distance']]
        if not np.isfinite([rate,trend,distance]).all() or distance<=0:
            raise ValueError(f'Invalid data {month}')
        side = np.sign(rate)
        if not side or (confirm and side*trend<=0):
            continue
        path = price.iloc[i:j+1]
        entry = path.iloc[0]
        breach = np.flatnonzero(side*(path.to_numpy()-entry)<=-distance)
        if breach.size:
            path = path.iloc[:breach[0]+2]
        trades.append(dict(month=month,start=path.index[0],end=path.index[-1],side=int(side),
                           entry=entry,exit=path.iloc[-1],distance=distance,rate=rate,path=path))
    return trades


def replay(trades,step=1,mode='base',cash=75.):
    ledger = []
    peak = cash
    dd = 0.
    fee = .0015 if mode=='stress' else .0006
    for t in trades:
        entry = t['entry']
        # One unit of foreign currency. Financing is a proxy, not a quoted swap.
        annual = (abs(t['rate']) if mode in ('base','buffer') else 0) - (.03 if mode=='stress' else .015)
        worst_cost = fee + max(-annual,0)*35/365
        per_unit = (2 if mode=='buffer' else 1)*t['distance'] + entry*worst_cost
        units = int(min(cash*BUDGET/per_unit,cash/entry)/step)*step
        if not units:
            continue
        path = t['path']
        days = (path.index-t['start']).days.to_numpy()
        financing = entry*annual*days/365
        gross = t['side']*(path.to_numpy()-entry)
        pnl = units*(gross+financing-entry*fee)
        for value in cash+pnl:
            peak = max(peak,value)
            dd = max(dd,1-value/peak)
        ledger.append(dict(**{k:v for k,v in t.items() if k!='path'}, units=units,
                           gross=units*gross[-1],carry=units*financing[-1],fees=units*entry*fee,
                           net=pnl[-1],balance=cash+pnl[-1],over_budget=pnl[-1]<-cash*BUDGET))
        cash += pnl[-1]
    net = np.array([r['net'] for r in ledger])
    wins,losses = net[net>0],net[net<0]
    return dict(signals=len(trades), trades=len(net),ending=cash,dd_pct=100*dd,
                win_pct=100*len(wins)/len(net) if len(net) else None,
                pf=wins.sum()/-losses.sum() if len(losses) else None,
                avg_win=wins.mean() if len(wins) else None,avg_loss=losses.mean() if len(losses) else None,
                **{k:sum(r[k] for r in ledger) for k in ['gross','fees','carry','over_budget']}), ledger


def main():
    spot,rates = data()
    OUT.mkdir(exist_ok=True, parents=True)
    rows,details,windows = [],[],[]
    for c in AREAS:
        f = indicators(spot[c],rates[c])
        for period,first,until in [('early','2001-01','2016-01'),('later','2016-01','2026-11')]:
            first,until = pd.Period(first,'M'),pd.Period(until,'M')
            for confirm in (False,True):
                trades = opportunities(spot[c],f,first,until,confirm)
                for scenario,step in [('base',1),('buffer',1),('no_credit',1),('stress',1),('broker',1000)]:
                    if step==1000 and c in ('NOK','SEK'):
                        continue
                    key = dict(currency=c,period=period,confirm=confirm,scenario=scenario)
                    mode = 'base' if scenario=='broker' else scenario
                    stats,ledger = replay(trades,step,mode)
                    rows.append({**key,**stats})
                    details.extend({**key,**r} for r in ledger)
                    if period=='later':
                        for start in pd.period_range(first,until-5,freq='M'):
                            group = [t for t in trades if start<=t['month']<start+5]
                            result,_ = replay(group,step,mode)
                            windows.append({**key,'start':start,'end_month':start+5,**result})
    for name,records in [('summary',rows),('trades',details),('windows',windows)]:
        pd.DataFrame(records).to_csv(OUT/(name+'.csv'),index=False,float_format='%.10g')
    print(pd.DataFrame(rows).query("currency=='GBP'").round(3).to_string(index=False))


if __name__ == '__main__':
    main()
