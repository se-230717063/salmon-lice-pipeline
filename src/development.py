"""Development-only regression comparison on the original forecast clock."""
from contextlib import closing
from datetime import date
import hashlib

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.metrics import average_precision_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import FunctionTransformer

from build_training import FEATURES, FIRST, TEST_START
from db import connect, ROOT
from evaluation import BLOCK, DRAWS, SEED, ceiling
from forecast import FarmMean, split, evaluate, inputs, baselines, fit_model

LIMITS = (.2, .5)
WEEK = pd.Timedelta(weeks=1)
# Fixed comparisons against the prior specification. Vary one parameter at a time.
GRID = {'reference': (64, 7, 2, 1.), 'shallow': (64, 4, 2, 1.),
        'larger_leaf': (64, 7, 8, 1.), 'subspace': (64, 7, 2, .6),
        'more_trees': (96, 7, 2, 1.)}
SETS = {'base': list(FEATURES),
        'no_temp': [x for x in FEATURES if not x.startswith('temperature')],
        'no_season': list(FEATURES[:-2]),
        'no_roll': [x for x in FEATURES if x != 'lice_mean_4w'],
        'dynamics': [*FEATURES, 'growth', 'volatility', 'thermal']}


def read_development(db):
    with closing(connect(db, read_only=True)) as con:
        frame = pd.read_sql_query("""SELECT * FROM training_farm_week
             WHERE target_week >= ? AND target_week < ? ORDER BY target_week, locality_no""",
             con, params=(FIRST.isoformat(), TEST_START.isoformat()), parse_dates=['target_week'])
    cohort = set(map(int,(ROOT/'config/cohort.txt').read_text().split()))
    if len(cohort)!=40 or set(frame.locality_no)!=cohort or frame.duplicated(['locality_no','target_week']).any():
        raise ValueError('Unexpected cohort or repeated unit')
    check_window(frame)
    return frame


def check_window(frame):
    if frame.empty or frame.target_week.isna().any() or not frame.target_week.between(
            pd.Timestamp(FIRST), pd.Timestamp(TEST_START)-WEEK).all():
        raise ValueError('Development requires ISO 2022 through 2025 only')


def transform(X, group):
    data = X[list(FEATURES)].copy()
    if group=='dynamics':
        data['growth'] = data.lice_lag_2-data.lice_lag_3
        data['volatility'] = data[list(FEATURES[:3])].std(axis=1)
        data['thermal'] = data.lice_lag_2*data.temperature_lag_2
    return data[SETS[group]]


def parameters(key):
    trees, depth, leaf, subset = GRID[key]
    return dict(n_estimators=trees,max_depth=depth,min_samples_leaf=leaf,
                max_features=subset,random_state=SEED,n_jobs=1)


def forest(train, key, group):
    check_window(train)
    model = make_pipeline(FunctionTransformer(transform,kw_args={'group':group}),
                          SimpleImputer(keep_empty_features=True,add_indicator=True),
                          RandomForestRegressor(**parameters(key)))
    return model.fit(train[list(FEATURES)],train.target_lice)


def predict(model, rows):
    check_window(rows)
    return model.predict(rows[list(FEATURES)])


def tune(train, origin):
    check_window(train)
    windows = []
    end = origin-WEEK
    for width in (12,8,4):
        start = end-width*WEEK
        a,b = split(train,start,start+4*WEEK)
        if a.target_week.max()>b.target_week.min()-2*WEEK or b.target_week.max()>origin-2*WEEK:
            raise ValueError('Unsafe validation window')
        windows.append((a,b))

    def loss(key,group):
        return float(np.mean([np.abs(b.target_lice.to_numpy()-predict(forest(a,key,group),b)).mean()
                              for a,b in windows]))
    ablation = {group:loss('reference',group) for group in SETS}
    group = min(ablation,key=ablation.get)
    grid = {key:ablation[group] if key=='reference' else loss(key,group) for key in GRID}
    key = min(grid,key=grid.get)
    return dict(group=group,key=key,parameters=parameters(key),ablation=ablation,grid=grid,
                inner=[[str(a.target_week.max().date()),str(b.target_week.min().date()),
                        str(b.target_week.max().date())] for a,b in windows])


