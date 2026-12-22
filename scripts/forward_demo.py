"""Summarize a local forward journal without counting unfilled signals as trades."""
import csv
import math
from datetime import datetime
from pathlib import Path
from statistics import mean

JOURNAL = Path(__file__).resolve().parents[1]/'data/processed/forward_demo.csv'
FIELDS = ['utc','instance','event','id','gross_usd','commission_cost_usd','swap_signed_usd','risk_usd']


def summarize(rows):
    groups = {}
    seen = set()
    for row in rows:
        instance, event, key = (row[k].strip() for k in ('instance','event','id'))
        when = datetime.fromisoformat(row['utc'])
        if when.tzinfo is None or when.utcoffset().total_seconds() != 0:
            raise ValueError('Use UTC timestamps with +00:00')
        if not instance or not key or event not in ('signal','closed'):
            raise ValueError('Instance, event and unique ID required')
        unique = (instance,event,key)
        if unique in seen:
            raise ValueError('Duplicate event')
        seen.add(unique)
        g = groups.setdefault(instance, {'signals':0,'closed':[]})
        if event == 'signal':
            g['signals'] += 1
            continue
        gross, cost, swap, risk = (float(row[k]) for k in FIELDS[4:])
        if not all(map(math.isfinite,(gross,cost,swap,risk))) or cost < 0 or risk <= 0:
            raise ValueError('Invalid trade amounts')
        g['closed'].append((when, gross-cost+swap, risk))
    for name, g in groups.items():
        closed = sorted(g['closed'], key=lambda x:x[0])
        wins = [net for _,net,_ in closed if net > 0]
        losses = [net for _,net,_ in closed if net < 0]
        pnl = peak = drawdown = 0
        for _,net,_ in closed:
            pnl += net
            peak = max(peak,pnl)
            drawdown = max(drawdown,peak-pnl)
        yield dict(instance=name, signals=g['signals'], closed=len(closed),
                   net=round(pnl,2), closed_drawdown=round(drawdown,2),
                   win_pct=round(100*len(wins)/len(closed),2) if closed else None,
                   pf=round(sum(wins)/-sum(losses),3) if losses else None,
                   avg_win=round(mean(wins),2) if wins else None,
                   avg_loss=round(mean(losses),2) if losses else None,
                   over_budget=sum(-net>risk+0.005 for _,net,risk in closed))


if __name__ == '__main__':
    JOURNAL.parent.mkdir(exist_ok=True,parents=True)
    if not JOURNAL.exists():
        with JOURNAL.open('x', newline='') as f:
            csv.writer(f).writerow(FIELDS)
    with JOURNAL.open(encoding='utf-8-sig', newline='') as f:
        print(list(summarize(csv.DictReader(f))) or 'No forward events recorded.')
