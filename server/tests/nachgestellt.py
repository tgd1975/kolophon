"""Speicher, Tabellen und Pipeline ohne Dienste.

Die Tabellen laufen in SQLite, mit denselben SQL-Texten und benannten Parametern wie gegen
Spark. Jede Zeile, die ein Test hineinschreibt, muss zum Vertrag passen.
"""
import json
import sqlite3
import threading
from contextlib import contextmanager
from dataclasses import replace

import kolophon_contracts as vertrag

from kolophon_server.speicher import Aufnahme, Bild, DatenVorhanden, Ereignis, Sammlung, Schluessel
from kolophon_server.tabellen import mit_namen


class SpeicherImSpeicher:
    def __init__(self):
        self._sammlungen, self._schluessel = {}, {}
        self._aufnahmen, self._bilder, self._ereignisse = {}, {}, {}
        self._sperre = threading.RLock()
        self.gebuendelt = False
        self.offen: list[str] = []  # ausstehende Migrationen

    @contextmanager
    def buendel(self):
        self.gebuendelt = True
        try:
            yield
        finally:
            self.gebuendelt = False

    def ausstehende(self):
        return list(self.offen)

    def migrationsstand(self):
        return {"offen": self.ausstehende(), "zu_neu": [],
                "sammlungen": [s.kennung for s in self.sammlungen()], "daten": self.hat_daten()}

    def migriere(self, nur_ohne_daten=False):
        if self.offen and nur_ohne_daten and self.hat_daten():
            raise DatenVorhanden
        angewendet, self.offen = self.offen, []
        return angewendet

    def hat_daten(self):
        return bool(self._aufnahmen or self._ereignisse)

    def sammlung_anlegen(self, sammlung: Sammlung) -> bool:
        with self._sperre:
            if sammlung.kennung in self._sammlungen:
                return False
            self._sammlungen[sammlung.kennung] = sammlung
            return True

    def sammlung(self, kennung):
        return self._sammlungen.get(kennung)

    def sammlungen(self):
        return [self._sammlungen[k] for k in sorted(self._sammlungen)]

    def schluessel_anlegen(self, schluessel: Schluessel, hashwert: str):
        self._schluessel[schluessel.id] = (hashwert, schluessel)

    def schluessel_nach_hash(self, hashwert):
        return next((s for h, s in self._schluessel.values() if h == hashwert), None)

    def schluessel_liste(self, sammlung=None):
        alle = [s for _, s in self._schluessel.values() if sammlung in (None, s.sammlung)]
        return sorted(alle, key=lambda s: (s.sammlung, s.angelegt, s.id))

    def schluessel_sperren(self, kennung):
        with self._sperre:
            if kennung not in self._schluessel:
                return False
            hashwert, schluessel = self._schluessel[kennung]
            self._schluessel[kennung] = (hashwert, replace(schluessel, gesperrt=True))
            return True

    def geraet_binden(self, kennung, geraet):
        with self._sperre:
            hashwert, schluessel = self._schluessel[kennung]
            if schluessel.geraet is None:
                schluessel = replace(schluessel, geraet=geraet)
                self._schluessel[kennung] = (hashwert, schluessel)
            return schluessel.geraet

    def aufnahme(self, sammlung, aufnahme):
        return self._aufnahmen.get((sammlung, aufnahme))

    def aufnahme_anlegen(self, sammlung, aufnahme, inhalt):
        with self._sperre:
            neu = Aufnahme(aufnahme, _kopie(inhalt), None, False)
            return self._aufnahmen.setdefault((sammlung, aufnahme), neu)

    def bild(self, sammlung, bild):
        return self._bilder.get((sammlung, bild))

    def bilder(self, sammlung, aufnahme):
        eigene = [b for (s, _), b in self._bilder.items() if s == sammlung and b.aufnahme == aufnahme]
        return sorted(eigene, key=lambda b: b.bild)

    def bild_anlegen(self, sammlung, bild: Bild):
        with self._sperre:
            return self._bilder.setdefault((sammlung, bild.bild), bild)

    def abschluss_vormerken(self, sammlung, aufnahme, abschluss):
        with self._sperre:
            alt = self._aufnahmen[(sammlung, aufnahme)]
            if alt.abschluss is None:
                alt = replace(alt, abschluss=_kopie(abschluss))
                self._aufnahmen[(sammlung, aufnahme)] = alt
            return alt

    def abschluss_fertig(self, sammlung, aufnahme):
        with self._sperre:
            alt = self._aufnahmen[(sammlung, aufnahme)]
            self._aufnahmen[(sammlung, aufnahme)] = replace(alt, fertig=True)

    def nachfotos(self, sammlung):
        return [(a.aufnahme, a.inhalt["exemplar"]) for (s, _), a in sorted(self._aufnahmen.items())
                if s == sammlung and a.fertig and a.inhalt.get("exemplar")]

    def ereignis(self, sammlung, kennung):
        return self._ereignisse.get((sammlung, kennung))

    def ereignis_anlegen(self, sammlung, ereignis: Ereignis):
        with self._sperre:
            neu = (sammlung, ereignis.kennung) not in self._ereignisse
            return self._ereignisse.setdefault((sammlung, ereignis.kennung), ereignis), neu

    def ereignisse(self, sammlung, arten):
        return [e for (s, _), e in sorted(self._ereignisse.items())
                if s == sammlung and e.inhalt["art"] in arten]


