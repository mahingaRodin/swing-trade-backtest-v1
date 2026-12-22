"""AUD/USD carry, $150. Monthly liquidation-value accounting for partial rolls."""
import numpy as np
import pandas as pd

from scripts.carry_75 import ROOT, BUDGET, data, indicators, opportunities

OUT = ROOT/'data/processed/carry_150'
CAPITAL = 150.


def simulate(trades, *, roll, buffer, costs='base', step=1):
    """Keep identical month boundaries. Reserve exit fees in each month.

    At the next fixing credit the unused exit fee plus avoided entry fee
    only for overlapping units with the same side and no gap in exposure.
    Sizing never counts the savings before they are known.
    """
    if costs not in ('base','no_credit','stress') or step < 1:
        raise ValueError('Invalid execution assumption')
    cash = peak = CAPITAL
    dd = 0.
    rate = .0015 if costs == 'stress' else .0006
    rows = []
    previous = None
    for t in trades:
        entry, path = t['entry'], t['path']
        annual = (abs(t['rate']) if costs == 'base' else 0) - (.03 if costs=='stress' else .015)
        sizing = buffer*t['distance'] + entry*(rate + max(-annual,0)*35/365)
        units = int(min(cash*BUDGET/sizing, cash/entry)/step)*step
        if units == 0:
            previous = None
            continue
        kept, savings = 0, 0.
        if (roll and previous and previous['end']==t['start']
                and previous['side']==t['side']):
            if not np.isclose(previous['exit'],entry):
                raise ValueError('Roll must use a shared fixing')
            kept = min(units,previous['units'])
            savings = kept*rate*(previous['entry']+entry)/2
        days = (path.index-t['start']).days.to_numpy()
        carry = units*entry*annual*days/365
        gross = units*t['side']*(path.to_numpy()-entry)
        fee = units*entry*rate
        pnl = gross+carry-fee+savings
        for marked in cash+pnl:
            peak = max(peak,marked)
            dd = max(dd,1-marked/peak)
        previous = dict(month=t['month'],start=t['start'],end=t['end'],entry=entry,
                        exit=t['exit'],side=t['side'],distance=t['distance'],units=units,kept=kept,
                        gross=gross[-1],carry=carry[-1],fee_reserve=fee,savings=savings,
                        net=pnl[-1],balance=cash+pnl[-1],budget=cash*BUDGET,
                        over_budget=pnl[-1]<-cash*BUDGET)
        rows.append(previous)
        cash += pnl[-1]
    net = np.array([r['net'] for r in rows])
    wins, losses = net[net>0], net[net<0]
    wout = wins.sum()-wins.max() if wins.size else 0
    stats = dict(eligible=len(trades),active_months=len(rows),ending=cash,dd_pct=dd*100,
                 win_pct=100*len(wins)/len(rows) if rows else None,
                 pf=wins.sum()/-losses.sum() if losses.size else None,
                 pf_without_best=wout/-losses.sum() if losses.size else None,
                 avg_win=wins.mean() if wins.size else None,
                 avg_loss=losses.mean() if losses.size else None,
                 rolled=sum(r['kept']>0 for r in rows),
                 fees=sum(r['fee_reserve']-r['savings'] for r in rows),
                 carry=sum(r['carry'] for r in rows),
                 over_budget=sum(r['over_budget'] for r in rows))
    return stats,rows


def main():
    prices,rates = data()
    OUT.mkdir(parents=True,exist_ok=True)
    rows,ledgers,windows = [],[],[]
    price = prices.AUD
    f = indicators(price,rates.AUD)
    for period,first,until in [('early','2001-01','2016-01'),('later','2016-01','2026-11')]:
        first,until = pd.Period(first,'M'),pd.Period(until,'M')
        signals = opportunities(price,f,first,until,False)
        for label,roll,buffer in [('baseline',False,1),('roll',True,1),
                                  ('buffer',False,2),('both',True,2)]:
            for mode in ['base','no_credit','stress','minimum']:
                args = dict(roll=roll,buffer=buffer,costs='base' if mode=='minimum' else mode,
                            step=1000 if mode=='minimum' else 1)
                key = dict(period=period,variant=label,scenario=mode)
                stats,ledger = simulate(signals,**args)
                rows.append({**key,**stats})
                ledgers.extend({**key,**r} for r in ledger)
                if period=='later':
                    for start in pd.period_range(first,until-5,freq='M'):
                        subset = [t for t in signals if start<=t['month']<start+5]
                        stats,_ = simulate(subset,**args)
                        windows.append({**key,'start':start,'exit_month':start+5,**stats})
    for name,records in [('summary',rows),('months',ledgers),('windows',windows)]:
        pd.DataFrame(records).to_csv(OUT/(name+'.csv'),index=False,float_format='%.10g')
    print(pd.DataFrame(rows).query("scenario=='base'").round(4).to_string(index=False))


if __name__=='__main__':
    main()
