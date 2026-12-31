"""Was eine Sammlung ausmacht, zum Vergleichen: Tabellen, Datenbank, Dateien, Antworten."""
import hashlib
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

from .app import App

_DATENBANK = {"sammlungen": "kennung", "aufnahmen": "sammlung", "bilder": "sammlung",
              "ereignisse": "sammlung"}


def tabellen(spark, katalog: str, sammlung: str) -> dict[str, list[str]]:
    schema = f"{katalog}.{sammlung.replace('-', '_')}"
    namen = [z.tableName for z in spark.sql(f"SHOW TABLES IN {schema}").collect()
             if not z.isTemporary]
    return {n: sorted(repr(z.asDict(recursive=True)) for z in spark.table(f"{schema}.{n}").collect())
            for n in sorted(namen)}


def datenbank(umgebung: dict[str, str], sammlung: str) -> dict[str, list[str]]:
    with psycopg.connect(host=umgebung["PGHOST"], port=umgebung["PGPORT"], user=umgebung["PGUSER"],
                         dbname=umgebung["PGDATABASE"], passfile=umgebung["PGPASSFILE"],
                         row_factory=dict_row) as db:
        return {
            tabelle: sorted(repr(sorted(z.items())) for z in db.execute(
                f"SELECT * FROM {tabelle} WHERE {spalte} = %s", (sammlung,)).fetchall())
            for tabelle, spalte in _DATENBANK.items()}


def dateien(ordner: Path) -> dict[str, str]:
    """Alle sichtbaren Dateien mit ihrer Prüfsumme. Verstecktes sind Sperren."""
    return {
        str(p.relative_to(ordner)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(ordner.rglob("*"))
        if p.is_file() and not any(t.startswith(".") for t in p.relative_to(ordner).parts)}


def antworten(app: App, aufnahmen: list, summen: list[str]) -> dict:
    """Alles, was die Apps lesen können."""
    ergebnis = {pfad: app.hole(pfad) for pfad in (
        "/v1/info", "/v1/verkauf/listen", "/v1/verkauf/besondere", "/v1/verkauf/kennzahlen")}
    ergebnis["vorschlaege"] = app.vorschlaege()
    for pfad in ("/v1/results", "/v1/changes"):
        ergebnis[pfad] = app.alle(pfad, "eintraege", "naechste", "since")
    for aufnahme in aufnahmen:
        ergebnis[aufnahme.nummer] = app.stand(aufnahme)
    for summe in sorted(summen):
        for groesse in ("klein", "gross", "original"):
            status, inhalt = app.roh("GET", f"/v1/images/{summe}?groesse={groesse}")
            ergebnis[f"{summe}/{groesse}"] = (status, hashlib.sha256(inhalt).hexdigest())
    return ergebnis


def unterschiede(vorher: dict, nachher: dict) -> list[str]:
    """Nur die Namen, die abweichen."""
    return sorted(str(n) for n in vorher.keys() | nachher.keys() if vorher.get(n) != nachher.get(n))
