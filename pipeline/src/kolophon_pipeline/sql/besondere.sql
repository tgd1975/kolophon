-- Was ist besonders? Bücher je Art des Werts.
SELECT art_des_werts AS gruppe, CAST(COUNT(DISTINCT exemplar) AS DOUBLE) AS wert
FROM {besondere}
GROUP BY art_des_werts
