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
    return card


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db', type=Path, default=DB_PATH)
    parser.add_argument('--log-db', type=Path, default=LOG_PATH)
    args = parser.parse_args()
    with threadpool_limits(limits=1):
        check(args.db, args.log_db, ROOT/'models')
