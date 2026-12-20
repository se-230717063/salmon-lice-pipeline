"""Verify deterministic rebuild, rollback after DROP, and M5/M6 step contracts."""
import argparse
import hashlib
import json
from pathlib import Path
import sqlite3
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'src'))
from build_serving import build
from db import connect
from pipeline_runtime import run_clock
from run_contract import completed_steps, M5_STEPS, M6_STEPS as STEPS


def digest(path):
    con = connect(path,read_only=True)
    try:
        rows = con.execute('SELECT * FROM serving_farm_week ORDER BY locality_no,iso_year,iso_week')
        return hashlib.sha256(json.dumps(rows.fetchall()).encode()).hexdigest()
    finally:
        con.close()


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('db',type=Path)
    parser.add_argument('--run-time',required=True)
    args = parser.parse_args()
    if not args.db.resolve().is_relative_to((ROOT/'tmp').resolve()):
        parser.error('Use a disposable database under tmp/')
    clock = run_clock(args.run_time)
    build(args.db,clock)
    first = digest(args.db)
    build(args.db,clock)
    assert digest(args.db)==first
    read = Path.read_text
    def fail_insert(path,*args,**kwargs):
        if path.name=='build_serving.sql':
            return 'INSERT INTO missing_test_table DEFAULT VALUES'
        return read(path,*args,**kwargs)
    with patch.object(Path,'read_text',fail_insert):
        try:
            build(args.db,clock)
        except sqlite3.OperationalError as exc:
            assert 'missing_test_table' in str(exc)
        else:
            raise AssertionError('Injected failure did not occur')
    assert digest(args.db)==first
    for declared,rebuild in [(M5_STEPS,False),(STEPS,False),(STEPS[1:],True)]:
        rows = [(step,0,json.dumps({'expected_steps':declared})) for step in declared]
        assert completed_steps(rows,rebuild=rebuild)
        assert not completed_steps(rows[:-1],rebuild=rebuild)
    print('PASS identical builds, transactional rollback, complete and incomplete run contracts',first)
