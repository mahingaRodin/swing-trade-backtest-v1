"""Simultaneous uncertainty bands for the twelve later base-case series."""
import numpy as np
import pandas as pd
from scripts.carry_75 import OUT


def intervals(x, block=12, draws=10000):
    """Resample aligned circular blocks. Annualize arithmetic monthly means."""
    n, k = x.shape
    rng = np.random.default_rng(75)
    samples = np.empty((draws,k))
    for i in range(0, draws, 250):
        count = min(250,draws-i)
        starts = rng.integers(n,size=(count,(n+block-1)//block,1))
        indices = ((starts+np.arange(block))%n).reshape(count,-1)[:,:n]
        samples[i:i+count] = x[indices].mean(axis=1)
    se = samples.std(axis=0,ddof=1)
    if (se<=0).any():
        raise ValueError('No return variation')
    center = x.mean(axis=0)
    cutoff = np.quantile(np.abs((samples-center)/se).max(axis=1),.95)
    return 1200*np.column_stack([center,center-cutoff*se,center+cutoff*se])


if __name__=='__main__':
    trades=pd.read_csv(OUT/'trades.csv').query("period=='later' and scenario=='base'").copy()
    trades['ret'] = trades.net/(trades.balance-trades.net)
    monthly = trades.pivot(index='month',columns=['currency','confirm'],values='ret').fillna(0)
    assert monthly.shape==(130,12)
    frames=[]
    for length in (6,12):
        band=pd.DataFrame(intervals(monthly.to_numpy(),length),index=monthly.columns,
                          columns=['annual_mean_pct','low_pct','high_pct'])
        frames.append(band.assign(block=length))
    result=pd.concat(frames).reset_index()
    result.to_csv(OUT/'uncertainty.csv',index=False)
    print(result.query('block==12').round(3).to_string(index=False))
