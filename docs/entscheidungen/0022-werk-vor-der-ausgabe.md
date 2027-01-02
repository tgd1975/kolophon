# 0022: Das Werk steht vor der Ausgabe fest

**Status:** angenommen

## Ausgangslage

Findet die Pipeline zu einem Buch mehrere Ausgaben desselben Werks und keine davon ist bestimmt, bleibt es heute ohne
jede Katalogangabe. Und eine Ausgabe, die nur das Modell gewählt hat, sieht so sicher aus wie eine belegte: Von 39
gewählten waren 28 richtig.

## Entscheidung

- Worin alle passenden Ausgaben übereinstimmen, gilt schon. Es steht je Exemplar in einer neuen Silber-Tabelle `werke`,
  nur solange keine Ausgabe bestimmt ist. Eine ISBN wird nie übernommen.
- `exemplare.ausgabe` bleibt dabei leer: Ein Werk ist keine Ausgabe, und niemand kann es als Ausgabe bestätigen.
- Die API wird nur ergänzt: `Exemplar.werk` und `Exemplar.ausgabe_wahrscheinlich`.
- Belegt ist eine Ausgabe durch die Bestätigung eines Menschen oder durch die ISBN, gescannt, auf einem Foto des Buchs
  oder von Hand genannt. Jede andere gewählte ist wahrscheinlich, und eine Freigabe vieler Bücher bestätigt sie nicht.
- Zwei Bücher mit gleichem Titel und Autor, aber verschiedenem Untertitel werden nicht getrennt. Dann gilt nur, was jede
  Ausgabe nennt: Das stimmt bei beiden.
- Was nur aus dem Werk oder einer wahrscheinlichen Ausgabe stammt, hebt nie die Sperre eines zweiten Exemplars auf.

Die Regeln stehen im [Vertrag](../../contracts/README.md#werk-und-ausgabe).

## Verworfen

- **Das Werk als Ausgabe ohne ISBN:** Jemand würde es bestätigen, und dann gälte es als die Ausgabe dieses Buchs.
- **Neue Spalten in `exemplare`:** Im echten Bestand wäre das eine Migration. Eine neue Tabelle legt die Pipeline selbst an.
- **Die wahrscheinlichste Ausgabe einfach übernehmen:** Mehr als jede vierte gewählte war falsch.
- **Untertitel und Seitenzahl im Werk:** Auch eine bestimmte Ausgabe hat sie in der Bibliothek noch nicht. Mit dem Scan
  verschwänden sie wieder.

## Folgen

- Angaben eines Buchs kommen aus einer Stelle mehr: Wer sie anzeigt, muss Rücken, Werk, Ausgabe und Eingaben in dieser
  Reihenfolge übereinanderlegen.
- Das Werk kann falsch sein, wenn die eigene Ausgabe im Katalog fehlt und die gefundenen ein anderes Werk sind.
- Nennt nur eine Ausgabe den Verlag oder das Jahr, bleibt beides leer.
- Eine ältere App ignoriert beide Felder.
- Nach dem Wechsel zurück auf einen älteren Programmstand bleibt `werke` im Katalog stehen, und eine damit gemachte
  Sicherung lässt sich erst mit dem neueren Stand wiederherstellen.
