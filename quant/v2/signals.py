"""Point-in-time signals. All decision indices are earliest eligible entry times."""
from pathlib import Path
from hashlib import sha256

import duckdb
import numpy as np
import pandas as pd
import yaml

from quant.swing_retest import RetestConfig, generate_signals

ROOT = Path(__file__).resolve().parents[2]
CFG = yaml.safe_load((ROOT/'config/v2.yaml').read_text())
OHLC = dict(open='first', high='max', low='min', close='last')


def spec(symbol: str) -> dict:
    meta = yaml.safe_load((ROOT/f'config/instruments/{symbol.lower()}.yaml').read_text())
    p = meta['scenario']
    if (meta['asset'] != 'fx' or meta['symbol'] != symbol or not p
            or meta['quote'] != 'USD' or meta['account'] != 'USD'
            or p['tick'] != p['tick_usd_per_unit']
            or any(not np.isfinite(p[k]) or p[k] <= 0 for k in
                   'tick margin_rate pip max_spread slip commission min_stop max_cost_fraction max_atr_percentile'.split())):
        raise ValueError(f'{symbol} blocked: missing or unsupported USD contract, costs or rollover')
    return p


def load(symbol: str, audit: dict) -> pd.DataFrame:
    spec(symbol)
    folder = ROOT/'data/raw/v2'/symbol
    paths = [folder/f'{t:%Y-%m}.parquet' for t in pd.date_range(
        CFG['start'], CFG['end'], freq='MS', inclusive='left')]
    files = {p.name: sha256(p.read_bytes()).hexdigest() for p in paths}
    a = duckdb.read_parquet(list(map(str,paths))).project(
        'epoch_ms(cast(minute as timestamptz)) as ms, open, high, low, close, spread_avg').order('ms').fetchnumpy()
    x = pd.DataFrame({k:v for k,v in a.items() if k!='ms'},
                     index=pd.to_datetime(a['ms'],unit='ms',utc=True))
    # Vendor clock runs five hours behind London including European DST. Verified against Fusion GBPUSD ticks.
    x.index = (x.index.tz_localize(None)+pd.Timedelta(hours=5)).tz_localize('Europe/London').tz_convert('UTC')
    if (not x.index.is_unique or not np.isfinite(x.values).all() or (x.low<=0).any()
            or (x.high<x[['open','close']].max(axis=1)).any()
            or (x.low>x[['open','close']].min(axis=1)).any()
            or (a['ms']%60000).any()):
        raise ValueError(f'{symbol}: invalid bars')
    gap = np.diff(a['ms'])//60000
    audit[symbol] = dict(files=files, rows=len(x), start=str(x.index.min()), end=str(x.index.max()),
                        gaps=int((gap>1).sum()), missing_including_closures=int((gap-1).sum()),
                        crossed=int((x.spread_avg<0).sum()))
    # A minute's mean spread is unknown at that minute's open.
    x['spread'] = x.spread_avg.shift().clip(lower=spec(symbol)['tick'])
    x.loc[x.spread_avg.shift()<0,'spread'] = np.nan
    return x


def bars(x: pd.DataFrame, rule: str) -> pd.DataFrame:
    return x.resample(rule, label='right',closed='left').agg(OHLC).dropna()


