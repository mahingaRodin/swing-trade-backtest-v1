"""Annual FX selection using a rolling five-year training window."""
from itertools import product
import numpy as np
import pandas as pd

from scripts.fx_search_150 import (RULES, PAIRS, OUT, END, BUDGET, CAPITAL, data,
                                   paths, prepare, run)

GRID = list(product(RULES, ('month','half','week'), (2,3,4)))


def size_limit(item, budget=BUDGET, capital=CAPITAL):
    _,_,_,_,entry,distance,carry,_,_ = item
    unit = 2*distance+entry*(.0006+max(.015-carry,0)*35/365)
    # Calculate without notional cap as a separate check of the binding constraint.
    return int(capital*budget/unit), unit*1000/budget


def pick(tape,year,grid=GRID):
    # Leave a full calendar month between final training exit and deployment.
    start = pd.Timestamp(year-6,12,1)
    stop = pd.Timestamp(year-1,12,1)
    candidates = []
    for strategy in grid:
        trades = list(paths(tape,*strategy,start,stop))
        normal,_ = run(trades,tape[0])
        adverse,_ = run(trades,tape[0],stress=True)
        acceptable = all(s['periods']>=20 and s['dd_pct']<=4 and
                         s['overruns']<=s['periods']*.05 and s['ending']>CAPITAL
                         for s in (normal,adverse))
        if acceptable:
            candidates.append((min(normal['ending'],adverse['ending']),strategy))
    return max(candidates) if candidates else (CAPITAL,None)


def walk(tape, selections, start, stop):
    for year, rule in selections.items():
        a,b = max(start,pd.Timestamp(year,1,1)), min(stop,pd.Timestamp(year+1,1,1))
        if a<b and rule:
            yield from paths(tape,*rule,a,b)


def main():
    tape = prepare(*data())
    OUT.mkdir(exist_ok=True,parents=True)
    selections,log = {},[]
    for year in range(2016,2027):
        score,choice = pick(tape,year)
        selections[year] = choice
        log.append(dict(year=year,training_worst_ending=score,
                        rule=choice[0] if choice else 'cash',
                        schedule=choice[1] if choice else '',width=choice[2] if choice else ''))
    print(pd.DataFrame(log).to_string(index=False))
    pd.DataFrame(log).to_csv(OUT/'walk_choices.csv',index=False)
    a = pd.Timestamp(2016,1,1)
    trades = list(walk(tape,selections,a,END))
    results,windows,limits = [],[],[]
    for label,step,stress in [('regular',1,False),('stress',1,True),('minimum',1000,False)]:
        stats,ledger = run(trades,tape[0],stress,step,True)
        results.append(dict(scenario=label,**stats))
        if ledger:
            pd.DataFrame(ledger).to_csv(OUT/f'walk_{label}.csv',index=False)
        for start in pd.date_range(a,END-pd.DateOffset(months=5),freq='MS'):
            stop=start+pd.DateOffset(months=5)
            batch=walk(tape,selections,start,stop)
            stats,_=run(batch,tape[0],stress,step)
            windows.append(dict(start=start,exit_month=stop,scenario=label,**stats))
    for rule,freq,width in GRID:
        batch=list(paths(tape,rule,freq,width,a,END))
        caps=[size_limit(item) for item in batch]
        if not caps:
            continue
        sizes,capital=zip(*caps)
        limits.append(dict(rule=rule,schedule=freq,width=width,signals=len(batch),
                           max_affordable_units=max(sizes),median_units=np.median(sizes),
                           min_capital_for_1000=min(capital),
                           eligible_at_1000=sum(s>=1000 for s in sizes)))
    sizes=[]
    fixed=list(paths(tape,'AUD','month',3,a,END))
    for step in (1,5,10,20,50,100,1000):
        for stress in (False, True):
            result,_=run(fixed,tape[0],stress=stress,step=step)
            sizes.append(dict(step=step,stress=stress,**result))
    for name,rows in [('increment_check',sizes),('walk_summary',results),('walk_windows',windows),('size_limits',limits)]:
        pd.DataFrame(rows).to_csv(OUT/(name+'.csv'),index=False)
    print(pd.DataFrame(results).round(4).to_string(index=False))
    print(pd.DataFrame(windows).groupby('scenario').ending.agg(
        ['mean','median','min','max',lambda s:(s>150).sum(),lambda s:(s==150).sum()]).to_string())
    print(pd.DataFrame(limits).sort_values('min_capital_for_1000').head(2).to_string(index=False))


if __name__=='__main__':
    main()
