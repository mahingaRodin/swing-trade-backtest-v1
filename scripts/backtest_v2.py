"""Offline V2. Run from repository root with python -m scripts.backtest_v2."""
import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from quant.v2.signals import CFG, ROOT, load, signals, spec, bars
from quant.v2.execution import outcome, simulate
from quant.v2.validation import FOLDS, pairs, qualify, stats, bootstrap


def fill(df, tapes, events=(), **kwargs):
    results = []
    params = {s:spec(s) for s in tapes}
    for row in df.itertuples(index=False):
        result = outcome(row,tapes[row.symbol],params[row.symbol],events=events,**kwargs)
        results.append({**row._asdict(),**result})
    return pd.DataFrame(results)


def evaluate(pool, folder):
    summary, windows, quarterly, positions, rejects, mc, sizes = [],[],[],[],[],[],[]
    def run(name, df):
        df = df[df.entry_time>=FOLDS[0]].sort_values(['entry_time','score','symbol','strategy'],
                                                        ascending=[True,False,True,True])
        rows = list(df.itertuples(index=False))
        for step in (1,1000):
            key = dict(name=name,step=step)
            rejected = []
            trades = simulate(rows,step,journal=rejected)
            summary.append(dict(**key,**stats(trades),rejected=len(rejected)))
            positions.extend(dict(**a,**key) for a in trades)
            rejects.extend((name,step,*r) for r in rejected)
            mc.append(dict(**key,**bootstrap(trades)))
            for t in FOLDS:
                end = t+pd.DateOffset(months=3)
                quarterly.append(dict(**key,start=t,**stats(simulate(
                    [r for r in rows if t<=r.entry_time<end],step))))
            for t in pd.date_range(FOLDS[0],pd.Timestamp('2025-08-01',tz='UTC'),freq='MS'):
                end = t+pd.DateOffset(months=5)
                batch = [r for r in rows if t<=r.entry_time<end]
                windows.append(dict(**key,start=t,**stats(simulate(batch,step))))
            if name=='adaptive':
                for capital in (50,100,150,250,500,1000,5000,10000):
                    sizes.append(dict(**key,capital=capital,**stats(simulate(rows,step,capital),capital)))
    for (mode,strategy),df in pool.groupby(['mode','strategy']):
        run(mode+'_'+strategy,df)
        if strategy!='v1':
            run(mode+'_'+strategy+'_filtered',df[df.allowed])
    combo = pool[pool.strategy.isin(['mean2','momentum','breakout','retest','sweep'])]
    run('combined',combo)
    adaptive = combo[combo.allowed].copy()
    run('adaptive',adaptive)
    for mode,df in adaptive.groupby('mode'):
        run(mode+'_adaptive',df)
    for symbol,df in adaptive.groupby('symbol'):
        run(symbol+'_adaptive',df)
    models = qualify(adaptive,folder)
    for model,df in models.groupby('model'):
        run(model,df)
    for name,records in dict(summary=summary,windows=windows,quarters=quarterly,
                             trades=positions,bootstrap=mc,balances=sizes).items():
        pd.DataFrame(records).to_csv(folder/(name+'.csv'),index=False)
    pd.DataFrame(rejects,columns=['name','step','time','symbol','strategy','reason']).to_csv(
        folder/'portfolio_rejections.csv',index=False)
    journal = pd.DataFrame(positions)
    journal['hour'] = journal.entry_time.dt.hour
    for field in ['hour','regime','symbol']:
        journal.groupby(['name','step',field]).pnl.agg(['count','sum','mean']).to_csv(folder/(field+'.csv'))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--events',type=Path,help='point-in-time UTC CSV with timestamp column')
    parser.add_argument('--validate-only',action='store_true')
    args = parser.parse_args()
    folder = ROOT/'data/processed/v2'/datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%f')
    folder.mkdir(parents=True)
    print(folder,flush=True)
    files = [Path(__file__),ROOT/'config/v2.yaml',ROOT/'scripts/fetch_v2.py',
             *(ROOT/'quant/v2').glob('*.py'),*(ROOT/'config/instruments').glob('*.yaml')]
    events = []
    if args.events:
        files.append(args.events)
        events = pd.to_datetime(pd.read_csv(args.events).timestamp,utc=True).tolist()
    audit = dict(seed=CFG['seed'], hashes={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in files},
                 events=len(events),blocked=['WTI','BRENT'])
    tapes, frames, daily = {}, [], {}
    for symbol in ['EURUSD','GBPUSD']:
        x = load(symbol,audit)
        print(symbol,len(x),flush=True)
        tapes[symbol] = (x.index,x[['open','high','low','close','spread']].to_numpy())
        daily[symbol] = bars(x,'1D').close
        if not args.validate_only:
            for mode in ['swing','intraday']:
                frames.append(signals(x,symbol,mode))
    (folder/'audit.json').write_text(json.dumps(audit,indent=2))
    if args.validate_only:
        return
    pairs(daily,folder)
    all_rows = pd.concat(frames,ignore_index=True)
    all_rows[all_rows.reason!=''].to_csv(folder/'signal_rejections.csv',index=False)
    choices = all_rows[all_rows.reason=='']
    base = fill(choices,tapes,events)
    base[base.reject!=''].to_csv(folder/'execution_rejections.csv',index=False)
    pool = base[base.reject==''].sort_values('entry_time')
    pool.to_csv(folder/'labels.csv',index=False)
    evaluate(pool,folder)
    adaptive = choices[choices.allowed & choices.strategy.isin(['mean2','momentum','breakout','retest','sweep'])
                       & (choices.entry_time>=FOLDS[0])]
    checks, sensitivity = [], []
    for case,params in [('base',{}),('1.5x',dict(cost=1.5)),('2x',dict(cost=2)),('3x',dict(cost=3)),
                        ('delay',dict(delay=1)),('target_first',dict(optimistic=True)),
                        ('partial',dict(profile='partial')),('runner',dict(profile='runner')),
                        ('trailing',dict(profile='trail')),('channel',dict(profile='channel')),
                        ('structure',dict(profile='structure')),('mean',dict(profile='mean')),
                        ('1R_stop',dict(stop=1)),('2R_stop',dict(stop=2)),('2.5R_stop',dict(stop=2.5)),
                        ('1.5R_target',dict(reward=1.5)),('3R_target',dict(reward=3))]:
        df = fill(adaptive,tapes,events,**params)
        df = df[df.reject==''].sort_values(['entry_time','score','symbol','strategy'],ascending=[1,0,1,1])
        for step in [1,1000]:
            trades = simulate(df.itertuples(index=False),step)
            for t in pd.date_range(FOLDS[0],pd.Timestamp('2025-08-01',tz='UTC'),freq='MS'):
                batch = df[(df.entry_time>=t)&(df.entry_time<t+pd.DateOffset(months=5))]
                sensitivity.append(dict(case=case,step=step,start=t,
                    **stats(simulate(batch.itertuples(index=False),step))))
            checks.append(dict(case=case,step=step,**stats(trades)))
    pd.DataFrame(sensitivity).to_csv(folder/'stress_windows.csv',index=False)
    pd.DataFrame(checks).to_csv(folder/'stress.csv',index=False)


if __name__=='__main__':
    main()


