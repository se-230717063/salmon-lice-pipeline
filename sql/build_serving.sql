WITH weeks AS (
    SELECT value ->> 0 AS y, value ->> 1 AS w, value ->> 2 AS monday,
           value ->> 3 AS year_weeks, value ->> 4 AS complete FROM json_each(:calendar)
), base AS (
    SELECT f.value AS farm, weeks.*, t.has_reported,
           c.avg_adult_female_lice AS lice, t.sea_temperature AS temp,
           c.avg_adult_female_lice_flag AS lf, t.sea_temperature_flag AS tf,
           c.retrieved_at AS ls, t.retrieved_at AS ts
    FROM json_each(:cohort) f CROSS JOIN weeks
    LEFT JOIN locality l ON l.locality_no=f.value
    LEFT JOIN lice_weekly_clean c ON c.locality_key=l.locality_key AND c.year=y AND c.week=w
    LEFT JOIN sea_temperature_weekly_clean t ON t.locality_key=l.locality_key AND t.year=y AND t.week=w
), flags AS (
    SELECT *, lice IS NOT NULL AND lf IN ('ok','unusual_high','unusual_low') AS vl,
           temp IS NOT NULL AND tf IN ('ok','unusual_high','unusual_low','suspect_stuck','suspect_spike') AS vt
    FROM base
), counts AS (
    SELECT *, SUM(vl) OVER (PARTITION BY farm,y) AS n FROM flags
)
INSERT INTO serving_farm_week
SELECT farm,y,w,monday,has_reported,lice,temp,lf,tf,ls,ts,vl,lice IS NOT NULL AND lf='ok',vt,
       vl AND lice>=0.2, vl AND lice>=0.5,
       CASE WHEN vt AND temp>=4 AND temp<8 THEN 'cold'
            WHEN vt AND temp>=12 AND temp<16 THEN 'warm' END,
       n,complete,complete AND 4*n>=3*year_weeks FROM counts
