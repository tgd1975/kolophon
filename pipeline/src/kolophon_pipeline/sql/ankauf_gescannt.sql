-- Ankaufsquote, Nenner: Bücher mit Antwort eines Ankäufers.
SELECT gruppe, CAST(COUNT(*) AS DOUBLE) AS wert
FROM {verkauf}
WHERE angenommen IS NOT NULL
GROUP BY gruppe
