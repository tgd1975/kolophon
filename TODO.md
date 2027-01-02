# TODO

Nächste Kennung: TD-71

Aufbau: eine Zeile je Punkt, `- [ ] TD-<n> - **Was:** Befehl oder Link – warum.` Kennungen werden hochgezählt und nie wiederverwendet. Erledigtes bekommt ein Häkchen und das Datum und kommt unter „Erledigt“, Neuestes zuerst. Die Datei ist öffentlich: keine privaten Angaben.

## Für dich

- [ ] TD-50 - **Dauerbetrieb nach dem Einrichten ausprobieren:** einmal den Rechner neu starten, anmelden, kurz warten, dann `uv run --project betrieb kolophon-betrieb status` – ob nach dem Anmelden alles von selbst läuft, zeigt sich nur am echten Rechner. Erst dran, wenn der Chat meldet, dass der Dauerbetrieb eingerichtet ist. *(Dauerbetrieb)*
- [ ] TD-3 - **Funktionstest am echten Regal:** mit deinem Handy nach [docs/funktionstest.md](docs/funktionstest.md) – Phase 2 beginnt erst danach.
- [ ] TD-23 - **Titel des Pilots prüfen:** in der Gesamtübersicht (nur am eigenen Rechner) je Buch ankreuzen, ob der Titel stimmt, und die Kreuze speichern – erst damit steht fest, wie gut Titel erkannt werden. Ohne Übersicht gehen auch die Prüfblätter nach [pilot/README.md](pilot/README.md), „2. Prüfen“.
- [ ] TD-31 - **Titel der drei Sprachböden prüfen:** in der Übersicht der Sprachböden (nur am eigenen Rechner) je Buch ankreuzen, ob der Titel stimmt, die Kreuze speichern und im Chat Bescheid geben – erst damit gibt es ein Urteil für Französisch und Russisch.
- [ ] TD-64 - **Fensterkante am fertigen Scan-Karton nachschneiden:** nach [gestell/README.md](gestell/README.md), „Fensterkante nachschneiden“, nur die lange Kante zu den LEDs, ein paar Minuten – sonst liegt dort weiter ein Schatten, oft auf Strichcode und ISBN. *(Auswertung der Scans)*
- [ ] TD-70 - **Dauerbetrieb auf den neuen Stand bringen:** zuerst sichern nach [sicherung/README.md](sicherung/README.md), dann `uv run --project betrieb kolophon-betrieb aktualisieren` – erst danach schreibt die Pipeline im echten Bestand für den digitalen Zwilling mit; was davor an Überlegungen und alten Zuordnungen verloren geht, kommt nicht wieder. *(Digitaler Zwilling)*

## Phase 1 (lokal)

