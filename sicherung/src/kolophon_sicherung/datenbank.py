"""Die Datenbank des Servers, ohne die Geräteschlüssel.

Während einer Sicherung sperrt eine Transaktion die Datentabellen gegen Schreiben (`SHARE`):
Der Server nimmt so lange nichts an, liest aber weiter. So passen Datenbank und Ablage zusammen.
"""
from collections.abc import Callable, Iterator
from contextlib import contextmanager

import psycopg
from kolophon_server.speicher.postgres import MIGRATIONEN, SpeicherInPostgres, wende_an
from psycopg import sql
from psycopg.rows import dict_row

from .fehler import Abgelehnt

# Tabelle und ihre Spalte für die Sammlung, in der Reihenfolge des Einspielens
TABELLEN = {"sammlungen": "kennung", "aufnahmen": "sammlung", "bilder": "sammlung",
            "ereignisse": "sammlung"}
# Die Schlüssel kommen nie in eine Sicherung
_OHNE = ("schluessel", "migrationen")


def programm_migrationen() -> list[str]:
    return sorted(p.name for p in MIGRATIONEN.glob("*.sql"))


def _vorhandene(db) -> set[str]:
    zeilen = db.execute("SELECT table_name AS name FROM information_schema.tables "
                        "WHERE table_schema = current_schema()").fetchall()
    return {z["name"] for z in zeilen}


def _angewendete(db) -> list[str]:
    if "migrationen" not in _vorhandene(db):
        return []
    return sorted(z["name"] for z in db.execute("SELECT name FROM migrationen").fetchall())


def _sperre(db, vorhanden: set[str]) -> None:
    if namen := [sql.Identifier(t) for t in TABELLEN if t in vorhanden]:
        db.execute(sql.SQL("LOCK TABLE {} IN SHARE MODE").format(sql.SQL(", ").join(namen)))


class Stand:
    """Die Datenbank, solange sie gesperrt ist."""

    def __init__(self, db):
        self._db = db

    def migrationen(self) -> list[str]:
        return _angewendete(self._db)

    def sammlungen(self) -> list[str]:
        if "sammlungen" not in _vorhandene(self._db):
            return []
        return [z["kennung"] for z in self._db.execute(
            'SELECT kennung FROM sammlungen ORDER BY kennung COLLATE "C"').fetchall()]

    def zeilen(self, sammlung: str) -> dict[str, list[dict]] | None:
        """Je Tabelle die Zeilen der Sammlung; None: Der Server kennt sie nicht."""
        if sammlung not in self.sammlungen():
            return None
        vorhanden = _vorhandene(self._db)
        return {
            tabelle: self._db.execute(
                sql.SQL("SELECT * FROM {} WHERE {} = %s").format(
                    sql.Identifier(tabelle), sql.Identifier(spalte)), (sammlung,)).fetchall()
            for tabelle, spalte in TABELLEN.items() if tabelle in vorhanden
        }

    def hat_daten(self) -> bool:
        vorhanden = _vorhandene(self._db)
        return any(
            self._db.execute(sql.SQL("SELECT EXISTS (SELECT 1 FROM {}) AS da").format(
                sql.Identifier(tabelle))).fetchone()["da"]
            for tabelle in ("aufnahmen", "ereignisse") if tabelle in vorhanden)

    def migriere(self) -> list[str]:
        """Noch in der Sperre: Zwischen Sicherung und Migration kommt nichts dazu."""
        angewendet = set(self.migrationen())
        offen = [name for name in programm_migrationen() if name not in angewendet]
        wende_an(self._db, offen)
        return offen


class Datenbank:
    def __init__(self, conninfo: str = ""):
        self.conninfo = conninfo

    def _verbinde(self):
        return psycopg.connect(self.conninfo, connect_timeout=5, row_factory=dict_row)

    def ausstehende(self) -> list[str]:
        return SpeicherInPostgres(self.conninfo).ausstehende()

    def sammlungen(self) -> list[str]:
        with self._verbinde() as db:
            return Stand(db).sammlungen()

    def migrationen(self) -> list[str]:
        with self._verbinde() as db:
            return _angewendete(db)

    def hat_daten(self) -> bool:
        with self._verbinde() as db:
            return Stand(db).hat_daten()

    @contextmanager
    def gesperrt(self) -> Iterator[Stand]:
        with self._verbinde() as db:  # eine Transaktion, endet mit dem Block
            vorhanden = _vorhandene(db)
            if unbekannt := sorted(vorhanden - set(TABELLEN) - set(_OHNE)):
                raise Abgelehnt(f"Die Datenbank hat Tabellen, die die Sicherung nicht kennt: "
                                f"{', '.join(unbekannt)}. Erst das Werkzeug anpassen.")
            _sperre(db, vorhanden)
            yield Stand(db)

    def belegt(self) -> list[str]:
        """Tabellen mit Zeilen, auch die der Schlüssel."""
        with self._verbinde() as db:
            vorhanden = _vorhandene(db) - {"migrationen"}
            return sorted(
                t for t in vorhanden
                if db.execute(sql.SQL("SELECT EXISTS (SELECT 1 FROM {}) AS da").format(
                    sql.Identifier(t))).fetchone()["da"])

    def einspielen(self, zeilen: dict[str, list[dict]], migrationen: list[str],
                   vor_abschluss: Callable[[], None]) -> None:
        """Schema, Zeilen und `vor_abschluss` in einer Transaktion: ganz oder gar nicht."""
        with self._verbinde() as db:
            angewendet = set(_angewendete(db))
            wende_an(db, [name for name in migrationen if name not in angewendet])
            _sperre(db, _vorhandene(db))
            for tabelle in TABELLEN:
                for zeile in zeilen.get(tabelle, []):
                    db.execute(sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
                        sql.Identifier(tabelle), sql.SQL(", ").join(map(sql.Identifier, zeile)),
                        sql.SQL(", ").join(sql.Placeholder() * len(zeile))), tuple(zeile.values()))
            vor_abschluss()

    def migriere(self) -> list[str]:
        return SpeicherInPostgres(self.conninfo).migriere()
