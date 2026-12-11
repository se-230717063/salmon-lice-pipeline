"""Read-only M4/serving acceptance on a database prepared by build_serving."""
import argparse
from collections import Counter, defaultdict
from datetime import date
import json
from math import isclose
from pathlib import Path
from statistics import mean
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'src'))
from db import connect
from explore import default_parameters


def compare(path, historical):
    params = default_parameters()
    con = connect(path, read_only=True)
    bindings = dict(start_year=2022,end_year=2025,cohort_json=json.dumps(params.cohort),
                    layer='clean', flags_json=json.dumps(params.primary_lice_flags),
                    lice_flags_json=json.dumps(params.primary_lice_flags),
                    temperature_flags_json=json.dumps(params.primary_temperature_flags))
    def query(name):
        sql = (ROOT/'sql/queries'/(name+'.sql')).read_text(encoding='utf-8')
        return con.execute(sql, bindings).fetchall()

    annual = defaultdict(Counter)
    weekly = Counter()
    for farm, year, week, value, flag in query('m4_cagatay_observations'):
        annual[farm, year].update(n=1, high=value>=0.5, low=value>=0.2)
        weekly[date.fromisocalendar(year,week,1).isoformat()] += 1
    q1 = query('m6_thresholds')
    assert len(q1)==4*len(params.cohort)
    for farm,year,n,low,high,*_ in q1:
        counts = annual[farm, year]
        assert (n,low,high)==(counts['n'],counts['low'],counts['high'])
    q2 = query('m6_weekly_coverage')
    assert len(q2)==sum(date(y,12,28).isocalendar().week for y in range(2022,2026))
    assert all(expected==len(params.cohort) and usable==weekly[day] for day,expected,usable in q2)
    matched = defaultdict(lambda: defaultdict(list))
    qualified = {key for key,c in annual.items()
                 if c['n']>=params.min_coverage*date(key[1],12,28).isocalendar().week}
    for _,farm,year,week,lice,temp in query('m4_egemen_pairs'):
        if (farm,year) in qualified:
            for regime,(low,high) in [('cold',params.cold_range_c),('warm',params.warm_range_c)]:
                if low<=temp<high:
                    matched[farm,year][regime].append(lice>=0.2)
    by_farm = defaultdict(list)
    for (farm,year),regimes in matched.items():
        if min(len(regimes['cold']),len(regimes['warm']))>=params.min_regime_weeks:
            by_farm[farm].append(mean(regimes['warm'])-mean(regimes['cold']))
    farms,years,pp = query('m6_warm_cold')[0]
    assert (farms,years)==(len(by_farm),sum(map(len,by_farm.values())))
    assert isclose(pp,100*mean(map(mean,by_farm.values())),abs_tol=1e-9)
    bindings['flags_json'] = json.dumps(params.strict_lice_flags)
    strict = query('m4_cagatay_observations')
    strict_counts = con.execute('''SELECT SUM(strict_lice),SUM(strict_lice*reaches_05)
        FROM serving_farm_week WHERE iso_year BETWEEN :start_year AND :end_year''',bindings).fetchone()
    assert strict_counts==(len(strict),sum(row[3]>=0.5 for row in strict))
    result = dict(primary=[sum(r[2] for r in q1),sum(r[4] for r in q1)],strict=strict_counts,
                  qualified=[sum(annual[k]['n'] for k in qualified),len(qualified),len({k[0] for k in qualified})],
                  matched=[farms,years],difference_pp=pp)
    if historical:
        assert result['primary']==[6004,120] and strict_counts==(5881,44)
        assert result['qualified']==[3306,71,37] and [farms,years]==[31,53] and round(pp,2)==20.87
    con.close()
    print(json.dumps(result,indent=2))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('db',type=Path)
    parser.add_argument('--m4-baseline',action='store_true')
    args = parser.parse_args()
    compare(args.db,args.m4_baseline)
