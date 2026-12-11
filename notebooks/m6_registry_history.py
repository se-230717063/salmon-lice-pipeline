"""Report attribute changes across archived registry snapshots for the fixed cohort."""
import argparse
import json
from pathlib import Path
import sqlite3

ROOT = Path(__file__).resolve().parents[1]
FIELDS = ('name', 'municipalityNo', 'municipality', 'aquaCultureRegistryVersion')

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    args = parser.parse_args()
    cohort = set(map(int,(ROOT/'config/cohort.txt').read_text().split()))
    snapshots = sorted(args.directory.glob('*.json'))
    db = sqlite3.connect(':memory:')
    db.execute('CREATE TABLE observation(stamp TEXT, farm INTEGER, attribute TEXT, value TEXT)')
    for path in snapshots:
        rows = json.loads(path.read_text(encoding='utf-8'))
        db.executemany('INSERT INTO observation VALUES (?,?,?,?)',
                       ((path.stem, r['localityNo'], key, json.dumps(r.get(key)))
                        for r in rows if r['localityNo'] in cohort for key in FIELDS))
    print(len(snapshots), snapshots[0].stem, snapshots[-1].stem)
    for row in db.execute('''WITH versions AS (
        SELECT farm, attribute, COUNT(DISTINCT value) AS n FROM observation GROUP BY farm,attribute
    ) SELECT attribute, COUNT(*), SUM(n>1) FROM versions GROUP BY attribute ORDER BY attribute'''):
        print(*row)
