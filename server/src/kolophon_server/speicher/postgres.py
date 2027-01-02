"""Eigene Daten in PostgreSQL. Ohne Angaben gelten PGHOST, PGDATABASE und so weiter.

Jeder Zugriff nimmt seine eigene Verbindung: Die API läuft in mehreren Threads, und für
wenige Geräte braucht es keinen Vorrat. Ein Stapel Ereignisse teilt sich eine (`buendel`).
"""
import json
import threading
from contextlib import contextmanager
from dataclasses import astuple
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

from . import Aufnahme, Bild, DatenVorhanden, Ereignis, Sammlung, Schluessel

MIGRATIONEN = Path(__file__).parent / "migrationen"
_SPERRE = 4_711_001  # pg_advisory_xact_lock: nur eine Migration zugleich
_SCHLUESSEL = "id, sammlung, name, angelegt, geraet, gesperrt"


class SpeicherInPostgres:
    def __init__(self, conninfo: str = ""):
        self.conninfo = conninfo
        self._lokal = threading.local()  # die Verbindung eines Bündels, je Faden

    def _neu(self, **mehr) -> psycopg.Connection:
        return psycopg.connect(self.conninfo, connect_timeout=5, row_factory=dict_row, **mehr)

    @contextmanager
    def _verbinde(self):
        offen = getattr(self._lokal, "db", None)
        if offen is not None:
            yield offen
            return
        with self._neu() as db:
            yield db

    @contextmanager
    def buendel(self):
        # autocommit: Was angenommen ist, bleibt, auch wenn der Stapel abbricht
        with self._neu(autocommit=True) as db:
            self._lokal.db = db
            try:
                yield
            finally:
                self._lokal.db = None

    def _zeilen(self, sql: str, *werte) -> list[dict]:
        with self._verbinde() as db:
            return db.execute(sql, werte).fetchall()

    def _zeile(self, sql: str, *werte) -> dict | None:
        with self._verbinde() as db:
            return db.execute(sql, werte).fetchone()

    def _schreibe(self, sql: str, *werte) -> int:
        with self._verbinde() as db:
            return db.execute(sql, werte).rowcount

    # --- Migrationen ---

    def ausstehende(self) -> list[str]:
        with self._verbinde() as db:
            return ausstehende_migrationen(db)

    def migrationsstand(self) -> dict:
        """Nur lesend: was ansteht, was die Datenbank schon weiter ist als dieses Programm, welche
        Sammlungen es gibt und ob Daten da sind."""
        with self._neu() as db:
            db.read_only = True
            angewendet = _angewendete_migrationen(db)
            sammlungen = []
            if db.execute("SELECT to_regclass('sammlungen') IS NOT NULL AS da").fetchone()["da"]:
                sammlungen = [z["kennung"] for z in db.execute(
                    'SELECT kennung FROM sammlungen ORDER BY kennung COLLATE "C"').fetchall()]
            return {
                "offen": ausstehende_migrationen(db),
                "zu_neu": sorted(angewendet - {p.name for p in MIGRATIONEN.glob("*.sql")}),
                "sammlungen": sammlungen,
                "daten": hat_daten(db),
            }

    def migriere(self, nur_ohne_daten: bool = False) -> list[str]:
        """Wendet an, was fehlt, alles in einer Transaktion. Ein zweiter Lauf tut nichts."""
        with self._verbinde() as db:
            db.execute("SELECT pg_advisory_xact_lock(%s)", (_SPERRE,))
            offen = ausstehende_migrationen(db)
            if offen and nur_ohne_daten and hat_daten(db, sperren=True):
                raise DatenVorhanden
            wende_an(db, offen)
        return offen

    # --- Sammlungen und Schlüssel ---

    def sammlung_anlegen(self, sammlung: Sammlung) -> bool:
        return self._schreibe("INSERT INTO sammlungen (kennung, name, zweck) VALUES (%s, %s, %s) "
                              "ON CONFLICT DO NOTHING", *astuple(sammlung)) == 1

    def sammlung(self, kennung):
        zeile = self._zeile("SELECT kennung, name, zweck FROM sammlungen WHERE kennung = %s", kennung)
        return zeile and Sammlung(**zeile)

    def sammlungen(self):
        zeilen = self._zeilen('SELECT kennung, name, zweck FROM sammlungen ORDER BY kennung COLLATE "C"')
        return [Sammlung(**z) for z in zeilen]

    def schluessel_anlegen(self, schluessel: Schluessel, hashwert: str):
        self._schreibe(f"INSERT INTO schluessel ({_SCHLUESSEL}, hash) VALUES (%s, %s, %s, %s, %s, %s, %s)",
                       *astuple(schluessel), hashwert)

    def schluessel_nach_hash(self, hashwert):
        zeile = self._zeile(f"SELECT {_SCHLUESSEL} FROM schluessel WHERE hash = %s", hashwert)
        return zeile and Schluessel(**zeile)

    def schluessel_liste(self, sammlung=None):
        zeilen = self._zeilen(
            f"SELECT {_SCHLUESSEL} FROM schluessel WHERE %s::text IS NULL OR sammlung = %s "
            'ORDER BY sammlung COLLATE "C", angelegt, id', sammlung, sammlung)
        return [Schluessel(**z) for z in zeilen]

    def schluessel_sperren(self, kennung):
        return self._schreibe("UPDATE schluessel SET gesperrt = true WHERE id = %s", kennung) == 1

    def geraet_binden(self, kennung, geraet):
        return self._zeile("UPDATE schluessel SET geraet = COALESCE(geraet, %s) WHERE id = %s "
                           "RETURNING geraet", geraet, kennung)["geraet"]

    # --- Aufnahmen und Bilder ---

    def aufnahme(self, sammlung, aufnahme):
        zeile = self._zeile("SELECT aufnahme, inhalt, abschluss, fertig FROM aufnahmen "
                            "WHERE sammlung = %s AND aufnahme = %s", sammlung, aufnahme)
        return zeile and _aufnahme(zeile)

    def aufnahme_anlegen(self, sammlung, aufnahme, inhalt):
        self._schreibe("INSERT INTO aufnahmen (sammlung, aufnahme, inhalt) VALUES (%s, %s, %s) "
                       "ON CONFLICT DO NOTHING", sammlung, aufnahme, json.dumps(inhalt))
        return self.aufnahme(sammlung, aufnahme)

    def bild(self, sammlung, bild):
        zeile = self._zeile("SELECT bild, aufnahme, sha256, endung FROM bilder "
                            "WHERE sammlung = %s AND bild = %s", sammlung, bild)
        return zeile and Bild(**zeile)

    def bilder(self, sammlung, aufnahme):
        zeilen = self._zeilen("SELECT bild, aufnahme, sha256, endung FROM bilder "
                              'WHERE sammlung = %s AND aufnahme = %s ORDER BY bild COLLATE "C"',
                              sammlung, aufnahme)
        return [Bild(**z) for z in zeilen]

    def bild_anlegen(self, sammlung, bild: Bild):
        self._schreibe("INSERT INTO bilder (sammlung, bild, aufnahme, sha256, endung) "
                       "VALUES (%s, %s, %s, %s, %s) ON CONFLICT DO NOTHING", sammlung, *astuple(bild))
        return self.bild(sammlung, bild.bild)

    def abschluss_vormerken(self, sammlung, aufnahme, abschluss):
        zeile = self._zeile(
            "UPDATE aufnahmen SET abschluss = COALESCE(abschluss, %s) "
            "WHERE sammlung = %s AND aufnahme = %s RETURNING aufnahme, inhalt, abschluss, fertig",
            json.dumps(abschluss), sammlung, aufnahme)
        return _aufnahme(zeile)

    def abschluss_fertig(self, sammlung, aufnahme):
        self._schreibe("UPDATE aufnahmen SET fertig = true WHERE sammlung = %s AND aufnahme = %s",
                       sammlung, aufnahme)

    def nachfotos(self, sammlung):
        zeilen = self._zeilen("SELECT aufnahme, inhalt FROM aufnahmen "
                              'WHERE sammlung = %s AND fertig ORDER BY aufnahme COLLATE "C"',
                              sammlung)
        return [(z["aufnahme"], exemplar) for z in zeilen
                if (exemplar := json.loads(z["inhalt"]).get("exemplar"))]

    # --- Ereignisse ---

    def ereignis(self, sammlung, kennung):
        zeile = self._zeile("SELECT kennung, inhalt, empfangen FROM ereignisse "
                            "WHERE sammlung = %s AND kennung = %s", sammlung, kennung)
        return zeile and _ereignis(zeile)

    def ereignis_anlegen(self, sammlung, ereignis: Ereignis):
        neu = self._schreibe(
            "INSERT INTO ereignisse (sammlung, kennung, art, inhalt, empfangen) "
            "VALUES (%s, %s, %s, %s, %s) ON CONFLICT DO NOTHING", sammlung, ereignis.kennung,
            ereignis.inhalt["art"], json.dumps(ereignis.inhalt), ereignis.empfangen) == 1
        return self.ereignis(sammlung, ereignis.kennung), neu

    def ereignisse(self, sammlung, arten):
        zeilen = self._zeilen(
            "SELECT kennung, inhalt, empfangen FROM ereignisse "
            'WHERE sammlung = %s AND art = ANY(%s) ORDER BY kennung COLLATE "C"',
            sammlung, list(arten))
        return [_ereignis(z) for z in zeilen]


