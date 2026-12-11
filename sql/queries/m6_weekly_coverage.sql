SELECT week_start, COUNT(*) AS expected, SUM(valid_lice) AS usable
FROM serving_farm_week WHERE iso_year BETWEEN :start_year AND :end_year
GROUP BY week_start ORDER BY week_start
