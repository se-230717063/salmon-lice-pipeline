"""Rebuild the cohort farm-week table atomically from cleaned measurements."""
import argparse
from datetime import date, timedelta
import json
from pathlib import Path

from db import DB_PATH, ROOT, connect
from pipeline_runtime import run_clock
from reporting_calendar import latest_due_monday


def build(db_path, clock):
    end = latest_due_monday(clock)
    monday = date.fromisocalendar(2022, 1, 1)
    calendar = []
    while monday <= end:
        year, week, _ = monday.isocalendar()
        year_weeks = date(year, 12, 28).isocalendar().week
        calendar.append([year, week, monday.isoformat(), year_weeks,
                         int(date.fromisocalendar(year, year_weeks, 1) <= end)])
        monday += timedelta(weeks=1)
    cohort = [int(n) for n in (ROOT/'config/cohort.txt').read_text().split()]
    con = connect(db_path)
    try:
        with con:
            con.execute('BEGIN IMMEDIATE')
            con.execute('DROP TABLE IF EXISTS serving_farm_week')
            con.execute((ROOT/'sql/serving_schema.sql').read_text(encoding='utf-8'))
            con.execute((ROOT/'sql/build_serving.sql').read_text(encoding='utf-8'),
                        {'calendar': json.dumps(calendar), 'cohort': json.dumps(cohort)})
        return con.execute('SELECT count(*) FROM serving_farm_week').fetchone()[0]
    finally:
        con.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db', type=Path, default=DB_PATH)
    parser.add_argument('--run-time')
    args = parser.parse_args()
    print('Serving farm-weeks:', build(args.db, run_clock(args.run_time)))
