"""Fit the fixed M7 protocol and publish the model and its evaluation card."""
import argparse
from contextlib import closing
from datetime import timedelta
import hashlib
import json
import os
import runpy
import shutil
from tempfile import TemporaryDirectory
from pathlib import Path

import joblib
import pandas as pd
import sklearn
from threadpoolctl import threadpool_limits

from build_training import FIRST, TEST_START, LAST, FEATURES, training_summary
from db import connect, ROOT
from development import compare, statistics, fingerprint
from evaluation import development, ceiling, intervals
from forecast import evaluate, split, inputs, baselines, FarmMean
from pipeline_runtime import run_clock
from run_contract import STEPS


def train(db, clock, run_id, log_path):
    with closing(connect(log_path, read_only=True)) as log:
        rows = log.execute('SELECT step,exit_code FROM pipeline_run WHERE run_id=? ORDER BY rowid',
                           (run_id,)).fetchall()
    if rows not in [[(s, 0) for s in path] for path in (STEPS[:-1], STEPS[1:-1])]:
        raise ValueError('Expected validated training table in this run')
    with closing(connect(db, read_only=True)) as con:
        summary = training_summary(con)
        frame = pd.read_sql_query('SELECT * FROM training_farm_week ORDER BY target_week,locality_no',
                                  con, parse_dates=['target_week'])
    if summary['last'] != LAST.isoformat():
        raise ValueError('Missing final evaluation week')
    fit, test = split(frame, TEST_START, LAST+timedelta(weeks=1))
    dev = frame[frame.target_week < pd.Timestamp(TEST_START)]
    origins, pooled, best = development(dev)
    limit = ceiling(fit)
    model, predictions, final = evaluate(fit, test, TEST_START)
    interval, alarms = intervals(test, predictions, best)
    archive = json.loads((ROOT/'models/original/lice_forecast.json').read_text())
    return model, dict(
        original_run_id=archive['built_from_run_id'],original_time=archive['run_time'],
        evaluation_status='Historical fixed Ridge reproduction. The 2026 scores were previously reviewed.',
        random_seed=interval['seed'],replay_sha256=fingerprint(predictions['ridge']),
        training_statistics=statistics(fit.target_lice,dict(
            baselines(FarmMean().fit(inputs(fit),fit.target_lice),inputs(fit)),ridge=model.predict(inputs(fit)))),
        test_statistics=statistics(test.target_lice,predictions),
        target='Observed M6 valid_lice adult female lice/fish in target week T, including zeros',
        unit='cohort locality and target ISO Monday', cohort_size=40,
        prediction_time='Wednesday 12:00 UTC in T-1 for the next ISO week using T-2 and older',
        built_from_run_id=run_id, run_time=clock.isoformat(), table=summary,
        training_window=[FIRST.isoformat(), final['fit_end']],
        test_window=[TEST_START.isoformat(), LAST.isoformat()],
        features=list(FEATURES), derived_features=['missing_'+f for f in FEATURES],
        calendar=dict(first_iso_year=2022, test_iso_year=2026, test_last_week=48,
                      season_period=52, report_lag=2, rolling_weeks=4, inner_weeks=12),
        drill=dict(clean_exit=0, corrupted_exit=1, wrong_source_weeks=1),
        model='Farm-level offset + median imputation, missing indicators, StandardScaler and Ridge',
        settings=dict(alpha=final['alpha'], solver='svd', lower_bound=0, sklearn=sklearn.__version__),
        settings_chosen_by='Minimum mean MAE over three expanding four-week inner validation blocks in the last 12 due weeks of each fit. One label week embargo.',
        baselines=dict(farm_mean='Fit-only farm mean, pooled fallback for unseen farms',
                       persistence='Lice at T-2, farm baseline on missing'),
        metric='MAE in adult female lice per fish', metrics=final['scores'],
        guard=dict(rule='Any observed feature outside fit min/max returns the farm baseline',
                   count=final['guard_count']),
        development=origins, pooled_development_mae=pooled, final=final, ceiling=limit,
        uncertainty=interval, alarms=alarms,
        known_limits=['Latest revisions can differ from first publication.',
                      'Fixed analytical alarms do not imply a legal violation.',
                      'The cohort is selective and rare spells limit recall estimates.'])


def publish(directory, pairs):
    """Prepare both estimators, cards and offline reports before replacing files."""
    directory.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=directory) as tmp:
        staged = {}
        for name, fitted, record in pairs:
            binary = Path(tmp)/(name+'.joblib')
            card_path = Path(tmp)/(name+'.json')
            joblib.dump(fitted, binary, compress=3)
            record['model_sha256'] = hashlib.sha256(binary.read_bytes()).hexdigest()
            card_path.write_text(json.dumps(record, indent=2, allow_nan=False)+'\n', encoding='utf8')
            staged[directory/binary.name] = binary
            staged[directory/card_path.name] = card_path

        if directory.resolve() == (ROOT/'models').resolve():
            render = runpy.run_path(str(ROOT/'notebooks/m7_tables.py'))['render']
            cards = [json.loads(staged[directory/(name+'.json')].read_text(encoding='utf8'))
                     for name, _, _ in pairs]
            for target, body in render(*cards).items():
                draft = Path(tmp)/target.name
                draft.write_text(body, encoding='utf8')
                staged[target] = draft

        backups = {}
        for target in staged:
            if target.exists():
                backups[target] = Path(tmp)/('previous-'+target.name)
                shutil.copy2(target, backups[target])
        published = []
        try:
            for target, draft in staged.items():
                draft.replace(target)
                published.append(target)
        except OSError:
            for target in reversed(published):
                if target in backups:
                    backups[target].replace(target)
                else:
                    target.unlink()
            raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db', required=True, type=Path)
    parser.add_argument('--run-time', required=True)
    args = parser.parse_args()
    run_id = os.environ['PIPELINE_RUN_ID']
    directory = Path(os.environ['PIPELINE_MODEL_DIR'])
    clock = run_clock(args.run_time)
    with threadpool_limits(limits=1):
        model, card = train(args.db, clock, run_id, os.environ['PIPELINE_LOG_DB'])
        supplementary, dev = compare(args.db, run_id, clock)
    publish(directory, [('lice_forecast', model, card),
                        ('lice_development', supplementary, dev)])
    print('Ridge replay',run_id,card['metrics'])
    print('Development only',run_id,dev['metrics']['forest']['mae'])


if __name__ == '__main__':
    main()
