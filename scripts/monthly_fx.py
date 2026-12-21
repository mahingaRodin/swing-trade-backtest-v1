"""Fixed monthly spot momentum screen on ECB reference rates. Research only."""
import hashlib
import urllib.request
from pathlib import Path
import pandas as pd
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'data/raw/daily_fx/ecb.zip'
URL = 'https://www.ecb.europa.eu/stats/eurofxref/eurofxref-hist.zip'
OUT = ROOT / 'data/processed/monthly_fx'
CORE = ['GBPUSD','EURUSD','AUDUSD','NZDUSD']
RESERVE = ['USDJPY','USDCHF','USDCAD']


def rates():
    if not SOURCE.exists():
        SOURCE.parent.mkdir(exist_ok=True, parents=True)
        urllib.request.urlretrieve(URL, SOURCE)
    r = pd.read_csv(SOURCE, index_col='Date', parse_dates=['Date']).sort_index().loc['1999':'2026-11']
    r['EUR'] = 1
    x = pd.DataFrame({p:r[p[3:]] / r[p[:3]] for p in CORE+RESERVE})
    if x.isna().any().any() or (x <= 0).any().any() or not x.index.is_unique:
        raise ValueError('Invalid ECB snapshot')
    if str(x.index[-1].date()) != '2026-11-30':
        raise ValueError('Incomplete evaluation period')
    return x


def signals(x):
    # First observation of month uses only preceding observations.
    months = x.groupby(x.index.to_period('M')).last()
    direction = np.sign(months.diff(12)).shift()
    side = direction.reindex(x.index.to_period('M'))
    side.index = x.index
    distance = 3 * x.diff().rolling(60).std().shift()
    return side, distance


def run(x, start, end, capital=10000, stress=False, step=1000):
    side, dist = signals(x)
    tape = x.loc[start:end]
    balance = capital
    positions, trades, curve = {}, [], []
    skips = 0
    for i, (date, row) in enumerate(tape.iterrows()):
        roll = i == 0 or date.month != tape.index[i-1].month
        final = i == len(tape)-1
        floating = 0
        for p, pos in list(positions.items()):
            change = (row[p] - pos['entry'])*pos['side']
            conversion = row[p] if p.startswith('USD') else 1
            gross = pos['units']*change/conversion
            costs = pos['units']*(pos['friction']+(date-pos['date']).days*pos['carry'])/conversion
            if roll or final or pos['stop_pending']:
                balance += gross-costs
                trades.append(dict(pair=p, start=pos['date'], end=date, units=pos['units'],
                    side=pos['side'], entry=pos['entry'], exit=row[p], gross=gross, costs=costs,
                    net=gross-costs, reason='stop' if pos['stop_pending'] else 'month'))
                del positions[p]
            else:
                floating += gross-costs
                pos['stop_pending'] = change <= -pos['distance']
        if roll and not final:
            for p in x:
                price = row[p]
                pip = .01 if p.endswith('JPY') else .0001
                fee = (8 if stress else 5)*pip+price*.00006
                carry = (1 if stress else .5)*pip
                conversion = price if p.startswith('USD') else 1
                risk = dist.at[date,p]
                # Allow for 31 nights in sizing. A delayed stop can exceed this.
                units = int(balance*.0025*conversion/(risk+fee+31*carry)/step)*step
                if units < step or not abs(side.at[date,p]) == 1:
                    skips += 1
                    continue
                positions[p] = dict(entry=price, date=date, side=side.at[date,p],
                    units=units, distance=risk, friction=fee, carry=carry, stop_pending=False)
                floating -= units*fee/conversion
        curve.append(balance+floating)
    log = pd.DataFrame(trades, columns=['pair','start','end','units','side','entry','exit','gross','costs','net','reason'])
    wins = log.net[log.net>0]
    losses = log.net[log.net<0]
    values = pd.Series([capital]+curve)
    stats = dict(trades=len(log), skipped=skips, win_pct=100*len(wins)/len(log) if len(log) else None,
                 pf=wins.sum()/-losses.sum() if len(losses) else None, gross=log.gross.sum(),
                 costs=log.costs.sum(), net=balance-capital, avg_win=wins.mean(), avg_loss=losses.mean(),
                 dd_pct=100*(1-values/values.cummax()).max())
    return log, stats


if __name__ == '__main__':
    x = rates()
    OUT.mkdir(exist_ok=True, parents=True)
    (OUT/'snapshot.sha256').write_text(hashlib.sha256(SOURCE.read_bytes()).hexdigest())
    rows = []
    for name, pairs, start, end in [('early',CORE,'2001','2015'),('later',CORE,'2016','2026-11'),
                                   ('reserved',RESERVE,'2016','2026-11'),('GBPUSD',['GBPUSD'],'2016','2026-11')]:
        for mode in ['base','stress','small','hypothetical']:
            log, stats = run(x[pairs], start, end, 100 if mode in ('small','hypothetical') else 10000,
                             mode=='stress', 1 if mode=='hypothetical' else 1000)
            log.to_csv(OUT/f'{name}-{mode}.csv',index=False)
            rows.append(dict(sample=name, mode=mode, **stats))
    result = pd.DataFrame(rows).round(3)
    result.to_csv(OUT/'summary.csv',index=False)
    print(result.to_string(index=False))
