"""Counterfactual fills are computed independently from portfolio admission."""
import math
import numpy as np
import pandas as pd

from .signals import CFG


def outcome(row, tape, p: dict, cost=1., delay=0, stop=None, reward=None,
            profile='fixed', optimistic=False, events=()) -> dict:
    if profile in ('partial','runner'):
        # Equal risk per unit on each leg. Require exact allocation in simulate.
        fractions = [(.4,1),(.3,2),(.3,3)] if profile=='partial' else [(.5,1),(.5,3)]
        legs = [outcome(row,tape,p,cost,delay,stop,multiple,
                        'trail' if profile=='runner' and multiple==3 else 'fixed',
                        optimistic,events) for _,multiple in fractions]
        for leg in legs:
            if leg['reject']:
                return leg
        result = dict(legs[-1],divisor=10 if profile=='partial' else 2,
                      exit_time=max(a['exit_time'] for a in legs),
                      ambiguous=any(a['ambiguous'] for a in legs))
        for key in ('price','net','fee','gain','mae','mfe'):
            result[key] = sum(weight*leg[key] for (weight,_),leg in zip(fractions,legs))
        return result
    idx, values = tape
    t = row.entry_time + pd.Timedelta(minutes=delay)
    begin,end = CFG['entry_hours_utc']
    if (t.month,t.day) in {(12,24),(12,25),(12,31),(1,1)}:
        return dict(reject='holiday')
    if not begin<=t.hour<end or t.day_of_week>=5:
        return dict(reject='session')
    if any(abs((event-t).total_seconds())<=60*CFG['event_buffer_minutes'] for event in events):
        return dict(reject='event')
    i = idx.searchsorted(t)
    if i==0 or i>=len(idx) or idx[i]!=t or idx[i-1]!=t-pd.Timedelta(minutes=1):
        return dict(reject='stale')
    d = row.side
    tick = p['tick']
    slip = math.ceil(p['slip']*cost/tick-1e-9)*tick
    rate = p['commission']*cost
    ref = values[i,0]
    half = np.ceil(values[i,4]*cost/(2*tick)-1e-9)*tick
    if not np.isfinite(half) or 2*half>p['max_spread']:
        return dict(reject='spread')
    entry = ref+d*(half+slip)
    distance = row.atr*(stop or CFG['stop_atr'])
    if row.strategy=='sweep' or profile=='structure':
        level = row.low if d>0 else row.high
        distance = max(distance,d*(ref-level)+.15*row.atr)
    distance = math.ceil(distance/tick)*tick
    target = ref+d*math.ceil(distance*(reward or CFG['reward_r'])/tick)*tick
    if profile=='mean':
        target = round(row.mean/tick)*tick
    if profile=='channel':
        target = row.upper if d>0 else row.lower
    sl = ref-d*distance
    risk = d*(entry-sl)+slip+rate*(entry+sl-d*slip)
    gain = d*(target-entry)-slip-rate*(entry+target-d*slip)
    expense = 2*(half+slip)+rate*2*entry
    if distance-half<p['min_stop'] or gain<=0 or expense>p['max_cost_fraction']*distance:
        return dict(reject='cost_or_stop')
    # Exit on the last scheduled minute before 20 UTC. Use first later open on gaps.
    until = t.replace(hour=CFG['flatten_hour_utc']-1,minute=59)
    j = min(idx.searchsorted(until),len(idx)-1)
    if idx[j]<until:
        raise ValueError(f'Truncated history at {t}')
    op,hi,lo,cl,sp = values[i:j+1].T
    width = np.ceil(np.nan_to_num(sp,nan=p['max_spread'])*cost/(2*tick)-1e-9)*tick
    adverse = (lo if d>0 else hi)-d*width
    good = (hi if d>0 else lo)-d*width
    stopline = np.full(len(op),sl)
    if profile in ('trail','protect'):
        best = np.maximum.accumulate(d*good)
        lock = np.maximum(d*entry+2*entry*rate+slip,best-row.atr)
        stopline[1:] = np.where(best[:-1]>=d*entry+risk,d*lock[:-1],sl)
    hit = d*(adverse-stopline)<=0
    take = d*(good-target)>=0
    hits = np.flatnonzero(hit|take)
    k = hits[0] if len(hits) else len(op)-1
    ambiguous = bool(hit[k] and take[k])
    opening = op[k]-d*width[k]
    if idx[i+k]>until:
        price,why = opening,'gap_timeout'
        ambiguous = False
    elif hit[k] and not (optimistic and take[k]):
        price,why = d*min(d*opening,d*stopline[k]),'stop'
    elif take[k]:
        price,why = target,'target'
    else:
        price,why = cl[k]-d*width[k],'time'
    price -= d*slip
    fee = rate*(price+entry)
    net = d*(price-entry)-fee
    # Exclude the exit bar's unknowable post-fill extrema.
    worst = min(net,float((d*(adverse[:k]-entry)-slip-rate*(entry+adverse[:k])).min(initial=0)))
    best = max(net,float((d*(good[:k]-entry)-slip-rate*(entry+good[:k])).max(initial=0)))
    return dict(reject='', entry_time=t,exit_time=idx[i+k],entry=entry,price=price,
                sl=sl,target=target,reason_exit=why,fee=fee,slip=2*slip,spread=2*half,
                net=net,risk=risk,gain=gain,mae=worst,mfe=best,ambiguous=ambiguous,
                margin=entry*p['margin_rate'],expense=expense)


def simulate(rows, step: int, capital=150., journal=None, *, minimum_only=False):
    """Single portfolio slot. Chronological, closed positions only at reset."""
    if step<1 or not np.isfinite(capital) or capital<=0 or not 0<CFG['reduced']<=CFG['risk']<=.005:
        raise ValueError('unsafe sizing')
    cash = peak = day_start = week_start = capital
    day = week = busy = pause = None
    locked = False
    streak = 0
    dd = 0.
    trades = []
    for r in rows:
        t = r.entry_time
        reason = ''
        if busy is not None and t<=busy:
            reason = 'occupied'
        elif locked:
            reason = 'drawdown_lock'
        elif pause is not None and t<pause:
            reason = 'cooldown'
        if not reason:
            if day!=t.date():
                day,day_start = t.date(),cash
            if week!=t.isocalendar()[:2]:
                week,week_start = t.isocalendar()[:2],cash
            fraction = CFG['reduced'] if streak>=2 else CFG['risk']
            budget = min(cash*fraction,cash-day_start*(1-CFG['daily']),
                         cash-week_start*(1-CFG['weekly']),cash-peak*(1-CFG['drawdown']))
            increment = step*getattr(r,'divisor',1)
            units = math.floor(min(budget/r.risk,cash/r.margin)/increment)*increment
            if minimum_only:
                units = min(units, step) if increment == step else 0
            if units<step:
                reason = 'risk_limit' if budget<=0 else 'minimum_or_margin'
        if reason:
            if journal is not None:
                journal.append((t,r.symbol,r.strategy,reason))
            continue
        # Conservative within-position bound assumes excursion high precedes low.
        high = max(peak,cash+units*r.mfe)
        low = cash+units*r.mae
        dd = max(dd,1-low/high)
        locked |= dd>=CFG['drawdown']
        peak = high
        cash += units*r.net
        busy = r.exit_time
        streak = streak+1 if r.net<0 else 0 if r.net>0 else streak
        if streak>=3:
            pause = busy+pd.Timedelta(hours=CFG['cooldown_hours'])
        trades.append(dict(**r._asdict(),units=units,planned=units*r.risk,pnl=units*r.net,
                           balance=cash,dd=dd,locked=locked))
    return trades



