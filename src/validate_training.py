"""Reconstruct expected inputs from calendar dates independently of the build SQL."""
from datetime import date, timedelta
import math

from build_training import FIRST, LAST
from reporting_calendar import latest_due_monday


def validate_training(con, clock, record):
    end = min(latest_due_monday(clock), LAST)
    history, targets = {}, {}
    for farm, stamp, lice, temp, vl, vt in con.execute("""
            SELECT locality_no,week_start,lice,temperature,valid_lice,valid_temperature
            FROM serving_farm_week"""):
        day = date.fromisoformat(stamp)
        history[farm, day] = (lice if vl else None, temp if vt else None)
        if vl and FIRST <= day <= end:
            targets[farm, stamp] = lice

    seen = set()
    duplicates = invalid = dates = values = 0
    rows = con.execute('SELECT * FROM training_farm_week')
    columns = [c[0] for c in rows.description]
    for row in rows:
        r = dict(zip(columns, row))
        farm, stamp = key = r['locality_no'], r['target_week']
        duplicates += key in seen
        seen.add(key)
        if not math.isfinite(r['target_lice']) or r['target_lice']<0 or key not in targets or r['target_lice'] != targets[key]:
            invalid += 1
            continue
        day = date.fromisoformat(stamp)
        issued = day - timedelta(days=5)
        weeks = [day - timedelta(weeks=i) for i in range(2, 6)]
        claimed = [r['feature_week'], r['lag_3_week'], r['lag_4_week'], r['lag_5_week']]
        dates += (issued.weekday() != 2 or r['prediction_time'] != issued.isoformat()+'T12:00:00Z'
                  or claimed != [w.isoformat() for w in weeks])
        source = [history.get((farm, w), (None, None)) for w in weeks]
        observed = [x for x, _ in source if x is not None]
        avg = sum(observed)/len(observed) if observed else None
        phase = math.tau*(day.isocalendar().week-1)/52
        values += (any((r[f'lice_lag_{i}'], r[f'temperature_lag_{i}']) != pair
                       for i, pair in enumerate(source[:3], 2))
                   or r['lice_count_4w'] != len(observed) or r['lice_mean_4w'] != avg
                   or not math.isclose(r['week_sin'], math.sin(phase), abs_tol=1e-12)
                   or not math.isclose(r['week_cos'], math.cos(phase), abs_tol=1e-12))
    missing = len(targets.keys()-seen)
    record('training_targets', 'STOP', bool(targets) and not (missing or invalid),
           f'expected={len(targets)} missing={missing} invalid={invalid}')
    record('training_unique', 'STOP', not duplicates, f'duplicates={duplicates}')
    record('training_clock', 'STOP', not dates, f'wrong prediction or source weeks={dates}')
    record('training_features', 'STOP', not values, f'inconsistent feature rows={values}')
