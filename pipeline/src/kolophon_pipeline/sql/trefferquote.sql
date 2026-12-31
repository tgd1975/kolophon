-- Trefferquote je Sprache: die Sprachen des Bestands, ohne Wert, solange nicht gemessen ist.
SELECT DISTINCT a.sprache AS gruppe, CAST(NULL AS DOUBLE) AS wert
FROM {exemplare} AS e
JOIN {ausgaben} AS a ON a.ausgabe = e.ausgabe
WHERE a.sprache IS NOT NULL
