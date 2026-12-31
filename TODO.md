# TODO

Nächste Kennung: TD-15

Aufbau: eine Zeile je Punkt, `- [ ] TD-<n> - **Was:** Befehl oder Link – warum.` Kennungen werden hochgezählt und nie wiederverwendet. Erledigtes bekommt ein Häkchen und das Datum und kommt unter „Erledigt“, Neuestes zuerst. Die Datei ist öffentlich: keine privaten Angaben.

## Für dich

- [ ] TD-1 - **Mistral-Key ablegen:** Zugang unter <https://console.mistral.ai> mit Ausgabenlimit anlegen, Key in `~/.config/kolophon/secrets.env` als `MISTRAL_API_KEY=…` – der Pilot liest damit echte Fotos.
- [ ] TD-2 - **Fotos für den Pilot:** zehn unterschiedliche Regalböden mit der normalen Kamera, dazu ein Kasten mit überlappenden Bildern; Ablage nach [pilot/README.md](pilot/README.md), „Fotos ablegen“ – ohne sie lässt sich die Trefferquote nicht messen.
- [ ] TD-3 - **Funktionstest am echten Regal:** Anleitung kommt mit TD-14 – Phase 2 beginnt erst danach.

## Phase 1 (lokal)

- [ ] TD-7 - **Lokale Umgebung und Testkasten** – [#6](https://github.com/tgd1975/kolophon/issues/6)
- [ ] TD-9 - **Gold Verkauf, besondere Bücher, Kennzahlen** – [#8](https://github.com/tgd1975/kolophon/issues/8)
- [ ] TD-12 - **Export und Import einer Sammlung** – [#11](https://github.com/tgd1975/kolophon/issues/11)
- [ ] TD-14 - **Gesamtlauf als Funktionstest** – [#13](https://github.com/tgd1975/kolophon/issues/13)

## Erledigt

- [x] TD-11 - **Erfassungs-App:** in `apps/`, Aufnehmen, Posteingang und Verkauf – [#10](https://github.com/tgd1975/kolophon/issues/10). [2026-12-31]
- [x] TD-13 - **Werkzeug für Pilot und Auswertung:** in `pilot/`, einlesen, von Hand prüfen, auswerten – [#12](https://github.com/tgd1975/kolophon/issues/12). [2026-12-31]
- [x] TD-8 - **Pipeline: Lesen und Bestimmen:** in `pipeline/`, vom Eingang bis Silber – [#7](https://github.com/tgd1975/kolophon/issues/7). [2026-12-31]
- [x] TD-10 - **Server:** in `server/`, API für Erfassung und Verkauf – [#9](https://github.com/tgd1975/kolophon/issues/9). [2026-12-31]
- [x] TD-6 - **Fachlogik ohne Plattform:** in `core/`, Regeln und Schwellen in `config/` – [#5](https://github.com/tgd1975/kolophon/issues/5). [2026-12-31]
- [x] TD-4 - **Platz auf der Systemplatte schaffen:** erledigt, wieder reichlich frei. [2026-12-31]
- [x] TD-5 - **Vertrag: API, Ereignisse, KI-Antworten:** in `contracts/`, mit Beispielen und Tests – [#4](https://github.com/tgd1975/kolophon/issues/4). [2026-12-31]