def ratio(n,d):
    return float(n/d) if d else None


def alarms(y,score,limit):
    actual = y>=limit
    decision = score>=limit
    tp,fp,tn,fn = [int(x.sum()) for x in (decision & actual,decision & ~actual,
                                         ~decision & ~actual,~decision & actual)]
    return dict(tp=tp,fp=fp,tn=tn,fn=fn,precision=ratio(tp,tp+fp),recall=ratio(tp,tp+fn),
                f1=ratio(2*tp,2*tp+fp+fn),f2=ratio(5*tp,5*tp+fp+4*fn),
                fpr=ratio(fp,fp+tn),alert_rate=float(decision.mean()),
                ap=float(average_precision_score(actual,score)) if actual.any() else None)


def statistics(y,predictions):
    actual = np.asarray(y)
    scores = {}
    for k,pred in predictions.items():
        error = actual-pred
        scores[k] = dict(mae=float(np.abs(error).mean()),rmse=float(np.sqrt(np.mean(error**2))),
                         alarms={str(t):alarms(actual,pred,t) for t in LIMITS})
    for score in scores.values():
        score['relative_gain']=1-score['mae']/scores['persistence']['mae']
    return scores


def episodes(frame,history,predictions):
    previous = history.set_index(['locality_no','target_week']).target_lice.to_dict()
    out = {}
    for t in LIMITS:
        f=frame.loc[frame.target_lice>=t].sort_values(['locality_no','target_week'])
        prev=np.array([previous.get((farm,day-WEEK),np.nan)
                       for farm,day in zip(f.locality_no,f.target_week)])
        runs=f.groupby('locality_no').target_week.diff().ne(WEEK).cumsum()
        start=prev<t
        jumps=(f.target_lice-f.lice_lag_2)>=.2
        tests={}
        for k,pred in predictions.items():
            hits=pd.Series(pred[f.index]>=t,index=f.index)
            false_alarm=(pred>=t)&(frame.target_lice<t)
            tests[k]=dict(hit_runs=int(hits.groupby(runs).max().sum()),
                          missed_starts=int((start & ~hits).sum()),
                          missed_jumps=int((jumps & ~hits).sum()),
                          fp_missing=int((false_alarm & frame.lice_lag_2.isna()).sum()))
        out[str(t)] = dict(positive=len(f),farms=f.locality_no.nunique(),base_rate=len(f)/len(frame),
             runs=int(runs.max()),multiweek=int((runs.value_counts()>1).sum()),
             starts=int(start.sum()),unknown=int(np.isnan(prev).sum()),jumps=int(jumps.sum()),
             continuing=int((prev>=t).sum()),details=tests)
    return out


