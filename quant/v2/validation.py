"""Rolling evaluation, calibrated qualification and descriptive statistics."""
import numpy as np
import pandas as pd

from .signals import CFG

FOLDS = pd.date_range('2022-07-01','2025-10-01',freq='QS',tz='UTC')
SEED = CFG['seed']


def qualify(pool: pd.DataFrame, folder):
    from sklearn.ensemble import RandomForestClassifier, HistGradientBoostingClassifier
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    from sklearn.metrics import (roc_auc_score, average_precision_score, brier_score_loss,
                                 precision_score, recall_score)
    from threadpoolctl import threadpool_limits
    cols = ['vol','eff','z','mom','side','trend','spread','score','atr']
    x = pool[cols].assign(hour=pool.entry_time.dt.hour,weekday=pool.entry_time.dt.dayofweek)
    y = pool.net.gt(0).astype(int)
    details, selected = [], []
    for t in FOLDS:
        v = t-pd.DateOffset(months=6)
        train = (pool.entry_time>=t-pd.DateOffset(months=30))&(pool.exit_time<v-pd.Timedelta(days=1))
        val = (pool.entry_time>=v)&(pool.exit_time<t-pd.Timedelta(days=1))
        test = (pool.entry_time>=t)&(pool.entry_time<t+pd.DateOffset(months=3))
        if min(y[train].nunique(),y[val].nunique())<2 or not test.any():
            continue
        r = (pool.net/pool.risk)[train]
        win,loss = r[r>0].mean(),-r[r<=0].mean()
        models = {'logit':make_pipeline(StandardScaler(),LogisticRegression()),
                  'forest':RandomForestClassifier(n_estimators=80,min_samples_leaf=20,random_state=SEED),
                  'boost':HistGradientBoostingClassifier(max_iter=50,max_leaf_nodes=7,
                        early_stopping=False,random_state=SEED)}
        for name,model in models.items():
            with threadpool_limits(limits=1):
                model.fit(x[train],y[train])
                cal = LogisticRegression().fit(model.predict_proba(x[val])[:,1:],y[val])
                p = cal.predict_proba(model.predict_proba(x[test])[:,1:])[:,1]
            ev = p*win-(1-p)*loss
            truth = y[test]
            details.append(dict(model=name,start=t,train=train.sum(),validation=val.sum(),
                n=test.sum(),brier=brier_score_loss(truth,p),coverage=(ev>0).mean(),
                auc=roc_auc_score(truth,p) if truth.nunique()==2 else np.nan,
                pr_auc=average_precision_score(truth,p),precision=precision_score(truth,ev>0,zero_division=0),
                recall=recall_score(truth,ev>0,zero_division=0)))
            selected.append(pool[test].assign(model=name,prob=p,ev_r=ev))
    pd.DataFrame(details).to_csv(folder/'calibration.csv',index=False)
    all_predictions = pd.concat(selected)
    all_predictions.to_csv(folder/'predictions.csv',index=False)
    return all_predictions[all_predictions.ev_r>0]


def pairs(prices, folder):
    from statsmodels.tsa.stattools import coint
    logs = np.log(pd.concat(prices,axis=1).dropna())
    tests = []
    for t in FOLDS:
        train = logs[(logs.index<t-pd.DateOffset(months=6))&(logs.index>=t-pd.DateOffset(months=30))]
        a,b = train.values.T
        p = coint(a,b,maxlag=5,autolag=None)[1]
        tests.append(dict(start=t,p=p,significant=p<.05/len(FOLDS)))
    pd.DataFrame(tests).to_csv(folder/'pairs.csv',index=False)


def stats(trades, capital=150.):
    if not trades:
        return dict(n=0,final=capital,dd=0.)
    x = np.array([a['pnl'] for a in trades])
    w = x>0
    rolling = np.convolve(w,np.ones(15),mode='valid') if len(x)>=15 else np.array([])
    def longest(seq):
        return int(np.diff(np.flatnonzero(np.r_[True,~seq,True])).max()-1)
    return dict(n=len(x),final=capital+x.sum(),wr=w.mean(),dd=trades[-1]['dd'],
        pf=x[w].sum()/-x[x<0].sum() if (x<0).any() else np.nan,expectancy=x.mean(),
        worst=x.min(),best=x.max(),loss_run=longest(x<0),win_run=longest(w),
        avg_win=x[w].mean() if w.any() else np.nan,avg_loss=x[x<0].mean() if (x<0).any() else np.nan,
        rolling_count=len(rolling),consistent=(rolling>=12).mean() if len(rolling) else np.nan,
        rolling_min=rolling.min() if len(rolling) else np.nan,rolling_max=rolling.max() if len(rolling) else np.nan,
        rolling_mean=rolling.mean() if len(rolling) else np.nan,
        ambiguous=sum(a['ambiguous'] for a in trades),
        commissions=sum(a['fee']*a['units'] for a in trades),
        slip=sum(a['slip']*a['units'] for a in trades),
        hours=sum((a['exit_time']-a['entry_time']).total_seconds()/3600 for a in trades))


def bootstrap(trades):
    if len(trades)<30:
        return {}
    pnl = np.array([a['pnl'] for a in trades])
    rng = np.random.default_rng(SEED)
    starts = rng.integers(len(pnl),size=(10000,(len(pnl)+4)//5))
    sampled = pnl[(starts[:,:,None]+np.arange(5))%len(pnl)].reshape(10000,-1)[:,:len(pnl)]
    total = sampled.sum(axis=1)
    return dict(low=np.quantile(total,.025),high=np.quantile(total,.975),loss=(total<0).mean())

