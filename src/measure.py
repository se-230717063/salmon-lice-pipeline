"""Read-only serving measurements. Index experiments use disposable SQLite copies."""
import argparse
from datetime import date
import json
from pathlib import Path
import sqlite3
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter

from registry_history import report_history
from build_serving import build
from db import COUNT_SQL, DB_PATH, ROOT, connect
from clean import CLEAN_SNAPSHOT_SQL
from pipeline_runtime import run_clock
from run_pipeline import LOG_PATH

QUERIES = ('m6_thresholds','m6_weekly_coverage','m6_warm_cold')
YEARS = {'start_year':2022,'end_year':2025}
INDEX = 'CREATE INDEX by_serving_week ON serving_farm_week(week_start,iso_year,valid_lice)'


def benchmark(con, sql):
    plan = [row[3] for row in con.execute('EXPLAIN QUERY PLAN '+sql, YEARS)]
    con.execute(sql,YEARS).fetchall()
    times = []
    for _ in range(5):
        start = perf_counter()
        con.execute(sql,YEARS).fetchall()
        times.append(1000*(perf_counter()-start))
    return round(median(times),3),plan


def growth(path, table, size, clock):
    log = connect(path,read_only=True)
    try:
        rows = log.execute("""SELECT run_time, detail FROM pipeline_run WHERE step='src/load.py'
            AND run_kind='scheduled' AND exit_code=0 AND run_time<=? ORDER BY run_time""",
            (clock.isoformat().replace('+00:00','Z'),))
        samples = []
        for stamp,detail in rows:
            load = json.loads(detail).get('load',{})
            if table in load.get('after',{}):
                samples.append((date.fromisoformat(stamp[:10]),load['after'][table]))
    finally:
        log.close()
    if len(samples)<2 or samples[0][0]==samples[-1][0]:
        return 'Insufficient scheduled load history for a growth estimate'
    days = (samples[-1][0]-samples[0][0]).days
    delta = samples[-1][1]-samples[0][1]
    forecast = round(99*size*days/delta) if delta>0 else 'no finite date at this rate'
    return f'{samples[0]} to {samples[-1]}, net rows/day={delta/days:.3f}, days to 100x={forecast}'


def measure(db, log, clock, scale):
    con = connect(db,read_only=True)
    try:
        tables = set(COUNT_SQL)|set(CLEAN_SNAPSHOT_SQL)|{'serving_farm_week'}
        actual = {r[0] for r in con.execute("SELECT name FROM sqlite_schema WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
        if actual-{'training_farm_week'}!=tables:
            raise ValueError('Table inventory changed: '+str(actual^tables))
        sizes = {}
        for name in sorted(tables):
            # Identifiers come exclusively from the checked project schema list.
            sizes[name] = con.execute('SELECT COUNT(*) FROM "'+name+'"').fetchone()[0]
        print('SQLite',sqlite3.sqlite_version,'file bytes',db.stat().st_size)
        print(json.dumps(sizes,sort_keys=True))
        farms = con.execute('SELECT COUNT(DISTINCT locality_no) FROM serving_farm_week').fetchone()[0]
        if farms:
            weeks = 99 * sizes['serving_farm_week'] / farms
            print(f'Fixed cohort: {farms} rows/due week, weeks to 100x={weeks:g}, years={weeks*7/365.2425:.1f}')
        largest = max(sizes,key=sizes.get)
        # Clean weekly rows retain the source grain. Use M5 source-table counts.
        source = largest.removesuffix('_clean')
        print('Largest:',[k for k,v in sizes.items() if v==sizes[largest]],'growth:',growth(log,source,sizes[largest],clock))
        queries = [(ROOT/'sql/queries'/(name+'.sql')).read_text() for name in QUERIES]
        for name,sql in zip(QUERIES,queries):
            print(name,benchmark(con,sql))
        print('M4 comparison (farms, farm-years, difference pp):',con.execute(queries[2],YEARS).fetchone())
        print('At 0.5 (primary n/hits, strict n/hits):',con.execute('''SELECT SUM(valid_lice),
            SUM(reaches_05),SUM(strict_lice),SUM(strict_lice*reaches_05) FROM serving_farm_week
            WHERE iso_year BETWEEN :start_year AND :end_year''',YEARS).fetchone())
        print('Qualified (reports, farm-years, farms):',con.execute('''SELECT SUM(n),COUNT(*),COUNT(DISTINCT locality_no)
            FROM (SELECT locality_no,iso_year,SUM(valid_lice) n FROM serving_farm_week
            WHERE qualified_year AND iso_year BETWEEN :start_year AND :end_year GROUP BY locality_no,iso_year)''',YEARS).fetchone())
        with TemporaryDirectory() as folder:
            for indexed in (False,True):
                copy = Path(folder)/('indexed.db' if indexed else 'base.db')
                scratch = sqlite3.connect(copy)
                try:
                    con.backup(scratch)
                    start = perf_counter()
                    build(copy,clock)
                    if indexed:
                        scratch.execute(INDEX)
                    scratch.commit()
                    elapsed = perf_counter()-start
                    scratch.execute('VACUUM')
                    print('Q2 index',indexed,'build ms',round(elapsed*1000,2),'compact bytes',copy.stat().st_size,
                          'query ms and plan',benchmark(scratch,queries[1]))
                    if scale and not indexed:
                        expand(scratch)
                        print('100x farm-weeks',scratch.execute('SELECT COUNT(*) FROM serving_farm_week').fetchone()[0],
                              'Q2 ms and plan',benchmark(scratch,queries[1]))
                finally:
                    scratch.close()
    finally:
        con.close()


def expand(con):
    # Generate 99 cohorts with disjoint IDs while preserving dates and value distributions.
    con.execute('CREATE TEMP TABLE seed AS SELECT * FROM serving_farm_week')
    cols = [r[1] for r in con.execute('PRAGMA table_info(serving_farm_week)')]
    assert cols[0]=='locality_no'
    select = ','.join('"'+c+'"' for c in cols[1:])
    con.executemany('INSERT INTO serving_farm_week SELECT locality_no+?, '+select+' FROM seed',
                    [(copy*1000000,) for copy in range(1,100)])
    con.commit()


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db',type=Path,default=DB_PATH)
    parser.add_argument('--log-db',type=Path,default=LOG_PATH)
    parser.add_argument('--run-time',help='Use the serving build clock for the scratch builds')
    parser.add_argument('--scale',action='store_true')
    parser.add_argument('--raw-dir',type=Path,default=ROOT/'data/raw')
    args = parser.parse_args()
    report_history(args.raw_dir/'localities')
    measure(args.db,args.log_db,run_clock(args.run_time),args.scale)
