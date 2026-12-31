-- Wie weit ist die Auflösung? Bücher, die noch im Kasten liegen.
SELECT kasten AS gruppe, CAST(COUNT(*) AS DOUBLE) AS wert
FROM {verkauf}
WHERE status NOT IN ('abgegeben', 'entnommen')
GROUP BY kasten
