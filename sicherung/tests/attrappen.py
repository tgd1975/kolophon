"""Tabellen und Datenbank im Speicher, so wie die Anschlüsse sie zeigen. Die Dateien sind echt."""
import copy
from contextlib import contextmanager

import kolophon_contracts as vertrag
import pyarrow

from kolophon_sicherung.datenbank import TABELLEN

_ARROW = {
    "STRING": pyarrow.string(), "BOOLEAN": pyarrow.bool_(), "INT": pyarrow.int32(),
    "BIGINT": pyarrow.int64(), "DOUBLE": pyarrow.float64(),
    "TIMESTAMP": pyarrow.timestamp("us", tz="UTC"), "ARRAY<STRING>": pyarrow.list_(pyarrow.string()),
}


def _spalten(tabelle):
    return [[s["name"], s["typ"]] for s in vertrag.tabelle(tabelle)["spalten"]]


class Tabellen:
    def __init__(self):
        self.schemas: dict[str, dict[str, list[dict]]] = {}
        self.spalten: dict[tuple[str, str], list] = {}  # abweichend vom Vertrag

    def vorhandene(self, schema):
        return {name: self.spalten.get((schema, name)) or _spalten(name)
                for name in self.schemas.get(schema, {})}

    def lesen(self, schema, tabelle):
        spalten = self.vorhandene(schema)[tabelle]
        aufbau = pyarrow.schema([(name, _ARROW[typ]) for name, typ in spalten])
        return pyarrow.Table.from_pylist(self.schemas[schema][tabelle], schema=aufbau)

    def anlegen(self, schema):
        da = self.schemas.setdefault(schema, {})
        for name in vertrag.tabellen():
            da.setdefault(name, [])

    def einfuegen(self, schema, tabelle, zeilen):
        self.schemas[schema][tabelle].extend(copy.deepcopy(zeilen))

    def belegt(self):
        return [f"{s}.{t}" for s, tabellen in self.schemas.items() for t in tabellen]


class Stand:
    def __init__(self, datenbank):
        self.d = datenbank

    def migrationen(self):
        return list(self.d.angewendet)

    def sammlungen(self):
        return self.d.sammlungen()

    def zeilen(self, sammlung):
        if sammlung not in self.sammlungen():
            return None
        return {t: [copy.deepcopy(z) for z in self.d.zeilen[t] if z[spalte] == sammlung]
                for t, spalte in TABELLEN.items()}

    def hat_daten(self):
        return bool(self.d.zeilen["aufnahmen"] or self.d.zeilen["ereignisse"])

    def migriere(self):
        return self.d.migriere()


class Datenbank:
    def __init__(self, programm=("0001_anfang.sql",), angewendet=()):
        self.programm, self.angewendet = list(programm), list(angewendet)
        self.zeilen = {t: [] for t in TABELLEN}
        self.schluessel: list = []
        self.gesperrt_gerade = False

    def ausstehende(self):
        return [m for m in self.programm if m not in self.angewendet]

    def hat_daten(self):
        return Stand(self).hat_daten()

    def sammlungen(self):
        return sorted(z["kennung"] for z in self.zeilen["sammlungen"])

    def migrationen(self):
        return list(self.angewendet)

    @contextmanager
    def gesperrt(self):
        self.gesperrt_gerade = True
        try:
            yield Stand(self)
        finally:
            self.gesperrt_gerade = False

    def belegt(self):
        return [t for t, z in self.zeilen.items() if z] + (["schluessel"] if self.schluessel else [])

    def einspielen(self, zeilen, migrationen, vor_abschluss):
        vor_abschluss()
        self.angewendet += [m for m in migrationen if m not in self.angewendet]
        for tabelle, neu in zeilen.items():
            self.zeilen[tabelle] += copy.deepcopy(neu)

    def migriere(self):
        offen = self.ausstehende()
        self.angewendet += offen
        return offen
