-- KI-Kosten dieser Sammlung bisher.
SELECT 'gesamt' AS gruppe, CAST(ROUND(COALESCE(SUM(kosten_usd), 0), 6) AS DOUBLE) AS wert
FROM {ki_antworten}
HAVING COUNT(*) > 0
