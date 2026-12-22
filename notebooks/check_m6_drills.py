"""Run corrupt builds only in a temporary project with its own DB, lock and logs."""
import argparse
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
DRILLS = {
    'serving_grid': 'DELETE FROM serving_farm_week WHERE rowid=(SELECT MIN(rowid) FROM serving_farm_week)',
    'serving_unique': 'INSERT INTO serving_farm_week SELECT * FROM serving_farm_week LIMIT 1',
    'serving_core': 'UPDATE serving_farm_week SET temperature_retrieved_at=NULL WHERE rowid=(SELECT MIN(rowid) FROM serving_farm_week WHERE temperature_retrieved_at IS NOT NULL)',
    'serving_parts': 'UPDATE serving_farm_week SET reaches_02=1-reaches_02 WHERE rowid=(SELECT MIN(rowid) FROM serving_farm_week)',
    'serving_means': 'UPDATE serving_farm_week SET lice=lice+1 WHERE rowid=(SELECT MIN(rowid) FROM serving_farm_week WHERE valid_lice=1)',
}


def main(raw,clock):
    with tempfile.TemporaryDirectory() as folder:
        project = Path(folder)
        for name in ('src','sql','config','data/mappings'):
            shutil.copytree(ROOT/name,project/name)
        schema = project/'sql/serving_schema.sql'
        ddl = schema.read_text()
        builder = project/'src/build_serving.py'
        original = builder.read_text()
        for name,statement in DRILLS.items():
            # Remove the uniqueness constraint only in the copied duplicate-row drill.
            schema.write_text(ddl.replace(',\n    PRIMARY KEY (locality_no, iso_year, iso_week)','')
                              if name=='serving_unique' else ddl)
            # Duplicate an ineligible unit so validation can inspect the damaged grid
            # before the training primary key rejects a repeated target.
            if name == 'serving_unique':
                statement = 'INSERT INTO serving_farm_week SELECT * FROM serving_farm_week WHERE valid_lice=0 LIMIT 1'
            insert_at = '        return con.execute'
            assert original.count(insert_at)==1
            builder.write_text(original.replace(insert_at,
                '            con.execute('+repr(statement)+')\n'+insert_at))
            cmd = [sys.executable,'-X','utf8','src/run_pipeline.py','--skip-ingest',
                   '--raw-dir',str(raw.resolve()),'--run-time',clock]
            result = subprocess.run(cmd,cwd=project,capture_output=True,text=True,encoding='utf-8')
            stops = [s for s in result.stdout.splitlines() if s.startswith('STOP ')]
            if result.returncode!=1 or not any(s.startswith('STOP '+name+' ') for s in stops):
                raise RuntimeError(result.stdout[-4000:]+result.stderr)
            print(name, 'runner exit',result.returncode,'|',' | '.join(stops),flush=True)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--raw-dir',type=Path,required=True)
    p.add_argument('--run-time',required=True)
    args = p.parse_args()
    main(args.raw_dir,args.run_time)
