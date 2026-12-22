"""GBPUSD London breakout versus failed breakout, offline only."""
from pathlib import Path

import duckdb
import pandas as pd
import numpy as np

from scripts.get_dukas_m1 import CACHE
from scripts.london_75 import account, RATE

OUT = Path(__file__).resolve().parents[1]/'data/processed/reversal_75'
PIP = .0001


def prices():
    files = [CACHE/f'{year}-{month:02d}.parquet' for year in range(2015,2020)
             for month in range(1,13)]
    data = duckdb.read_parquet([str(p) for p in files]).project(
        'epoch_ms(cast(minute as timestamptz)) as ms, open, high, low, close'
    ).order('ms').fetchnumpy()
    ms = data['ms']
    index = pd.to_datetime(ms, unit='ms', utc=True).tz_convert('Europe/London')
    df = pd.DataFrame({k:data[k] for k in ('open','high','low','close')},index=index)
    if (df.isna().any().any() or not index.is_unique or (df.low<=0).any()
            or (df.high<df[['close','open']].max(axis=1)).any()
            or (df.low>df[['close','open']].min(axis=1)).any()):
        raise ValueError('Invalid bars')
    return df.between_time('08:00','16:00').loc[lambda x:x.index.day_of_week<5]


def entry_rule(rows, fade):
    # Rows are local minutes from 08:00, followed by OHLC.
    m, op, high, low, close = rows.T
    opening = m<60
    if opening.sum()!=60:
        return None
    top, bottom = high[opening].max(), low[opening].min()
    if top<=bottom:
        return None
    # First 5-minute close at least 2 pips beyond the range.
    valid = (m>=60)&(m<240)&(m%5==4)
    breaks = np.flatnonzero(valid & ((close>=top+2*PIP)|(close<=bottom-2*PIP)))
    if not breaks.size:
        return None
    signal = breaks[0]
    direction = 1 if close[signal]>top else -1
    if fade:
        inside = np.flatnonzero(valid & (m>m[signal]) & (m<=m[signal]+30)
                                & (close<top) & (close>bottom))
        if not inside.size:
            return None
        signal = inside[0]
        direction = -direction
    i = signal+1
    if i>=len(m) or m[i]>=240 or m[i]!=i:
        return None
    distance = max(8*PIP, (top-bottom)/2)
    return i, direction, distance


def opportunity(rows, fade):
    decision = entry_rule(rows, fade)
    if decision is None:
        return None
    i, direction, distance = decision
    m, op, high, low, close = rows.T
    changes = direction*(op[i:]-op[i])
    worst = direction*((low if direction==1 else high)[i:]-op[i])
    best = direction*((high if direction==1 else low)[i:]-op[i])
    hits = np.flatnonzero((worst<=-distance)|(best>=2*distance)|(m[i:]>=480))
    if not hits.size:
        # Flag missing close instead of dropping a position based on later data.
        return dict(entry=op[i], side=direction, move=direction*(close[-1]-op[i]),
                    distance=distance, reason='last_mark', minute=m[i], exit_minute=m[-1])
    j = hits[0]
    if m[i+j]>=480:
        move, reason = changes[j], 'time'
    elif worst[j]<=-distance:
        move, reason = min(-distance,changes[j]), 'stop'
    else:
        move, reason = 2*distance, 'target'
    return dict(entry=op[i],side=direction,move=move,distance=distance,
                reason=reason,minute=m[i],exit_minute=m[i+j])


def cost(t, slip):
    # Synthetic mid, fixed one-pip spread plus adverse slippage per side.
    friction = (1+2*slip)*PIP
    fee = (2*t['entry']+t['side']*t['move'])*RATE
    risk = t['distance']+friction+(2*t['entry']-t['side']*t['distance'])*RATE
    return dict(**t, fee=fee, net=t['move']-friction-fee, risk=risk)


def main():
    OUT.mkdir(exist_ok=True,parents=True)
    bars = prices()
    candidates = {'breakout':[], 'reversal':[]}
    for date, frame in bars.groupby(bars.index.date):
        minutes = (frame.index.hour-8)*60+frame.index.minute
        rows = np.column_stack([minutes,frame.to_numpy()])
        for mode in candidates:
            signal = opportunity(rows, mode=='reversal')
            if signal:
                candidates[mode].append(dict(**signal,day=str(date)))
    summaries, windows = [], []
    for mode, raw in candidates.items():
        for period, a, b in [('early','2015','2018'),('later','2018','2020')]:
            for slip in (.2,2):
                orders = [cost(t,slip) for t in raw if a<=t['day']<b]
                for step in (1,1000):
                    key = dict(mode=mode,period=period,slip=slip,step=step)
                    stats, ledger = account(orders,step,buffer_pips=2)
                    summaries.append({**key,**stats})
                    if ledger:
                        pd.DataFrame(ledger).to_csv(OUT/f'{mode}-{period}-{slip}-{step}.csv',index=False)
                    for start in pd.date_range(a,b,freq='MS')[:-5]:
                        end = start+pd.DateOffset(months=5)
                        group = [t for t in orders if str(start.date())<=t['day']<str(end.date())]
                        stats,_ = account(group,step,buffer_pips=2)
                        windows.append({**key,'start':start.date(),**stats})
    df = pd.DataFrame(summaries)
    df.round(6).to_csv(OUT/'summary.csv',index=False)
    pd.DataFrame(windows).round(6).to_csv(OUT/'windows.csv',index=False)
    print(df.query('step==1').round(3).to_string(index=False))
    print('Broker-sized trades:',df.query('step==1000').trades.sum())


if __name__ == '__main__':
    main()
