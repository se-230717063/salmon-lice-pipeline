SELECT locality_no, iso_year, SUM(valid_lice) AS reports,
       SUM(reaches_02) AS at_02, SUM(reaches_05) AS at_05,
       1.0*SUM(reaches_02)/NULLIF(SUM(valid_lice),0) AS share_02,
       1.0*SUM(reaches_05)/NULLIF(SUM(valid_lice),0) AS share_05
FROM serving_farm_week WHERE iso_year BETWEEN :start_year AND :end_year
GROUP BY locality_no,iso_year ORDER BY locality_no,iso_year
