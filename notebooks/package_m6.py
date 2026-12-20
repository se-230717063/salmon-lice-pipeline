"""Snapshot the built M6 database, its run log and matching raw archive for DYS."""
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from db import DB_PATH, connect
from run_contract import M6_STEPS as STEPS, completed_steps
from run_pipeline import LOCK_PATH, LOG_PATH


def backup(source, destination):
    source_db = connect(source, read_only=True)
    target_db = sqlite3.connect(destination)
    try:
        source_db.backup(target_db)
        if target_db.execute('PRAGMA integrity_check').fetchone() != ('ok',):
            raise ValueError('SQLite integrity check failed for '+destination.name)
    finally:
        target_db.close()
        source_db.close()


def package():
    out = ROOT / 'output/m6_submission'
    out.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(LOCK_PATH, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    os.close(descriptor)
    try:
        backup(DB_PATH, out / DB_PATH.name)
        backup(LOG_PATH, out / LOG_PATH.name)
        con = connect(out / LOG_PATH.name, read_only=True)
        try:
            last = con.execute('SELECT run_id,run_kind,run_time,finished_at FROM pipeline_run ORDER BY rowid DESC LIMIT 1').fetchone()
            if last is None:
                raise ValueError('No logged runs')
            rows = con.execute('SELECT step,exit_code,detail FROM pipeline_run WHERE run_id=? ORDER BY rowid',
                               (last[0],)).fetchall()
            if not completed_steps(rows, rebuild=last[1]=='rebuild') or STEPS[-2] not in [r[0] for r in rows]:
                raise ValueError('Latest run did not complete the M6 pipeline')
        finally:
            con.close()
        with zipfile.ZipFile(out/'raw_data.zip','w',zipfile.ZIP_DEFLATED) as archive:
            for path in sorted((ROOT/'data/raw').glob('*/*.json')):
                archive.write(path,path.relative_to(ROOT/'data'))
    finally:
        LOCK_PATH.unlink()
    with zipfile.ZipFile(out/'raw_data.zip') as archive:
        if not archive.namelist() or archive.testzip() is not None:
            raise ValueError('Raw archive failed integrity check')
    (out/'repository_url.txt').write_text('https://github.com/se-230717063/salmon-lice-pipeline\n',encoding='utf-8')
    files = [DB_PATH.name, LOG_PATH.name, 'raw_data.zip', 'repository_url.txt']
    manifest = {'source_commit': subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
                'data_build_run_id':last[0], 'data_build_run_time_utc':last[2],
                'last_run_id':last[0], 'log_through_utc':last[3], 'sha256':{}}
    for name in files:
        with (out/name).open('rb') as stream:
            manifest['sha256'][name] = hashlib.file_digest(stream,'sha256').hexdigest()
    (out/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
    final = out.with_suffix('.zip')
    staging = final.with_suffix('.part')
    with zipfile.ZipFile(staging,'w',zipfile.ZIP_DEFLATED) as archive:
        for name in [*files,'manifest.json']:
            archive.write(out/name, 'm6_submission/'+name)
    with zipfile.ZipFile(staging) as archive:
        if archive.testzip() is not None:
            raise ValueError('Submission ZIP failed integrity check')
    staging.replace(final)
    print(final,manifest['source_commit'],last[0])


if __name__=='__main__':
    package()
