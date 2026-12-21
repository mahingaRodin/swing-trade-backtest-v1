"""Offline GBPUSD target comparison. Run as python -m scripts.compare_targets."""
import gzip
import json
import os
from pathlib import Path

import numpy as np
import pandas as pd

from quant.swing_retest import (
    ExecutionConfig, RetestConfig, backtest_signals, generate_signals, summarize_trades,
)


def read_bars(folder):
    frames = []
    for year in range(2020, 2026):
        with gzip.open(folder / 'h4' / f'{year}.zbars') as stream:
            data = np.frombuffer(stream.read(), dtype='<i8').reshape(-1, 6)
        if len(data) < 1500 or not (data[:, 2] >= data[:, 3]).all():
            raise ValueError(f'Check H4 cache format for {year}')
        # Put both 21 and 22 UTC session starts on the following calendar day.
        index = pd.to_datetime(data[:, 0], unit='ms', utc=True) + pd.Timedelta(hours=3)
        frames.append(pd.DataFrame(data[:, 1:5] / 100000, index=index,
                                   columns=['open', 'high', 'low', 'close']))
    bars = pd.concat(frames)
    if (bars.groupby(level=0).nunique() > 1).any().any():
        raise ValueError("Conflicting duplicate H4 candles")
    return bars[~bars.index.duplicated(keep="last")].sort_index()


def compare(bars):
    for target in (2, 1):
        cfg = RetestConfig(allow_shorts=False, target_r=target)
        signals, _ = generate_signals(bars, cfg)
        trades, _, equity = backtest_signals(
            bars, signals, cfg, ExecutionConfig(risk_percent=0.25, maximum_daily_loss_percent=1)
        )
        stats = summarize_trades(trades, equity)
        print(target, {k: round(float(v), 4) for k, v in stats.items()
                       if k in ('wins','losses','net_profit','profit_factor','win_rate',
                                'total_costs','average_win','average_loss','maximum_drawdown_percent')})


def check_ticks(folder, report_dir):
    """Hold entries fixed and retain original commission and swap charges."""
    html = (report_dir / 'report.html').read_text(encoding='utf8')
    report = json.JSONDecoder().raw_decode(html.split('id="backtesting-report">')[1].lstrip())[0]
    events = json.loads((report_dir / 'events.json').read_text(encoding='utf-8-sig'))
    stops = {e['time']: e['sl'] for e in events if e['event'] == 'Create Position'}
    results = []
    for trade in report['history']['items']:
        start, end = trade['entryTime'], trade['closeTime']
        entry = trade['entryPrice']
        target = round(100000 * (2 * entry - stops[start]))
        net = trade['net']
        matched_entry = False
        for day in pd.date_range(pd.Timestamp(start, unit='ms').normalize(),
                                 pd.Timestamp(end, unit='ms').normalize()):
            with gzip.open(folder / 't1' / day.strftime('%Y%m%d.zticks')) as stream:
                ticks = np.frombuffer(stream.read(), dtype='<i8').reshape(-1, 3)
            ticks = ticks[(ticks[:, 0] >= start) & (ticks[:, 0] <= end)]
            if not len(ticks):
                continue
            if start in ticks[:, 0]:
                matched_entry = True
                assert round(entry * 100000) in ticks[ticks[:, 0] == start, 2]
            hits = ticks[ticks[:, 1] >= target]
            if len(hits):
                net = ((target / 100000 - entry) * trade['volume']
                       + trade['commissions'] + trade['swaps'])
                break
        if not matched_entry:
            raise ValueError('Missing entry tick')
        results.append(round(net, 2))
    print('Fixed entries 1R', results, round(sum(results), 2))


if __name__ == '__main__':
    cache = Path(os.environ['APPDATA']) / 'Spotware/Cache/fusionmarkets/BacktestingCache'
    folder, = [p.parent.parent for p in cache.rglob('GBPUSD/h4/2025.zbars')]
    bars = read_bars(folder)
    for start, end in ((2020, 2023), (2024, 2025)):
        print(start, end)
        compare(bars.loc[str(start):str(end)])
    check_ticks(folder, Path.home() / 'Documents/cTrader/reports_html/GBPUSD-H4-2025-ticks/demo_10000')
