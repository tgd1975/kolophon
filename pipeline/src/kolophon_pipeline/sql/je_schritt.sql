-- Wo bleiben Bücher hängen? Alle erfassten und je Status.
SELECT 'erfasst' AS gruppe, CAST(COUNT(*) AS DOUBLE) AS wert
FROM {verkauf}
HAVING COUNT(*) > 0
UNION ALL
SELECT status AS gruppe, CAST(COUNT(*) AS DOUBLE) AS wert
FROM {verkauf}
GROUP BY status
