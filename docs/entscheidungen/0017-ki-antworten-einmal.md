# 0017: KI-Antworten werden nur einmal geholt

**Status:** vorgeschlagen

## Ausgangslage

Jeder Pipeline-Schritt soll wiederholbar sein. Ein Modell antwortet auf dieselbe Frage aber nicht immer gleich, und der Agent sucht jedes Mal anders.

## Entscheidung

Jede Antwort liegt in Bronze unter Bild, Modell und Prompt-Version. Liegt dazu schon eine Antwort vor, wird sie verwendet. Das gilt für die Pipeline, den schnellen Weg der Databricks App und die Vorschläge des Agenten.

## Verworfen

Bei jedem Lauf neu fragen: Ergebnisse würden sich ohne Anlass ändern, und jede Wiederholung kostete Geld.

## Folgen

- Ein zweiter Lauf mit denselben Eingaben ändert nichts.
- Ein schlechtes Ergebnis verschwindet nicht durch Wiederholen. Dafür braucht es eine neue Prompt-Version oder ein neues Foto.
- Schneller Weg und Pipeline müssen dieselben Prompt-Versionen verwenden.
