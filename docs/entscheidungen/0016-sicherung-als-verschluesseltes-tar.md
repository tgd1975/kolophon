# 0016: Sicherung als tar in OpenPGP, Format 1

**Status:** vorgeschlagen

## Ausgangslage

Eine Sammlung muss sich als Ganzes sichern und später in die Cloud übertragen lassen: Bilder, Dateien des Servers,
alle Tabellen und die Datenbank. Die Datei liegt auf einem Datenträger, der verloren gehen kann. Ob sie verändert
oder gekürzt ist, muss auffallen, bevor etwas geschrieben wird. Eigene Kryptografie ist ausgeschlossen.

## Entscheidung

- Eine Datei je Sammlung: ein `tar`, als Ganzes mit GnuPG und einem Passwort verschlüsselt (AES-256, mit
  Echtheitsprüfung; das Passwort geht nie als Argument an ein Programm).
- Darin Dateien unverändert, Tabellen als Parquet, die Datenbank je Tabelle als JSON-Zeilen und zuletzt
  `verzeichnis.json` mit `format` 1, Größen, Prüfsummen, Zeilenzahlen und Spalten. Tabellen und Spalten kommen
  aus dem Vertrag, nicht aus Listen im Werkzeug.
- Entschlüsselt wird mit einem eigenen, leeren Ordner von GnuPG: Eine Datei für einen öffentlichen Schlüssel
  gilt nicht als Sicherung.
- Wiederhergestellt wird nur in eine leere Umgebung, und erst, wenn die ganze Datei geprüft ist.

## Verworfen

- **`age`:** eine neue Abhängigkeit. GnuPG ist bei Ubuntu schon dabei.
- **Verschlüsselung selbst zusammensetzen** (`cryptography`): Stückelung und Echtheitsprüfung wären eigene Arbeit.
- **ZIP mit Passwort:** Die Standardbibliothek kann es nicht schreiben, und die Verfahren der Programme sind
  uneinheitlich.
- **Den Datenordner kopieren:** unverschlüsselt, an den Pfad gebunden und nur mit den Geheimnissen der Umgebung
  lesbar.

## Folgen

- Die Datei lässt sich auch ohne Kolophon mit `gpg` und `tar` öffnen.
- Ob sie unverändert ist, weiß GnuPG erst am Ende. Deshalb wird jede Datei vor dem Schreiben vollständig gelesen,
  beim Wiederherstellen also zweimal.
- Jeder Eintrag liegt beim Lesen im Arbeitsspeicher, höchstens 1 GiB.
- Ohne das Passwort ist die Datei verloren.
- Eine Änderung am Aufbau braucht `format` 2 und entweder das Lesen von Format 1 oder einen Umweg über den alten
  Stand.
