WITH rates AS (
    SELECT locality_no,iso_year,
           AVG(CASE WHEN temp_regime='warm' THEN reaches_02 END) -
           AVG(CASE WHEN temp_regime='cold' THEN reaches_02 END) AS difference
    FROM serving_farm_week
    WHERE iso_year BETWEEN :start_year AND :end_year AND qualified_year AND valid_lice
    GROUP BY locality_no,iso_year
    HAVING COUNT(CASE WHEN temp_regime='cold' THEN 1 END)>=6
       AND COUNT(CASE WHEN temp_regime='warm' THEN 1 END)>=6
), farms AS (
    SELECT locality_no,COUNT(*) AS years,AVG(difference) AS difference
    FROM rates GROUP BY locality_no
)
SELECT COUNT(*) AS farms,SUM(years) AS farm_years,100*AVG(difference) AS difference_pp FROM farms
