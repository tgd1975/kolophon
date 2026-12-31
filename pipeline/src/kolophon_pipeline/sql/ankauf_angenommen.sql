-- Ankaufsquote, Zähler: Bücher, die ein Ankäufer genommen hat.
SELECT gruppe, CAST(SUM(CASE WHEN angenommen THEN 1 ELSE 0 END) AS DOUBLE) AS wert
FROM {verkauf}
WHERE angenommen IS NOT NULL
GROUP BY gruppe
