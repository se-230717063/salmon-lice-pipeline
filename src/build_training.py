"""Materialize the fixed M7 evaluation cohort from the M6 weekly calendar."""
import argparse
from datetime import date
import math
from pathlib import Path

from db import DB_PATH, ROOT, connect
from pipeline_runtime import run_clock
from reporting_calendar import latest_due_monday

FIRST = date.fromisocalendar(2022, 1, 1)
TEST_START = date.fromisocalendar(2026, 1, 1)
LAST = date.fromisocalendar(2026, 48, 1)
FEATURES = ('lice_lag_2', 'lice_lag_3', 'lice_lag_4',
            'temperature_lag_2', 'temperature_lag_3', 'temperature_lag_4',
            'lice_mean_4w', 'week_sin', 'week_cos')


def training_summary(con):
    """Counts for the report and JSON card. No fitting or forecast scores."""
    first, last, rows, missing_lag, empty_window = con.execute("""
        SELECT MIN(target_week), MAX(target_week), COUNT(*),
               SUM(lice_lag_2 IS NULL), SUM(lice_mean_4w IS NULL)
        FROM training_farm_week""").fetchone()
    events = []
    for cutoff in (0.2, 0.5):
        for period, n, positives, starts, uncertain in con.execute("""
            SELECT CASE WHEN s.target_week < :split THEN 'development' ELSE 'test' END AS period,
                   COUNT(*), SUM(s.target_lice >= :threshold),
                   SUM(s.target_lice >= :threshold AND p.target_lice < :threshold),
                   SUM(s.target_lice >= :threshold AND p.target_lice IS NULL)
            FROM training_farm_week s
            LEFT JOIN training_farm_week p ON p.locality_no = s.locality_no
                AND p.target_week = date(s.target_week, '-7 days')
            GROUP BY period ORDER BY period""",
                {'threshold': cutoff, 'split': TEST_START.isoformat()}):
            events.append(dict(period=period, threshold=cutoff, rows=n, positives=positives,
                               starts=starts or 0, uncertain_starts=uncertain))
    return dict(first=first, last=last, rows=rows, missing_lag_2=missing_lag,
                empty_window=empty_window, events=events)


def build(db_path, clock):
    end = min(LAST, latest_due_monday(clock))
    con = connect(db_path)
    try:
        con.create_function('season_sin', 1, lambda w: math.sin(math.tau*(w-1)/52))
        con.create_function('season_cos', 1, lambda w: math.cos(math.tau*(w-1)/52))
        with con:
            con.execute('BEGIN IMMEDIATE')
            con.execute('DROP TABLE IF EXISTS training_farm_week')
            con.execute((ROOT/'sql/training_schema.sql').read_text(encoding='utf-8'))
            con.execute((ROOT/'sql/build_training.sql').read_text(encoding='utf-8'),
                        {'first': FIRST.isoformat(), 'last': end.isoformat()})
            count = con.execute('SELECT COUNT(*) FROM training_farm_week').fetchone()[0]
            if not count:
                raise ValueError('No valid training targets in the evaluation window')
        return count
    finally:
        con.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db', type=Path, default=DB_PATH)
    parser.add_argument('--run-time')
    args = parser.parse_args()
    print('Training farm-weeks:', build(args.db, run_clock(args.run_time)))