def wende_an(db, namen: list[str]) -> None:
    """Die genannten Migrationen in der Transaktion des Aufrufers (auch für sicherung/)."""
    db.execute("CREATE TABLE IF NOT EXISTS migrationen ("
               "name text PRIMARY KEY, angewendet timestamptz NOT NULL DEFAULT now())")
    for name in namen:
        db.execute((MIGRATIONEN / name).read_text(encoding="utf-8"))
        db.execute("INSERT INTO migrationen (name) VALUES (%s)", (name,))


def hat_daten(db, sperren: bool = False) -> bool:
    """Aufnahmen oder Ereignisse (auch für sicherung/). Mit `sperren` kommt bis zum Ende der
    Transaktion des Aufrufers nichts dazu."""
    tabellen = [t for t in ("aufnahmen", "ereignisse")
                if db.execute("SELECT to_regclass(%s) IS NOT NULL AS da", (t,)).fetchone()["da"]]
    if sperren and tabellen:
        db.execute(f"LOCK TABLE {', '.join(tabellen)} IN SHARE MODE")
    return any(db.execute(f"SELECT EXISTS (SELECT 1 FROM {t}) AS da").fetchone()["da"] for t in tabellen)


def _angewendete_migrationen(db) -> set[str]:
    if db.execute("SELECT to_regclass('migrationen') IS NOT NULL AS da").fetchone()["da"]:
        return {z["name"] for z in db.execute("SELECT name FROM migrationen").fetchall()}
    return set()


def ausstehende_migrationen(db) -> list[str]:
    angewendet = _angewendete_migrationen(db)
    return sorted(p.name for p in MIGRATIONEN.glob("*.sql") if p.name not in angewendet)


def _aufnahme(zeile: dict) -> Aufnahme:
    abschluss = zeile["abschluss"]
    return Aufnahme(zeile["aufnahme"], json.loads(zeile["inhalt"]),
                    None if abschluss is None else json.loads(abschluss), zeile["fertig"])


def _ereignis(zeile: dict) -> Ereignis:
    return Ereignis(zeile["kennung"], json.loads(zeile["inhalt"]), zeile["empfangen"])
