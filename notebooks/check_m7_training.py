"""Exercise training checks on a private backup. Never modify the input DB."""
import argparse
import hashlib
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'src'))
from build_training import build
from db import connect
from pipeline_runtime import run_clock


def digest(con):
    rows = con.execute('SELECT * FROM training_farm_week ORDER BY locality_no,target_week')
    return hashlib.sha256(json.dumps(rows.fetchall()).encode()).hexdigest()


def check(source, db, stamp):
    clock = run_clock(stamp)
    original = connect(source, read_only=True)
    con = connect(db, create=True)
    try:
        original.backup(con)
        build(db, clock)
        first = digest(con)
        build(db, clock)
        assert first == digest(con)
        read = Path.read_text

        def broken(path, *args, **kwargs):
            if path.name == 'build_training.sql':
                return 'INSERT INTO missing_training_fixture DEFAULT VALUES'
            return read(path, *args, **kwargs)

        with patch.object(Path, 'read_text', broken):
            try:
                build(db, clock)
            except sqlite3.OperationalError as exc:
                assert 'missing_training_fixture' in str(exc)
            else:
                raise AssertionError('Expected insert failure')
        assert first == digest(con)
        print('PASS repeated build and rollback', first)
        drills = [
            ('training_clock', "UPDATE training_farm_week SET feature_week=date(target_week,'-7 days') WHERE rowid=1"),
            ('training_features', 'UPDATE training_farm_week SET lice_lag_2=99999 WHERE rowid=1'),
            ('training_targets', 'DELETE FROM training_farm_week WHERE rowid=1'),
            ('training_unique', """ALTER TABLE training_farm_week RENAME TO saved;
                 CREATE TABLE training_farm_week AS SELECT * FROM saved;
                 INSERT INTO training_farm_week SELECT * FROM saved WHERE rowid=1;""")]
        for name, sql in [('', ''), *drills]:
            if sql:
                con.executescript(sql)
            result = subprocess.run([sys.executable, 'src/validate.py', '--db', str(db),
                                     '--run-time', stamp], cwd=ROOT, capture_output=True, text=True)
            stops = [line for line in result.stdout.splitlines() if line.startswith('STOP ')]
            assert result.returncode == int(bool(name)), (result.stderr, stops)
            expected = [name] if name else []
            if name == 'training_unique':
                # CREATE TABLE AS removes both STRICT and the primary key.
                expected.insert(0, 'strict_schema')
            assert [line.split()[1] for line in stops] == expected, stops
            print(*stops or ['PASS unmodified database'], 'exit_code=', result.returncode)
            if sql:
                build(db, clock)
        result = subprocess.run([sys.executable,'src/validate.py','--db',str(db),'--run-time',stamp],
                                cwd=ROOT,capture_output=True,text=True)
        assert result.returncode==0 and first==digest(con)
        print('PASS restored training table exit_code=',result.returncode)
    finally:
        original.close()
        con.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db', type=Path, required=True)
    parser.add_argument('--run-time', required=True)
    args = parser.parse_args()
    (ROOT/'tmp/m7').mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=ROOT/'tmp/m7') as folder:
        check(args.db, Path(folder)/'drill.db', args.run_time)
