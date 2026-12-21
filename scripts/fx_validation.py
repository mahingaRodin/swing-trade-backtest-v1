"""Hourly FX research. Run python -m scripts.fx_validation [--download]."""
from pathlib import Path
import sys
import json
import urllib.request
import hashlib
import pandas as pd
import numpy as np

PAIRS = ('GBPUSD', 'EURUSD', 'AUDUSD', 'NZDUSD')
ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'data/raw/yahoo'
OUT = ROOT / 'data/processed/fx_validation'


def load(pair, download=False):
    file = DATA / (pair + '.json')
    if download and not file.exists():
        DATA.mkdir(parents=True, exist_ok=True)
        url = f'https://query1.finance.yahoo.com/v8/finance/chart/{pair}=X?range=2y&interval=1h'
        data = urllib.request.urlopen(urllib.request.Request(
            url, headers={'User-Agent': 'Mozilla/5.0'}), timeout=40).read()
        json.loads(data)['chart']['result'][0]['timestamp']
        file.write_bytes(data)
    raw = file.read_bytes()
    d = json.loads(raw)['chart']['result'][0]
    idx = pd.to_datetime(d['timestamp'], unit='s', utc=True)
    df = pd.DataFrame(d['indicators']['quote'][0], index=idx)
    df = df.loc['2024-12-23':'2026-12-18', ['open','high','low','close']].dropna()
    if ((df.high < df[["open", "close"]].max(axis=1)).any() or
            (df.low > df[["open", "close"]].min(axis=1)).any() or
            not df.index.is_monotonic_increasing or not df.index.is_unique or
            (df <= 0).any().any() or (df.high < df.low).any() or
            df.index[0] > pd.Timestamp('2025-01-01', tz='UTC') or
            df.index[-1] < pd.Timestamp('2026-12-18', tz='UTC')):
        raise ValueError(f'{pair}: incomplete or invalid snapshot. Use original cached files.')
    print(pair, len(df), hashlib.sha256(raw).hexdigest())
    return df


def features(df, adaptive):
    c = df.close
    fast = c.ewm(span=50, adjust=False).mean()
    slow = c.ewm(span=200, adjust=False).mean()
    tr = pd.concat([df.high, c.shift()], axis=1).max(axis=1) - pd.concat(
        [df.low, c.shift()], axis=1).min(axis=1)
    atr = tr.rolling(14).mean()
    normal = atr.rolling(100).mean()
    side = (c > fast).astype(int).diff().fillna(0)
    if adaptive:
        trend = ((side > 0) & (fast > slow) & (slow > slow.shift(12))) | (
            (side < 0) & (fast < slow) & (slow < slow.shift(12)))
        side = side.where(trend & (atr >= 0.75*normal) & (atr <= 1.5*normal), 0)
    return df.assign(side=side.shift().fillna(0), atr=atr.shift(), prev=c.shift(),
                     gap=df.index.to_series().diff().dt.total_seconds()/3600)


def simulate(df, year, adaptive, friction=5, filters=None, capital=10000.):
    """Independent USD account. Round-trip friction in pips plus commission and carry."""
    data = features(df, adaptive if filters is None else filters).loc[f'{year}-02-01':f'{year}-12-18']
    cash = peak = day_start = capital
    day = None
    side = 0
    trades = []
    dd = 0
    for i, row in enumerate(data.itertuples()):
        now = row.Index
        if day != now.date():
            day = now.date()
            day_start = cash
        if side and adaptive and side*(row.prev-entry) >= risk:
            stop = side*max(side*stop, side*row.prev-2*row.atr)
        if (not side and row.side and row.gap == 1 and 7 <= now.hour < 17
                and now.weekday() < 5 and cash > day_start*.99 and i < len(data)-1):
            risk = max(.0008, 2*row.atr)
            entry = row.open
            cost = friction*.0001 + entry*.00006
            units = int(cash*.0025/(risk+cost)/1000)*1000
            if units < 1000:
                continue
            side = int(row.side)
            stop = entry-side*risk
            target = entry+side*risk*(1.5 if adaptive else 2)
            start, at = now, i
        if not side:
            continue
        adverse, favorable = (row.low,row.high) if side > 0 else (row.high,row.low)
        if side*(adverse-stop) <= 0:
            price = side*min(side*stop, side*row.open)
            reason = 'stop'
        elif side*(favorable-target) >= 0:
            price, reason = target, 'target'
        elif i-at >= 23 or i == len(data)-1 or (now.weekday()==4 and now.hour>=19):
            price, reason = row.close, 'timeout'
        else:
            continue
        fees = units*(cost + .00005*(now.date()-start.date()).days)
        pnl = units*side*(price-entry)-fees
        cash += pnl
        peak = max(peak,cash)
        dd = max(dd,100*(1-cash/peak))
        trades.append(dict(start=start, end=now, side=side, units=units, entry=entry,
                           exit=price, reason=reason, costs=fees, net=pnl))
        side = 0
    t = pd.DataFrame(trades, columns=['start','end','side','units','entry','exit','reason','costs','net'])
    wins, losses = t.net[t.net>0], t.net[t.net<0]
    return t, dict(trades=len(t), wins=len(wins), win_pct=100*len(wins)/len(t) if len(t) else np.nan,
                   net=t.net.sum(), pf=wins.sum()/-losses.sum() if len(losses) else np.nan,
                   avg_win=wins.mean(), avg_loss=losses.mean(), costs=t.costs.sum(), closed_dd_pct=dd)


if __name__ == '__main__':
    OUT.mkdir(parents=True,exist_ok=True)
    rows = []
    for pair in PAIRS:
        prices = load(pair, '--download' in sys.argv)
        for year in (2025,2026):
            for mode, friction in [('control',5),('filters',5),('adaptive',5),('stress',8)]:
                trades, stats = simulate(prices, year, mode in ('adaptive','stress'), friction, filters=mode!='control')
                trades.to_csv(OUT/f'{pair}-{year}-{mode}.csv', index=False)
                rows.append(dict(pair=pair, year=year, mode=mode, **stats))
    summary = pd.DataFrame(rows)
    summary.round(3).to_csv(OUT/'summary.csv',index=False)
    print(summary.query('year == 2026').round(2).to_string(index=False))
