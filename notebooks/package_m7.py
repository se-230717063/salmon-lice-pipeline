"""Package a verified M7 rebuild with its frozen raw inputs and run log."""
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import subprocess
import zipfile

from check_m7_model import check, ROOT, DB_PATH, LOG_PATH, connect, threadpool_limits
from package_m6 import backup
from m7_tables import check as check_tables
from run_pipeline import LOCK_PATH

OUT = ROOT/'output/m7_submission'
URL = 'https://github.com/se-230717063/salmon-lice-pipeline'


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def collect():
    OUT.mkdir(parents=True, exist_ok=True)
    for source in (DB_PATH, LOG_PATH):
        backup(source, OUT/source.name)
    with threadpool_limits(limits=1):
        card = check(OUT/DB_PATH.name, OUT/LOG_PATH.name, ROOT/'models')
    check_tables(card, (ROOT/'docs/model_report.md').read_text(encoding='utf8'))
    run_id = card['built_from_run_id']
    with closing(connect(OUT/LOG_PATH.name, read_only=True)) as log:
        detail, = log.execute("SELECT detail FROM pipeline_run WHERE run_id=? AND step='src/load.py'",
                              (run_id,)).fetchone()
        last, stamp = log.execute('SELECT run_id,finished_at FROM pipeline_run ORDER BY rowid DESC LIMIT 1').fetchone()
    command = json.loads(detail)['command']
    raw = Path(command[command.index('--raw-dir')+1])
    files = sorted(raw.glob('*/*.json'))
    if not files:
        raise ValueError('Missing raw archive')
    with zipfile.ZipFile(OUT/'raw_data.zip', 'w', zipfile.ZIP_DEFLATED) as z:
        for f in files:
            z.write(f, Path('raw')/f.relative_to(raw))
    with zipfile.ZipFile(OUT/'raw_data.zip') as z:
        if z.testzip() or len(z.namelist()) != len(files):
            raise ValueError('Invalid raw archive')
    (OUT/'repository_url.txt').write_text(URL+'\n')
    names = ['repository_url.txt', DB_PATH.name, LOG_PATH.name, 'raw_data.zip']
    commit = None
    if (ROOT/'.git').exists() and not subprocess.check_output(['git','status','--porcelain'],cwd=ROOT):
        commit = subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
    manifest = dict(source_commit=commit,
                    development_card_sha256=sha(ROOT/'models/lice_development.json'), data_build_run_id=run_id, run_time=card['run_time'],
                    last_run_id=last, log_through_utc=stamp, raw_files=len(files),
                    card_sha256=sha(ROOT/'models/lice_forecast.json'),
                    sha256={n: sha(OUT/n) for n in names})
    (OUT/'manifest.json').write_text(json.dumps(manifest, indent=2)+'\n')
    staging = OUT.with_suffix('.part')
    with zipfile.ZipFile(staging, 'w', zipfile.ZIP_DEFLATED) as z:
        for n in names+['manifest.json']:
            z.write(OUT/n, 'm7_submission/'+n)
    with zipfile.ZipFile(staging) as z:
        if z.testzip() or any(hashlib.sha256(z.read('m7_submission/'+n)).hexdigest()!=h
                              for n,h in manifest['sha256'].items()):
            raise ValueError('Submission integrity check failed')
    staging.replace(OUT.with_suffix('.zip'))
    print('PASS', commit, run_id, len(files), 'raw files')


if __name__ == '__main__':
    os.close(os.open(LOCK_PATH, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
    try:
        collect()
    finally:
        LOCK_PATH.unlink()
