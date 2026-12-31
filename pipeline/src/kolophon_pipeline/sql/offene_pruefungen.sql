-- Kann ich den Zahlen trauen? Bücher, die niemand bestätigt hat und die nicht sicher erkannt sind.
SELECT 'gesamt' AS gruppe, CAST(COUNT(*) AS DOUBLE) AS wert
FROM {exemplare}
WHERE NOT bestaetigt AND erkennung <> 'sicher' AND status <> 'abgegeben'
HAVING COUNT(*) > 0