def paired(frame,predictions):
    idx=((frame.target_week-frame.target_week.min()).dt.days//7).to_numpy()
    n=int(idx.max())+1
    starts=np.random.default_rng(SEED).integers(0,n-BLOCK+1,(DRAWS,(n+BLOCK-1)//BLOCK))
    sample=(starts[:,:,None]+np.arange(BLOCK)).reshape(DRAWS,-1)[:,:n]
    weights=np.zeros((DRAWS,n))
    np.add.at(weights,(np.arange(DRAWS)[:,None],sample),1)
    def total(x):
        return weights @ np.bincount(idx,weights=np.asarray(x,float),minlength=n)
    y=frame.target_lice.to_numpy()
    sizes=total(np.ones(len(y)))
    estimates={'mae':{k:total(np.abs(v-y))/sizes for k,v in predictions.items()}}
    for t in LIMITS:
        events=total(y>=t)
        estimates[str(t)]={}
        for k,v in predictions.items():
            tp=total((v>=t)&(y>=t))
            fp=total((v>=t)&(y<t))
            fn=events-tp
            estimates[str(t)][k]=np.divide(5*tp,5*tp+fp+4*fn,where=events>0,
                                            out=np.full(DRAWS,np.nan))
    result={}
    for metric,draws in estimates.items():
        result[metric]={}
        for a,b in [('ridge','persistence'),('forest','persistence'),('forest','ridge')]:
            diff=draws[a]-draws[b]
            ok=diff[np.isfinite(diff)]
            result[metric][a+'-'+b]=dict(ci95=np.percentile(ok,[2.5,97.5]).tolist() if len(ok) else None,
                                         valid=len(ok),skipped=DRAWS-len(ok))
    return dict(seed=SEED,draws=DRAWS,block=BLOCK,unit='moving weeks across all farms',results=result)


def fingerprint(values):
    return hashlib.sha256(np.asarray(values,dtype='<f8').tobytes()).hexdigest()


def compare(db,run_id,clock):
    data=read_development(db)
    folds={}
    parts=[]
    for year in (2023,2024,2025):
        origin=pd.Timestamp(date.fromisocalendar(year,1,1))
        fit,test=split(data,origin,pd.Timestamp(date.fromisocalendar(year+1,1,1)))
        model,values,ridge=evaluate(fit,test,origin)
        choice=tune(fit,origin)
        rf=forest(fit,choice['key'],choice['group'])
        fitted=baselines(FarmMean().fit(inputs(fit),fit.target_lice),inputs(fit))
        fitted['ridge']=model.predict(inputs(fit))
        for frame,preds in [(fit,fitted),(test,values)]:
            preds['historical']=np.full(len(frame),fit.target_lice.mean())
            preds['forest']=predict(rf,frame)
        tail=fit[fit.target_lice<=fit.target_lice.quantile(.99)]
        trim=fit_model(tail,ridge['alpha'])['forecast'].adjustment_['ridge'].coef_
        folds[str(year)]=dict(n_fit=len(fit),n_eval=len(test),fit_end=ridge['fit_end'],
            choice=choice,alpha=ridge['alpha'],guard=ridge['guard_count'],coefficients=ridge['coefficients'],
            trimmed_change=float(np.linalg.norm(trim-ridge['coefficients'])),ceiling=ceiling(fit),
            training=statistics(fit.target_lice,fitted),evaluation=statistics(test.target_lice,values))
        parts.append(test.assign(**values))
    held=pd.concat(parts,ignore_index=True)
    predictions={k:held[k].to_numpy() for k in values}
    # The separate refit uses all released development labels. It has no test score.
    choice=tune(data,pd.Timestamp(TEST_START)+WEEK)
    saved=forest(data,choice['key'],choice['group'])
    return saved,dict(target='Valid M6 average adult female lice per fish',
        unit='One locality and ISO target week',prediction_time='T-1 Wednesday 12 UTC, latest T-2',
        built_from_run_id=run_id,run_time=clock.isoformat(),training_window=[str(FIRST),str(data.target_week.max().date())],
        test_window=None,development_window=[str(held.target_week.min().date()),str(held.target_week.max().date())],
        evaluation_status='Supplementary annual development only. No forest test score.',
        model='Random Forest Regressor',features=SETS[choice['group']],input_columns=list(FEATURES),
        candidate_groups=SETS,settings=choice,settings_chosen_by='Three past four-week MAE blocks. Select feature group then forest complexity.',
        candidates={k:parameters(k) for k in GRID},random_seed=SEED,
        baselines=['historical','farm_mean','persistence'],metrics=statistics(held.target_lice,predictions),
        annual=folds,uncertainty=paired(held,predictions),events=episodes(held,data,predictions),
        guard='Ridge range fallback only. Forest imputes from training and has no extrapolation guard.',
        known_limits=['Archive revisions','Sparse positive runs','Selective cohort','No independent forest test'],
        rows=len(data),evaluated=len(held),farms=data.locality_no.nunique(),
        replay_sha256=fingerprint(predict(saved,data)))
