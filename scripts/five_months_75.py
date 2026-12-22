"""Five-month GBPUSD profit-protection replays with $75 and no deposits."""
import os
from pathlib import Path

import pandas as pd
from quant.swing_retest import ExecutionConfig, RetestConfig, generate_signals, backtest_signals
from scripts.compare_targets import read_bars
from scripts.fx_validation import ROOT, PAIRS, load

OUT = ROOT / "data/processed/five_months_75"


def replay(bars, signals, rule, start, end, step):
    lo, hi = bars.index.searchsorted([start, end])
    selected = [dict(s, entry_index=s["entry_index"]-lo) for s in signals
                if lo <= s["entry_index"] < hi]
    execution = ExecutionConfig(starting_balance=75, risk_percent=.25,
                                maximum_daily_loss_percent=1, volume_step=step,
                                minimum_volume=step)
    trades, events, equity = backtest_signals(bars.iloc[lo:hi], selected, rule, execution)
    net = trades.get('net_pnl', pd.Series(dtype=float))
    ending = equity.equity.iloc[-1]
    assert abs(ending - 75 - net.sum()) < 1e-7
    return dict(start=start.date(), through=(end-pd.Timedelta(days=1)).date(),
                step=step, signals=len(selected), trades=len(trades),
                undersized=(events.reason=='below_minimum_volume').sum() if len(events) else 0,
                open_at_end=(trades.exit_reason=='OPEN_AT_DATA_END').sum() if len(trades) else 0,
                ending=ending, drawdown_pct=100*(1-equity.equity/equity.equity.cummax()).max()), trades


def evaluate(bars, label, first, end, both):
    rule = RetestConfig(allow_shorts=both, protect_after_one_r=True)
    signals, _ = generate_signals(bars, rule)
    periods = pd.date_range(first, end, freq='MS', tz='UTC')
    windows, totals = [], []
    for step in (1000, 1):
        key = dict(source=label, directions='both' if both else 'long')
        info, ledger = replay(bars, signals, rule, periods[0], periods[-1], step)
        totals.append({**key, **info})
        if len(ledger):
            ledger.to_csv(OUT/f"{label}-{key['directions']}-{step}.csv", index=False)
        for start, stop in zip(periods, periods[5:]):
            info, _ = replay(bars, signals, rule, start, stop, step)
            windows.append({**key, **info})
    return windows, totals


if __name__ == '__main__':
    OUT.mkdir(parents=True,exist_ok=True)
    cache = Path(os.environ['APPDATA'])/'Spotware/Cache/fusionmarkets/BacktestingCache'
    folder, = [p.parent.parent for p in cache.rglob('GBPUSD/h4/2025.zbars')]
    fusion = read_bars(folder)
    all_windows, continuous = [], []
    def add(*args):
        w, t = evaluate(*args)
        all_windows.extend(w)
        continuous.extend(t)
    for both in (False, True):
        add(fusion, 'Fusion-GBPUSD','2020-04-01','2026-01-01',both)
    for pair in PAIRS:
        grouped = load(pair).resample('4h')
        bars = grouped.agg(dict(open='first', high='max', low='min', close='last'))
        bars = bars[grouped.size()==4]
        add(bars, 'Yahoo-'+pair,'2025-04-01','2026-12-01', True)
    df = pd.DataFrame(all_windows)
    df.round(6).to_csv(OUT/'windows.csv',index=False)
    pd.DataFrame(continuous).round(6).to_csv(OUT/'continuous.csv',index=False)
    separate = df.query("source=='Fusion-GBPUSD' and directions=='both' and step==1").iloc[::5]
    separate.round(6).to_csv(OUT/'nonoverlapping.csv', index=False)
    summary = df.groupby(['source','directions','step']).agg(
        windows=('ending','size'), profitable=('ending',lambda s:(s>75).sum()),
        flat=('ending',lambda s:(s==75).sum()), minimum=('ending','min'),
        median=('ending','median'), mean=('ending','mean'), maximum=('ending','max'),
        most_trades=('trades','max'), worst_dd_pct=('drawdown_pct','max'))
    summary.round(4).to_csv(OUT/'summary.csv')
    print(summary.round(4).to_string())
