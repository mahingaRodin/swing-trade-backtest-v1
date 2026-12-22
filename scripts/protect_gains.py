"""Paired closed-bar exit experiment. Run python -m scripts.protect_gains."""
import os
from pathlib import Path

import pandas as pd

from quant.swing_retest import (ExecutionConfig, RetestConfig, backtest_signals,
                                generate_signals, summarize_trades)
from scripts.compare_targets import read_bars
from scripts.fx_validation import load, PAIRS, ROOT

OUT = ROOT / 'data/processed/protect_gains'


def sample(bars, name, start, end, both=False):
    bars = bars.loc[start:end]
    for protect in (False, True):
        rule = RetestConfig(allow_shorts=both, protect_after_one_r=protect)
        signals, _ = generate_signals(bars, rule)
        for slip in (2, 4):
            execution = ExecutionConfig(risk_percent=.25, maximum_daily_loss_percent=1,
                                        slippage_price_per_fill=slip*.0001)
            trades, _, equity = backtest_signals(bars, signals, rule, execution)
            s = summarize_trades(trades, equity)
            moves = 0 if trades.empty else (trades.stop_price != trades.initial_stop_price).sum()
            trades.to_csv(OUT/f'{name}-{protect}-{slip}.csv', index=False)
            yield dict(sample=name, protect=protect, slip=slip, moved=moves, **s)


if __name__ == '__main__':
    OUT.mkdir(parents=True, exist_ok=True)
    cache = Path(os.environ['APPDATA']) / 'Spotware/Cache/fusionmarkets/BacktestingCache'
    folder, = [p.parent.parent for p in cache.rglob('GBPUSD/h4/2025.zbars')]
    bars = read_bars(folder)
    rows = list(sample(bars, 'Fusion2020-23', '2020', '2023'))
    rows.extend(sample(bars, 'Fusion2024-25', '2024', '2025'))
    rows.extend(sample(bars, 'Both2020-23', '2020', '2023', True))
    rows.extend(sample(bars, 'Both2024-25', '2024', '2025', True))
    for pair in PAIRS:
        h = load(pair)
        grouped = h.resample('4h')
        bars = grouped.agg(dict(open='first', high='max', low='min', close='last'))
        bars = bars[grouped.size() == 4]
        rows.extend(sample(bars, pair, '2025', '2026-12-18'))
    df = pd.DataFrame(rows).round(4)
    df.to_csv(OUT/'summary.csv',index=False)
    print(df.query('slip==2')[['sample','protect','moved','wins','losses','net_profit','profit_factor','maximum_drawdown_percent']].to_string(index=False))