- [ ] TD-42 - **Rücken, auf denen nur ein Name steht, bleiben ohne Titel** – [#84](https://github.com/tgd1975/kolophon/issues/84)
- [ ] TD-36 - **Regalplan aus Fotos vorschlagen und berichtigen** – [#70](https://github.com/tgd1975/kolophon/issues/70).
- [ ] TD-38 - **Serien-Scan: Buch ohne ISBN über das Impressum erfassen** – [#72](https://github.com/tgd1975/kolophon/issues/72).
- [ ] TD-40 - **Kastenaufnahme: Fächer nach dem Regalplan nummerieren** – [#74](https://github.com/tgd1975/kolophon/issues/74).
- [ ] TD-46 - **Serien-Scan: in der ganzen Wohnung suchen** – [#77](https://github.com/tgd1975/kolophon/issues/77).
- [ ] TD-17 - **Unlesbar abgelegtes Nachfoto hält sein Buch zurück** – [#26](https://github.com/tgd1975/kolophon/issues/26), sehr selten, nicht nötig für den Gesamtlauf
- [ ] TD-53 - **Angeschnittene Nachbarböden am Fotorand nicht als Bücher anlegen** – [#98](https://github.com/tgd1975/kolophon/issues/98).
- [ ] TD-54 - **Schräg stehende Bücher:** das Foto vor der Frage gerade drehen, ein erfundenes Raster erkennen – [#99](https://github.com/tgd1975/kolophon/issues/99).
- [ ] TD-55 - **Unbestätigte Buchrücken zweimal lesen:** Abweichungen kommen zur Prüfung – [#100](https://github.com/tgd1975/kolophon/issues/100).
- [ ] TD-56 - **Steht das Werk fest und nur die Ausgabe ist offen, die gemeinsamen Angaben übernehmen** – [#101](https://github.com/tgd1975/kolophon/issues/101).
- [ ] TD-57 - **Gewählte Ausgabe bis zum Scan als „wahrscheinlich“ zeigen** – [#102](https://github.com/tgd1975/kolophon/issues/102).
- [ ] TD-58 - **Serien-Scan: Scan über die Reihenfolge im Regal zuordnen** – [#103](https://github.com/tgd1975/kolophon/issues/103).
- [ ] TD-60 - **Serien-Scan: Ziffern neben einem unlesbaren Strichcode lesen:** Fehlbilder nur am eigenen Rechner aufheben – [#105](https://github.com/tgd1975/kolophon/issues/105).

## Betrieb ohne Chat

- [ ] TD-48 - **Foto-Ordner:** Fotos ablegen genügt, der Rest läuft von selbst – [#81](https://github.com/tgd1975/kolophon/issues/81).
- [ ] TD-49 - **Statusseite:** was läuft, was wartet, was hängt – [#82](https://github.com/tgd1975/kolophon/issues/82).

## Digitaler Zwilling

- [ ] TD-68 - **Ansehen:** je Buch eine Seite mit der ganzen Geschichte und allen Bildern – [#112](https://github.com/tgd1975/kolophon/issues/112).
- [ ] TD-69 - **Trainingsdaten:** Beispiele aus bestätigten Büchern – [#113](https://github.com/tgd1975/kolophon/issues/113).

## Erledigt

- [x] TD-59 - **Serien-Scan liest die gedruckte ISBN mit OpenVINO:** dieselben Ergebnisse mit weniger als der halben Rechenarbeit, fällt es aus, liest der bisherige Weg weiter – [#104](https://github.com/tgd1975/kolophon/issues/104). [2027-01-02]
- [x] TD-47 - **Erfassungs-App: Hinweis bei umgestellten Büchern:** alter und neuer Platz mit beiden Rückenbildern, Fragen zur Wahl und „Doch zwei Bücher“, auch ohne Verbindung – [#78](https://github.com/tgd1975/kolophon/issues/78). [2027-01-02]
- [x] TD-45 - **Pipeline: umgestellte Bücher erkennen, Rücken vergleichen:** ein Buch an einem anderen Platz derselben Wohnung wird umgestellt, und ein Fach lässt sich noch einmal fotografieren, ohne dass etwas doppelt wird – [#76](https://github.com/tgd1975/kolophon/issues/76). [2027-01-02]
- [x] TD-67 - **Digitaler Zwilling, Mitschreiben:** Fragen an die KI, Überlegung, frühere Zuordnungen und Programmstand werden bei jedem Lauf aufgehoben – [#111](https://github.com/tgd1975/kolophon/issues/111). [2027-01-02]
- [x] TD-61 - **Serien-Scan im Karton stellt die Schärfe einmal ein und lässt sie dann fest:** gemessen wird in beide Richtungen, nach drei unscharfen Büchern rät die Seite zu „Neu scharfstellen“ – [#106](https://github.com/tgd1975/kolophon/issues/106). [2027-01-02]
- [x] TD-29 - **Serien-Scan ausprobieren:** am echten Gerät gemacht, viele Bücher sind gescannt; was dabei auffiel, steht in [#103](https://github.com/tgd1975/kolophon/issues/103) bis [#107](https://github.com/tgd1975/kolophon/issues/107). [2027-01-02]
- [x] TD-62 - **Scan-Karton: Fensterkante schräg in Anleitung und Zeichnung**, damit kein Schatten auf dem Strichcode liegt – [#107](https://github.com/tgd1975/kolophon/issues/107). [2027-01-02]
- [x] TD-52 - **KI-Aufrufe: acht zugleich, und eine langsame Antwort hält die anderen nicht auf:** bei zu vielen Anfragen warten alle kurz, statt den Lauf zu beenden – [#97](https://github.com/tgd1975/kolophon/issues/97). [2027-01-02]
- [x] TD-63 - **Anfragen je Minute bei Mistral erhöhen:** entfällt – Mistral nennt zwar 18 je Minute, nahm in einer Messung aber 72 in zwei Minuten an, ohne eine abzulehnen. [2027-01-02]
- [x] TD-37 - **Bücher ohne ISBN über Titel, Autor und Jahr bestimmen:** die Suche nimmt das Jahr, sonst den Verlag, K10plus ist dazugekommen, und was nichts Gelesenes unterscheidet, entscheidet ein Mensch – [#71](https://github.com/tgd1975/kolophon/issues/71). [2027-01-02]
- [x] TD-43 - **Dauerbetrieb:** Umgebung und Server starten mit dem Rechner, aus einer eigenen Programmkopie – [#80](https://github.com/tgd1975/kolophon/issues/80). [2027-01-02]
- [x] TD-35 - **Serien-Scan: Fach im Regalplan wählen und in eine leere Sammlung scannen:** Regale von Hand anlegen, Fach antippen, mehrere Sammlungen, ein Befehl startet alles – [#69](https://github.com/tgd1975/kolophon/issues/69). [2027-01-02]
- [x] TD-44 - **Vertrag: umgestellt statt doppelt:** ein Buch an einem anderen Platz derselben Wohnung gilt als umgestellt, mit Hinweis, Frage und „Doch zwei Bücher“ – [#75](https://github.com/tgd1975/kolophon/issues/75). [2027-01-02]
- [x] TD-41 - **Abgeschnittene Bücher am Bildrand zählen nicht mehr doppelt:** sie gehen in dem Buch auf, das ein anderes Foto derselben Aufnahme ganz zeigt – [#83](https://github.com/tgd1975/kolophon/issues/83). [2027-01-02]
- [x] TD-2 - **Kasten mit überlappenden Bildern fotografieren:** ein Boden in beiden Aufnahmearten fotografiert und verglichen; die Titel werden besser, abgeschnittene Bücher zählten doppelt – [#83](https://github.com/tgd1975/kolophon/issues/83). [2027-01-02]
- [x] TD-33 - **Serien-Scan fragt bei mehreren ISBN:** eine ausdrücklich andere Ausgabe fällt weg, sonst eine kurze Auswahl mit einer Taste; offene Fragen stehen sichtbar auf der Seite – [#67](https://github.com/tgd1975/kolophon/issues/67). [2027-01-02]
- [x] TD-34 - **Regalplan: Wohnung, Zimmer, Regal, Kasten und Fach:** der Vertrag kennt ganze Regale, der Server zeigt den Plan unter `GET /v1/shelves` sofort, Bücher bleiben unverändert – [#68](https://github.com/tgd1975/kolophon/issues/68). [2027-01-02]
- [x] TD-39 - **Katalog für Russisch:** FantLab ist angebunden und wird vor Open Library gefragt – [#73](https://github.com/tgd1975/kolophon/issues/73). [2027-01-02]
- [x] TD-19 - **KI-Aufrufe gleichzeitig statt nacheinander:** in `pipeline/`, vier zugleich, einstellbar in `config/ki.toml` – [#31](https://github.com/tgd1975/kolophon/issues/31). [2027-01-02]
- [x] TD-32 - **Keine falsche ISBN nach einer Korrektur von Hand:** wer Titel oder Autor berichtigt, verwirft damit die unbestätigten Angaben der falsch gewählten Ausgabe – [#57](https://github.com/tgd1975/kolophon/issues/57). [2027-01-02]
- [x] TD-30 - **Serien-Scan erkennt Hefte ohne ISBN:** ISSN und Reclam-Nummer bekommen einen eigenen Ton und eine Liste am Schluss – [#55](https://github.com/tgd1975/kolophon/issues/55). [2027-01-02]
- [x] TD-24 - **Scan-Karton bauen:** gebaut nach [gestell/README.md](gestell/README.md). [2027-01-01]
- [x] TD-26 - **Katalogsuche schreibt getrennt gelesene Wörter zusammen:** passt zu einem deutschen Titel aus zwei Wörtern kein Treffer, folgt eine Suche nach dem einen Wort – [#42](https://github.com/tgd1975/kolophon/issues/42). [2027-01-01]
- [x] TD-25 - **Mögliche Ausgaben zeigen, was sie unterscheidet:** die App nennt Einband, Seiten, Höhe und Auflage, soweit der Katalog sie kennt – [#41](https://github.com/tgd1975/kolophon/issues/41). [2027-01-01]
- [x] TD-27 - **Serien-Scan mit der Webcam:** ein Buch nach dem anderen vor die Kamera halten, ohne zu tippen; Zweifelsfälle am Schluss – [#43](https://github.com/tgd1975/kolophon/issues/43). [2027-01-01]
- [x] TD-28 - **Webcam als Strichcode-Leser ausprobiert:** Strichcode und gedruckte ISBN werden gelesen, der Serien-Scan wird für die Webcam gebaut – [#43](https://github.com/tgd1975/kolophon/issues/43). [2027-01-01]
- [x] TD-22 - **Automatische Einstufung besonderer Bücher gestrichen:** als besonders gilt ein Buch nur noch, wenn ein Mensch es vormerkt – [#36](https://github.com/tgd1975/kolophon/issues/36). [2027-01-01]
- [x] TD-21 - **Katalogsuche findet zu wenig:** nach einer leeren Suche folgen zwei lockerere – [#35](https://github.com/tgd1975/kolophon/issues/35). [2026-12-31]
- [x] TD-14 - **Gesamtlauf als Funktionstest:** ein Befehl in `lokal/`, vom künstlichen Kasten bis zur ISBN-Liste, mit Anleitung für Handy und Regal – [#13](https://github.com/tgd1975/kolophon/issues/13). [2026-12-31]
- [x] TD-20 - **Vorgemerktes Buch am falschen Standort gescannt:** das zweite Exemplar bleibt aus Listen und Paketen, bis ein Mensch entscheidet – [#34](https://github.com/tgd1975/kolophon/issues/34). [2026-12-31]
- [x] TD-16 - **Randfälle Erfassungs-App:** Freigaben im Posteingang, Nachfotos, Uhr, Vorschauen – [#25](https://github.com/tgd1975/kolophon/issues/25). [2026-12-31]
- [x] TD-18 - **Randfälle Gold Verkauf:** wann eine Freigabe gilt, unlesbare Fotos, eigene Listen – [#24](https://github.com/tgd1975/kolophon/issues/24). [2026-12-31]
- [x] TD-15 - **Ausgabenlimit bei Mistral:** als monatliches Limit der Organisation gesetzt, es deckelt alles, was über das Kontingent des Tarifs hinaus Geld kostet; ein eigenes Limit je Schlüssel entfällt. [2026-12-31]
- [x] TD-12 - **Export und Import einer Sammlung:** in `sicherung/`, verschlüsselt sichern, prüfen und wiederherstellen – [#11](https://github.com/tgd1975/kolophon/issues/11). [2026-12-31]
- [x] TD-11 - **Erfassungs-App:** in `apps/`, Aufnehmen, Posteingang und Verkauf – [#10](https://github.com/tgd1975/kolophon/issues/10). [2026-12-31]
- [x] TD-9 - **Gold Verkauf, besondere Bücher, Kennzahlen:** in `pipeline/`, ISBN-Listen, Pakete, Sperren und Abfragen – [#8](https://github.com/tgd1975/kolophon/issues/8). [2026-12-31]
- [x] TD-7 - **Lokale Umgebung und Testkasten:** in `lokal/`, der Testkasten läuft durch alle Schichten – [#6](https://github.com/tgd1975/kolophon/issues/6). [2026-12-31]
- [x] TD-1 - **Mistral-Key ablegen:** liegt in `~/.config/kolophon/mistral.env`, Mistral nimmt ihn an. [2026-12-31]
- [x] TD-13 - **Werkzeug für Pilot und Auswertung:** in `pilot/`, einlesen, von Hand prüfen, auswerten – [#12](https://github.com/tgd1975/kolophon/issues/12). [2026-12-31]
- [x] TD-8 - **Pipeline: Lesen und Bestimmen:** in `pipeline/`, vom Eingang bis Silber – [#7](https://github.com/tgd1975/kolophon/issues/7). [2026-12-31]
- [x] TD-10 - **Server:** in `server/`, API für Erfassung und Verkauf – [#9](https://github.com/tgd1975/kolophon/issues/9). [2026-12-31]
- [x] TD-6 - **Fachlogik ohne Plattform:** in `core/`, Regeln und Schwellen in `config/` – [#5](https://github.com/tgd1975/kolophon/issues/5). [2026-12-31]
- [x] TD-4 - **Platz auf der Systemplatte schaffen:** erledigt, wieder reichlich frei. [2026-12-31]
- [x] TD-5 - **Vertrag: API, Ereignisse, KI-Antworten:** in `contracts/`, mit Beispielen und Tests – [#4](https://github.com/tgd1975/kolophon/issues/4). [2026-12-31]
