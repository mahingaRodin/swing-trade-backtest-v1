"""Render all candidates, including inactive and rejected variants."""
import argparse
from pathlib import Path
import pandas as pd


def render(folder: Path):
    def read(name):
        return pd.read_csv(folder/(name+'.csv'))
    def fmt(value):
        return '—' if pd.isna(value) else f'{value:.2f}'
    text = ['# V2 five-month results','',f'Run {folder.name}. All amounts in USD. CONTINUE_RESEARCH.',
            '', 'Each of 38 overlapping windows starts at $150. The latest covers August–December 2025. '
            'The continuous columns cover July 2022–December 2025 or until the risk limits prevent further trades. '
            'A dash means undefined. The history has been inspected and cannot serve as a fresh holdout. '
            'See [method and limitations](V2.md).','']
    for step in [1000,1]:
        text += [f'## {step:,} unit minimum and increment','']
        for title,main,windows in [('Strategy comparison','summary','windows'),
                                    ('Adaptive exit and cost tests','stress','stress_windows'),
                                    ('Exploratory follow-up','followup','followup_windows')]:
            text.extend(['### '+title,'',
                '| Rule | Five-month median | Mean | Low | High | Profitable / 38 | Latest | Latest trades | Continuous end | Trades | Win % | PF | DD % | 12+ wins / rolling 15 |',
                '|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|'])
            table = read(main).rename(columns={'case':'name'})
            frame = read(windows).rename(columns={'case':'name'})
            for r in table[table.step==step].itertuples():
                w = frame[(frame.name==r.name)&(frame.step==step)].sort_values('start')
                assert len(w)==38
                x = w.final
                roll = '—' if pd.isna(r.consistent) else f'{round(r.consistent*r.rolling_count)}/{int(r.rolling_count)}'
                text.append('| '+' | '.join([r.name,*map(fmt,[x.median(),x.mean(),x.min(),x.max()]),
                    str(sum(x>150)),fmt(x.iloc[-1]),str(w.n.iloc[-1]),fmt(r.final),str(r.n),
                    fmt(100*r.wr),fmt(r.pf),fmt(100*r.dd),roll])+' |')
            text.append('')
    return '\n'.join(text)


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('folder',type=Path)
    args = parser.parse_args()
    (args.folder/'results.md').write_text(render(args.folder),encoding='utf-8')