def features(x: pd.DataFrame, mode: str) -> pd.DataFrame:
    macro, setup, confirm = ('1D','4h','1h') if mode=='swing' else ('4h','1h','15min')
    b = bars(x,setup)
    c,h,l = b.close,b.high,b.low
    m = bars(x,macro).close
    b['trend'] = np.sign(m-m.ewm(span=20,adjust=False).mean()).reindex(
        b.index,method='ffill',tolerance=pd.Timedelta(macro))
    b['atr'] = pd.concat([h-l,(h-c.shift()).abs(),(l-c.shift()).abs()],axis=1).max(axis=1).rolling(14).mean()
    b['vol'] = (b.atr/c).rolling(100).rank(pct=True)
    b['eff'] = c.diff(20).abs()/c.diff().abs().rolling(20).sum()
    b['mean'] = c.rolling(20).mean()
    b['z'] = (c-b['mean'])/c.rolling(20).std()
    b['mom'] = c.diff(10)/b.atr
    for n in [20,50,200]:
        b[f'e{n}'] = c.ewm(span=n,adjust=False).mean()
    b['upper'] = h.shift().rolling(CFG['channel']).max()
    b['lower'] = l.shift().rolling(CFG['channel']).min()
    day = bars(x,'1D')
    for col in ['high','low']:
        b['prior_'+col] = day[col].reindex(b.index,method='ffill')
    strong = b.eff>=CFG['trend_efficiency']
    b['regime'] = np.select([b.vol.isna()|b.eff.isna()|b.trend.isna(), b.vol>.98,
        strong&(c>b.e50),strong&(c<b.e50),b.vol>=.8,b.vol<=.15,b.eff<=CFG['range_efficiency']],
        ['uncertain','extreme','bull','bear','expansion','compression','range'],'weak')
    q = bars(x,confirm)
    q.index -= pd.Timedelta(confirm)
    b['confirm'] = np.sign(q.close-q.open)
    b['entry_time'] = b.index+pd.Timedelta(confirm)
    return b


def signals(x: pd.DataFrame, symbol: str, mode: str) -> pd.DataFrame:
    b = features(x,mode)
    c,h,l,a = b.close,b.high,b.low,b.atr
    parts = []

    def add(name, side, allowed, when=None):
        rows = b.assign(side=side, strategy=name, allowed=allowed)
        rows = rows.loc[rows.side.ne(0)&rows.side.notna()&rows.atr.gt(0)].copy()
        if when is not None:
            rows['entry_time'] = rows.index
            rows['confirm'] = 0
        parts.append(rows)

    trend = b.regime.isin(['bull','bear','weak'])
    ranging = b.regime.isin(['range','compression'])
    for z in [1.5,2.,2.5]:
        add(f'mean{z:g}',np.where(b.z.abs()>=z,-np.sign(b.z),0),ranging)
    long = (b.e20>b.e50)&(b.e50>b.e200)&(l<=b.e20)&(c>b.e20)&(b.mom>0)&(b.z<2)
    short = (b.e20<b.e50)&(b.e50<b.e200)&(h>=b.e20)&(c<b.e20)&(b.mom<0)&(b.z>-2)
    add('momentum',np.select([long,short],[1,-1]),trend)
    up,down = c>b.upper,c<b.lower
    add('breakout',np.select([up,down],[1,-1]),b.regime.isin(['expansion','bull','bear']))
    # First bar after a close outside the preceding channel.
    add('retest',np.select([up.shift(fill_value=False)&(l<=b.upper.shift()+.15*a)&(c>b.upper.shift()),
        down.shift(fill_value=False)&(h>=b.lower.shift()-.15*a)&(c<b.lower.shift())],[1,-1]),trend)
    add('sweep',np.select([(l<b.prior_low)&(c>b.prior_low)&(c>b.open),
        (h>b.prior_high)&(c<b.prior_high)&(c<b.open)],[1,-1]),ranging|(b.regime=='weak'))
    if mode=='swing':
        raw = b[list(OHLC)].copy()
        raw.index -= pd.Timedelta('4h')
        original,_ = generate_signals(raw,RetestConfig())
        side = np.zeros(len(b))
        for s in original:
            side[s['signal_index']] = 1 if s['direction']=='long' else -1
        add('v1',side,True,True)
    out = pd.concat(parts).sort_index(kind='stable')
    out['symbol'],out['mode'] = symbol,mode
    follow = out.strategy.isin(['momentum','breakout','retest'])
    align = out.trend==out.side
    out['score'] = 40+20*align+20*out.allowed+20*(out.side==out.confirm)
    out['reason'] = np.select([out.regime.isin(['uncertain','extreme']),
        out.side!=out.confirm,follow&~align],['regime','confirmation','macro'],'')
    out.loc[out.strategy=='v1','reason']=''
    return out.reset_index(names='setup_time')



