"""Follow-up checks after the initial comparison. Exploratory only."""
import argparse
from pathlib import Path
import pandas as pd

from quant.v2.signals import CFG, load, signals, bars, spec
from quant.v2.execution import simulate
from quant.v2.validation import stats, FOLDS, bootstrap
from scripts.backtest_v2 import fill


def pivot(x,symbol):
    # Centered swing at k becomes visible at k+5, never at the pivot.
    b = bars(x,'4h')
    for name in ('low','high'):
        series = b[name]
        extrema = series.rolling(11).agg('min' if name=='low' else 'max')
        confirmed = series.shift(5).where(series.shift(5)==extrema)
        b['level_'+name] = confirmed.ffill(limit=50)
    from quant.v2.signals import features
    q = features(x,'swing').join(b[['level_low','level_high']])
    q['side'] = q.trend
    support = (q.side==1)&(q.low-q.level_low).abs().le(.15*q.atr)&(q.close>q.level_low)
    resistance = (q.side==-1)&(q.high-q.level_high).abs().le(.15*q.atr)&(q.close<q.level_high)
    rows = q[(support|resistance)&(q.confirm==q.side)&~q.regime.isin(['uncertain','extreme'])]
    return rows.assign(strategy='pivot',symbol=symbol,score=80).reset_index(names='setup_time')


def main(folder):
    tape,rows = {},[]
    for symbol in ('EURUSD','GBPUSD'):
        x = load(symbol,{})
        tape[symbol] = x.index,x[['open','high','low','close','spread']].to_numpy()
        swing = signals(x,symbol,'swing')
        rows.extend([pivot(x,symbol),swing[(swing.strategy=='momentum')&(swing.reason=='')]])
    candidates = pd.concat(rows)
    checks = []
    windows = []
    def record(df,name):
        ordered = df[df.entry_time>=FOLDS[0]].sort_values(['entry_time','score','symbol','strategy'],
                                                         ascending=[True,False,True,True])
        for step in [1,1000]:
            trades = simulate(ordered.itertuples(index=False),step)
            checks.append(dict(case=name,step=step,**stats(trades),**bootstrap(trades)))
            pd.DataFrame(trades).to_csv(folder/f'{name}_{step}.csv',index=False)
            for t in pd.date_range(FOLDS[0],pd.Timestamp('2025-08-01',tz='UTC'),freq='MS'):
                batch = ordered[(ordered.entry_time>=t)&(ordered.entry_time<t+pd.DateOffset(months=5))]
                windows.append(dict(case=name,step=step,start=t,**stats(simulate(batch.itertuples(index=False),step))))
    for cost in [1,1.5,2,3]:
        result = fill(candidates[candidates.entry_time>=FOLDS[0]],tape,cost=cost)
        result[result.reject!=''].to_csv(folder/f'followup_rejected_{cost}.csv',index=False)
        for strategy,df in result[result.reject==''].groupby('strategy'):
            record(df,f'{strategy}_{cost}x')
    labels = pd.read_csv(folder/'labels.csv',parse_dates=['entry_time','exit_time'])
    adaptive = labels[labels.allowed&labels.strategy.isin(['mean2','breakout','retest','momentum','sweep'])]
    old = CFG.copy()
    try:
        CFG.update(risk=.0025,reduced=.00125)
        record(adaptive,'half_risk')
    finally:
        CFG.update(old)
    pd.DataFrame(windows).to_csv(folder/'followup_windows.csv',index=False)
    pd.DataFrame(checks).to_csv(folder/'followup.csv',index=False)


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('folder',type=Path)
    main(parser.parse_args().folder)

