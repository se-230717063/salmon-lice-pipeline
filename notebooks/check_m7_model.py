"""Replay the fixed evaluation without fitting or changing any choices."""
import argparse
from contextlib import closing
import hashlib
import json
from pathlib import Path
import sys

import joblib
import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'src'))
from db import DB_PATH, connect
from build_training import TEST_START, LAST, training_summary
from forecast import split, inputs, FarmMean, baselines, mae
from evaluation import intervals
from run_pipeline import LOG_PATH
from run_contract import completed_steps, STEPS


def check(db, log, directory):
    card = json.loads((directory/'lice_forecast.json').read_text())
    model = directory/'lice_forecast.joblib'
    assert hashlib.sha256(model.read_bytes()).hexdigest() == card['model_sha256']
    with closing(connect(log, read_only=True)) as con:
        rows = con.execute('SELECT step,exit_code,detail FROM pipeline_run WHERE run_id=? ORDER BY rowid',
                           (card['built_from_run_id'],)).fetchall()
    assert completed_steps(rows, rebuild=True) and tuple(s for s,_,_ in rows)==STEPS[1:]
    with closing(connect(db, read_only=True)) as con:
        assert training_summary(con)==card['table']
        data = pd.read_sql_query('SELECT * FROM training_farm_week ORDER BY target_week,locality_no',
                                 con, parse_dates=['target_week'])
    fit, test = split(data, TEST_START, pd.Timestamp(LAST)+pd.Timedelta(weeks=1))
    assert fit.target_week.max() < pd.Timestamp(TEST_START)-pd.Timedelta(weeks=1)
    level = FarmMean().fit(inputs(fit), fit.target_lice)
    saved = joblib.load(model)
    estimator = saved['forecast']
    np.testing.assert_allclose(level.levels_, estimator.levels_)
    X = inputs(test)
    forecasts = baselines(level, X)
    forecasts['ridge'] = saved.predict(X)
    assert {k: round(mae(test.target_lice, v), 8) for k,v in forecasts.items()} == card['metrics']
    assert intervals(test, forecasts, card['uncertainty']['baseline']) == (card['uncertainty'], card['alarms'])
    unknown = X.iloc[:1].copy()
    unknown['locality_no'] = -1
    unknown['lice_lag_2'] = estimator.high_['lice_lag_2'] + 1
    np.testing.assert_allclose(saved.predict(unknown), [fit.target_lice.mean()])
    print('PASS logged rebuild, table, fitted means, model replay, intervals and guard')
    from development import read_development, predict, fingerprint, statistics, alarms
    assert fingerprint(forecasts['ridge'])==card['replay_sha256']
    assert statistics(test.target_lice,forecasts)==card['test_statistics']
    original = json.loads((directory/'original/lice_forecast.json').read_text())
    assert card['original_run_id']==original['built_from_run_id']
    assert card['built_from_run_id']!=card['original_run_id']
    for key in original:
        if key not in ('built_from_run_id','run_time','model_sha256'):
            assert card[key]==original[key], 'Archive mismatch in '+key
    archived=directory/'original/lice_forecast.joblib'
    assert hashlib.sha256(archived.read_bytes()).hexdigest()==original['model_sha256']
    np.testing.assert_array_equal(joblib.load(archived).predict(X),forecasts['ridge'])
    dev=json.loads((directory/'lice_development.json').read_text())
    path=directory/'lice_development.joblib'
    assert hashlib.sha256(path.read_bytes()).hexdigest()==dev['model_sha256']
    assert dev['built_from_run_id']==card['built_from_run_id'] and dev['test_window'] is None
    train=read_development(db)
    assert len(train)==dev['rows'] and train.target_week.max()<pd.Timestamp(TEST_START)
    rf=joblib.load(path)
    assert fingerprint(predict(rf,train))==dev['replay_sha256']
    assert rf[-1].random_state==dev['random_seed']
    assert set(dev['metrics'])=={'ridge','historical','farm_mean','persistence','forest'}
    assert set(dev['annual'])=={'2023','2024','2025'}
    for year,d in dev['annual'].items():
        cutoff=pd.Timestamp.fromisocalendar(int(year),1,1)-pd.Timedelta(weeks=2)
        assert pd.Timestamp(d['fit_end'])<=cutoff
        for end,first,last in d['choice']['inner']:
            assert pd.Timestamp(end)<=pd.Timestamp(first)-pd.Timedelta(weeks=2)
            assert pd.Timestamp(last)<=cutoff
        assert d['alpha']==original['development'][year]['alpha']
        assert round(d['evaluation']['ridge']['mae'],8)==original['development'][year]['scores']['ridge']
    for name in dev['metrics']:
        for result in dev['metrics'][name]['alarms'].values():
            assert sum(result[k] for k in ('tp','fp','tn','fn'))==dev['evaluated']
    sentinel=train.iloc[:1].copy()
    sentinel['target_week']=pd.Timestamp(TEST_START)
    try:
        predict(rf,sentinel)
    except ValueError:
        pass
    else:
        raise AssertionError('Date guard failed')
    assert (pd.to_datetime(train.feature_week)==train.target_week-pd.Timedelta(weeks=2)).all()
    assert (train.lice_lag_2.isna() & train.lice_lag_3.notna()).any()
    assert (pd.to_datetime(train.feature_week).dt.isocalendar().year!=train.target_week.dt.isocalendar().year).any()
    known=alarms(np.array([.5,.6,0.,.1]),np.array([.5,.2,.1,.7]),.5)
    assert known['tp']==known['fp']==known['tn']==known['fn']==1 and known['f2']==.5
    print('PASS saved pipelines, historical archive, embargo, ISO dates, gaps, fixed thresholds and forest isolation')
    return card


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db', type=Path, default=DB_PATH)
    parser.add_argument('--log-db', type=Path, default=LOG_PATH)
    args = parser.parse_args()
    with threadpool_limits(limits=1):
        check(args.db, args.log_db, ROOT/'models')
