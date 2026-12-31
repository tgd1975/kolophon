-- Davon noch nicht entschieden.
SELECT art_des_werts AS gruppe,
       CAST(COUNT(DISTINCT CASE WHEN entscheidung IS NULL THEN exemplar END) AS DOUBLE) AS wert
FROM {besondere}
GROUP BY art_des_werts