def _kopie(wert):
    return json.loads(json.dumps(wert))


_SQL = {"BOOLEAN": "INTEGER", "INT": "INTEGER", "BIGINT": "INTEGER", "DOUBLE": "REAL"}


class TabellenInSqlite:
    def __init__(self):
        self._db = sqlite3.connect(":memory:", check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._sperre = threading.RLock()
        self.gelesen: list[str] = []
        self.vor_jedem_lesen = None  # Funktion(tabelle), etwa ein Lauf zwischen zwei Abfragen

    def fehlt(self):
        return None

    @staticmethod
    def name(sammlung, tabelle):
        return f"`{sammlung.replace('-', '_')}.{tabelle}`"

    def lege_an(self, sammlung):
        for tabelle in vertrag.tabellen():
            spalten = ", ".join(
                f"`{s['name']}` {_SQL.get(s['typ'], 'TEXT')}"
                for s in vertrag.tabelle(tabelle)["spalten"]
            )
            self._db.execute(f"CREATE TABLE {self.name(sammlung, tabelle)} ({spalten})")

    def schreibe(self, sammlung, tabelle, *zeilen):
        """Hängt Zeilen an. Nicht genannte Spalten sind leer, Listen leer."""
        spalten = vertrag.tabelle(tabelle)["spalten"]
        for werte in zeilen:
            zeile = {s["name"]: [] if s["typ"] == "ARRAY<STRING>" else None
                     for s in spalten if s["name"] not in werte}
            zeile.update(werte)
            vertrag.pruefe(f"tabellen/{tabelle}", zeile)
            namen = ", ".join(f"`{n}`" for n in zeile)
            gepackt = [json.dumps(w) if isinstance(w, list) else w for w in zeile.values()]
            with self._sperre:
                self._db.execute(
                    f"INSERT INTO {self.name(sammlung, tabelle)} ({namen}) "
                    f"VALUES ({', '.join('?' * len(zeile))})", gepackt)

    def leere(self, sammlung, tabelle):
        with self._sperre:
            self._db.execute(f"DELETE FROM {self.name(sammlung, tabelle)}")

    def ersetze(self, sammlung, tabelle, *zeilen):
        self.leere(sammlung, tabelle)
        self.schreibe(sammlung, tabelle, *zeilen)

    def lies(self, sammlung, sql, parameter=None):
        text, benutzt = mit_namen(sql, lambda t: self.name(sammlung, t))
        for tabelle in benutzt:
            assert vertrag.tabelle(tabelle)["schicht"] in ("technik", "gold_verkauf"), tabelle
            if self.vor_jedem_lesen:
                self.vor_jedem_lesen(tabelle)
            self.gelesen.append(tabelle)
        typen = {s["name"]: s["typ"] for t in benutzt for s in vertrag.tabelle(t)["spalten"]}
        with self._sperre:
            zeilen = self._db.execute(text, parameter or {}).fetchall()
        return [{n: _aus_sqlite(typen.get(n), z[n]) for n in z.keys()} for z in zeilen]


def _aus_sqlite(typ, wert):
    if wert is None:
        return None
    if typ == "ARRAY<STRING>":
        return json.loads(wert)
    return bool(wert) if typ == "BOOLEAN" else wert


class PipelineAttrappe:
    def __init__(self):
        self.laeufe: list[str] = []
        self.beim_anstossen = None  # Funktion(sammlung), etwa um die Ablage festzuhalten

    def anstossen(self, sammlung):
        if self.beim_anstossen:
            self.beim_anstossen(sammlung)
        self.laeufe.append(sammlung.kennung)

    def abbrechen(self):
        pass
