"""Check historical step contracts and the M7 runner interface in disposable logs."""
import argparse
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'src'))
import run_pipeline as runner
from db import connect
from monitor import check_runs
from pipeline_evidence import run_summary
from pipeline_runtime import run_clock
from run_contract import ONLINE, OFFLINE, completed_steps


def contracts():
    for offline, versions in [(False, ONLINE), (True, OFFLINE)]:
        for steps in versions:
            detail = json.dumps({'expected_steps': steps})
            rows = [(s, 0, detail) for s in steps]
            assert completed_steps(rows, rebuild=offline)
            assert not completed_steps(rows, rebuild=not offline)
            for broken in (rows[:-1], rows[::-1], rows+rows[:1],
                           [(steps[0], 1, detail), *rows[1:]],
                           [(steps[0], 0, 'invalid'), *rows[1:]]):
                assert not completed_steps(broken, rebuild=offline)
    print('PASS six contracts, rejected incomplete, reordered, duplicate and failed steps')


def exercise(folder, raw, stamp, kind):
    offline = kind == 'rebuild'
    folder.mkdir()
    log = folder/'fixture.db'
    args = argparse.Namespace(run_time=stamp, kind=kind, skip_ingest=offline,
                              drill_fail_step=None, drill_hang_step=None, timeout=600,
                              db=folder/'sample.db', raw_dir=raw or folder/'raw',
                              log_db=log, lock=folder/'test.lock')
    real_step = runner.run_step
    calls = []

    def step(command, **kwargs):
        env = kwargs['environment']
        calls.append((command[1], env['PIPELINE_RUN_ID']))
        assert env['RUN_ID'] == env['PIPELINE_RUN_ID']
        assert env['PIPELINE_RUN_KIND'] == kind
        assert Path(env['PIPELINE_MODEL_DIR']) == folder/('models' if offline else 'output/live_models')
        if offline and raw and command[1] != 'src/train_model.py':
            with patch.object(runner, 'ROOT', ROOT):
                return real_step(command, **kwargs)
        kwargs['output'].write_text('Fixture step only', encoding='utf-8')
        return 23 if raw and offline else 0

    with patch.object(runner, 'ROOT', folder), patch.object(runner, 'run_step', step):
        with redirect_stdout(io.StringIO()) as output:
            code = runner.run_pipeline(args)
    assert not args.lock.exists()
    assert code == (23 if offline and raw else 0), output.getvalue()[-1000:]
    con = connect(log, read_only=True)
    try:
        rows = con.execute('SELECT step,run_id FROM pipeline_run ORDER BY rowid').fetchall()
        assert rows == calls
        assert [s for s, _ in rows] == list(runner.STEPS[1:] if offline else runner.STEPS)
    finally:
        con.close()
    summary = run_summary(log)
    assert summary['runs'][0]['complete'] == (code == 0)
    assert summary['scheduled_successes'] == int(kind == 'scheduled')
    assert (check_runs(log, run_clock(stamp))[0]['status'] == 'PASS') == (kind == 'scheduled')
    print('PASS', kind, 'fixture interface, steps:', len(calls), 'exit:', code)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--raw-dir', type=Path, help='Exercise real rebuild through validation, then inject model failure')
    parser.add_argument('--run-time', default='2026-12-20T00:00:00Z')
    args = parser.parse_args()
    contracts()
    base = ROOT/'tmp/m7'
    base.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=base) as folder:
        for kind in ('scheduled', 'manual', 'rebuild'):
            exercise(Path(folder)/kind, None, args.run_time, kind)
        if args.raw_dir:
            exercise(Path(folder)/'real_rebuild', args.raw_dir, args.run_time, 'rebuild')
