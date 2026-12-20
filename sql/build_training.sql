WITH history AS (
    SELECT locality_no, week_start,
           CASE WHEN valid_lice THEN lice END AS l,
           CASE WHEN valid_temperature THEN temperature END AS t
    FROM serving_farm_week
), inputs AS (
    SELECT s.locality_no, s.week_start AS monday, s.lice AS label,
           s.iso_week AS w, a.l AS l2, b.l AS l3, c.l AS l4, d.l AS l5,
           a.t AS t2, b.t AS t3, c.t AS t4,
           (a.l IS NOT NULL)+(b.l IS NOT NULL)+(c.l IS NOT NULL)+(d.l IS NOT NULL) AS n
    FROM serving_farm_week s
    LEFT JOIN history a ON a.locality_no=s.locality_no AND a.week_start=date(s.week_start,'-14 days')
    LEFT JOIN history b ON b.locality_no=s.locality_no AND b.week_start=date(s.week_start,'-21 days')
    LEFT JOIN history c ON c.locality_no=s.locality_no AND c.week_start=date(s.week_start,'-28 days')
    LEFT JOIN history d ON d.locality_no=s.locality_no AND d.week_start=date(s.week_start,'-35 days')
    WHERE s.valid_lice=1 AND s.week_start BETWEEN :first AND :last
)
INSERT INTO training_farm_week (
    locality_no,target_week,prediction_time,feature_week,lag_3_week,lag_4_week,lag_5_week,
    lice_lag_2,lice_lag_3,lice_lag_4,temperature_lag_2,temperature_lag_3,temperature_lag_4,
    lice_mean_4w,lice_count_4w,week_sin,week_cos,target_lice
)
SELECT locality_no,monday,date(monday,'-5 days') || 'T12:00:00Z',
       date(monday,'-14 days'),date(monday,'-21 days'),date(monday,'-28 days'),date(monday,'-35 days'),
       l2,l3,l4,t2,t3,t4,
       (coalesce(l2,0.0)+coalesce(l3,0.0)+coalesce(l4,0.0)+coalesce(l5,0.0))/nullif(n,0),
       n,season_sin(w),season_cos(w),label
FROM inputs ORDER BY monday,locality_no
