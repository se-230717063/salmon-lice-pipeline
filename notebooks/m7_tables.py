"""Render report tables from the saved evaluation, or check existing tables."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
NAMES = ('farm_mean', 'persistence', 'ridge')


def metric(row):
    if row['value'] is None:
        return 'undefined'
    low, high = row['ci95']
    return f"{row['value']:.4f} [{low:.4f}, {high:.4f}]"


def tables(card):
    final = card['final']
    rows = ['| Forecast | Train MAE | Test MAE |', '|---|---:|---:|']
    for name in NAMES:
        rows.append(f"| {name} | {final['train'][name]:.6f} | {card['metrics'][name]:.6f} |")
    yield 'diagnosis', rows
    rows = ['| Holdout | Fit rows | Scored | Alpha | Farm mean | Persistence | Ridge | Fallbacks |',
            '|---|---:|---:|---:|---:|---:|---:|---:|']
    for year, r in [*card['development'].items(), ('2026 test', final)]:
        scores = ' | '.join(f"{r['scores'][name]:.6f}" for name in NAMES)
        rows.append(f"| {year} | {r['n_fit']} | {r['n_eval']} | {r['alpha']:g} | {scores} | {r['guard_count']} |")
    yield 'results', rows
    rows = ['| Cutoff | Forecast | TP | FP | FN | Precision | Recall | F1 |',
            '|---|---|---:|---:|---:|---|---|---|']
    for cut, a in card['alarms'].items():
        for name, r in a['forecasts'].items():
            rates = ' | '.join(metric(r[k]) for k in ('precision', 'recall', 'f1'))
            rows.append(f"| {cut} | {name} | {r['tp']} | {r['fp']} | {r['fn']} | {rates} |")
    yield 'alarms', rows
    for cut, a in card['alarms'].items():
        assert all(r['tp']+r['fn'] == next(e['positives'] for e in card['table']['events']
                   if e['period']=='test' and str(e['threshold'])==cut) for r in a['forecasts'].values())


def check(card, report, write=False):
    for section, rows in tables(card):
        value = '\n'.join(rows)
        if write:
            report = report.replace('{{'+section+'}}', value)
        if value not in report:
            raise ValueError('Report table differs from card: '+section)
    return report


if __name__ == '__main__':
    path = ROOT/'docs/model_report.md'
    card = json.loads((ROOT/'models/lice_forecast.json').read_text())
    write = '--write' in sys.argv
    content = check(card, path.read_text(encoding='utf8'), write)
    if write:
        path.write_text(content, encoding='utf8')
    print('PASS report tables match the model card')
