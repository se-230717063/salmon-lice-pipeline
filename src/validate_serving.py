"""Independent checks of due calendar keys, clean inputs and additive contributions."""
from collections import Counter
from datetime import date, timedelta

from db import ROOT
from reporting_calendar import latest_due_monday


def validate_serving(con, clock, record):
    end = latest_due_monday(clock)
    day = date.fromisocalendar(2022, 1, 1)
    farms = set(map(int, (ROOT/'config/cohort.txt').read_text().split()))
    calendar = {}
    while day <= end:
        year, week, _ = day.isocalendar()
        for farm in farms:
            calendar[farm,year,week] = day.isoformat()
        day += timedelta(weeks=1)

    rows = con.execute('SELECT * FROM serving_farm_week')
    cols = [col[0] for col in rows.description]
    served = [dict(zip(cols,row)) for row in rows]
    def key(r):
        return r['locality_no'], r['iso_year'], r['iso_week']
    counts = Counter(map(key, served))
    missing = len(calendar.keys()-counts.keys())
    extra = len(counts.keys()-calendar.keys())
    wrong_date = sum(calendar.get(key(r))!=r['week_start'] for r in served)
    record('serving_grid','STOP',not (missing or extra or wrong_date),
           f'missing={missing}, extra={extra}, wrong week start={wrong_date}')
    duplicates = sum(n-1 for n in counts.values())
    record('serving_unique','STOP',duplicates==0,f'duplicate farm-weeks={duplicates}')

    lice = {tuple(row[:3]):row[3:] for row in con.execute('''SELECT locality_no,year,week,
        avg_adult_female_lice,avg_adult_female_lice_flag,c.retrieved_at
        FROM lice_weekly_clean c JOIN locality l USING(locality_key)''')}
    temps = {tuple(row[:3]):row[3:] for row in con.execute('''SELECT locality_no,year,week,
        sea_temperature,sea_temperature_flag,c.retrieved_at,has_reported
        FROM sea_temperature_weekly_clean c JOIN locality l USING(locality_key)''')}
    valid_flags = {'ok','unusual_low','unusual_high'}
    valid_temp_flags = valid_flags | {'suspect_stuck','suspect_spike'}
    annual = Counter(k[:2] for k,(v,flag,_) in lice.items()
                     if k in calendar and v is not None and flag in valid_flags)
    values_wrong = parts_wrong = 0
    insufficient = set()
    for r in served:
        k = key(r)
        v, flag, stamp = lice.get(k,(None,None,None))
        t, tf, ts, reported = temps.get(k,(None,None,None,None))
        values_wrong += (v,flag,stamp,t,tf,ts,reported) != tuple(r[c] for c in (
            'lice','lice_flag','lice_retrieved_at','temperature','temperature_flag',
            'temperature_retrieved_at','has_reported'))
        valid = v is not None and flag in valid_flags
        tv = t is not None and tf in valid_temp_flags
        regime = None
        if tv and 4<=t<8:
            regime = 'cold'
        if tv and 12<=t<16:
            regime = 'warm'
        y = k[1]
        weeks = date(y,12,28).isocalendar().week
        complete = date.fromisocalendar(y,weeks,1)<=end
        qualified = complete and annual[k[:2]]>=0.75*weeks
        if complete and not qualified:
            insufficient.add(k[:2])
        expected = (valid, v is not None and flag=='ok', tv, valid and v>=0.2,
                    valid and v>=0.5,regime,annual[k[:2]],complete,qualified)
        parts_wrong += expected != tuple(r[c] for c in ('valid_lice','strict_lice','valid_temperature',
            'reaches_02','reaches_05','temp_regime','valid_weeks_in_year','year_complete','qualified_year'))
    record('serving_core','STOP',values_wrong==0,f'clean value/status/version mismatches={values_wrong}')
    record('serving_parts','STOP',parts_wrong==0,f'contribution or eligibility mismatches={parts_wrong}')
    # Check recombination at a coarser grain independently of the row-wise checks.
    groups = {}
    for k,(v,flag,_) in lice.items():
        if k in calendar and v is not None and flag in valid_flags:
            groups.setdefault(k[:2],[]).append(v)
    averages = con.execute('''SELECT locality_no,iso_year,SUM(CASE WHEN valid_lice=1 THEN lice END)
        /NULLIF(SUM(valid_lice),0) FROM serving_farm_week GROUP BY locality_no,iso_year''')
    from math import isclose
    wrong = 0
    for farm,year,observed in averages:
        vals = groups.get((farm,year),[])
        wrong += (observed is not None if not vals else
                  observed is None or not isclose(observed,sum(vals)/len(vals),abs_tol=1e-10))
    record('serving_means','STOP',wrong==0,f'farm-year means disagree={wrong}')
    record('serving_coverage','WARN',not insufficient,
           f'{len(insufficient)} completed farm-years below 75% coverage')
