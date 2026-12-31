"""Tabellen im Speicher, feste Uhr und ein Lauf mit nachgestellten Antworten: ohne Netz."""
import contextlib
import copy
import io
import json
import os
import sqlite3
import uuid
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import kolophon_contracts as vertrag
from kolophon_lokal.regalbilder import erzeuge_kasten
from PIL import Image, ImageDraw

import nachgestellt
from kolophon_pipeline import ids, konfiguration, lauf
from kolophon_pipeline.ablage import OrdnerAblage
from kolophon_pipeline.tabellen import schluessel
from kolophon_pipeline.vorbereiten import fuer_modell

WURZEL = Path(__file__).resolve().parents[2]
CONFIG = Path(os.environ.get("KOLOPHON_REGELN") or WURZEL / "config")
SAMMLUNG = "probe"


class Speicher:
    """Wie die Tabellen in Delta: je Schema und Tabelle Zeilen nach Schlüssel."""

    def __init__(self):
        self.daten: dict[tuple[str, str], dict[tuple, dict]] = {}

    def anlegen(self, schema):
        pass

    def lesen(self, schema, tabelle):
        return copy.deepcopy(list(self.daten.get((schema, tabelle), {}).values()))

    def einfuegen(self, schema, tabelle, zeilen):
        stand = self.daten.setdefault((schema, tabelle), {})
        for z in zeilen:
            stand.setdefault(schluessel(tabelle, z), copy.deepcopy(z))

    def aendern(self, schema, tabelle, zeilen):
        stand = self.daten.setdefault((schema, tabelle), {})
        for z in zeilen:
            stand[schluessel(tabelle, z)] = copy.deepcopy(z)

    def loeschen(self, schema, tabelle, zeilen):
        for z in zeilen:
            del self.daten[(schema, tabelle)][schluessel(tabelle, z)]

    def abfragen(self, schema, sql):
        """In SQLite: Die Abfragen der Pipeline kommen mit dem aus, was auch Spark kann."""
        return in_sqlite(sql, {t: self.lesen(schema, t) for t in vertrag.tabellen()})


def in_sqlite(sql: str, tabellen: dict[str, list[dict]]) -> list[dict]:
    with contextlib.closing(sqlite3.connect(":memory:")) as db:
        db.row_factory = sqlite3.Row
        for name, zeilen in tabellen.items():
            if f"{{{name}}}" not in sql:
                continue
            spalten = [s["name"] for s in vertrag.tabelle(name)["spalten"]]
            db.execute(f"CREATE TABLE {name} ({', '.join(spalten)})")
            db.executemany(
                f"INSERT INTO {name} VALUES ({', '.join('?' * len(spalten))})",
                [[_fuer_sqlite(z[s]) for s in spalten] for z in zeilen])
        return [dict(z) for z in db.execute(sql.format(**{t: t for t in tabellen}))]


def _fuer_sqlite(wert):
    if isinstance(wert, list):
        return json.dumps(wert)
    return wert.isoformat() if isinstance(wert, datetime) else wert


class Uhr:
    """Steht, außer der Test stellt sie weiter."""

    def __init__(self):
        self.jetzt = datetime(2026, 11, 3, 12, 0, tzinfo=UTC)

    def __call__(self):
        return self.jetzt

    def weiter(self, **zeit):
        self.jetzt += timedelta(**zeit)


def baue_kasten(ordner: Path, startwert: int = 7, **maße) -> list[dict]:
    erzeuge_kasten(startwert, **maße).speichere(ordner)
    return nachgestellt.lade(ordner)


class Welt:
    """Eine Sammlung mit Ablage, Tabellen, nachgestelltem Modell und Katalogen."""

    def __init__(self, wurzel: Path, kasten: list[dict], *, speicher=None, sammlung=SAMMLUNG):
        konfig = konfiguration.laden(CONFIG, WURZEL / "prompts")
        # Der nachgestellte Katalog kennt je Titel genau eine Ausgabe: Mit dem Wert aus config/
        # wäre jedes Buch „selten“ und gesperrt (test_gold_verkauf prüft das)
        self.konfig = replace(konfig, schwellen=replace(konfig.schwellen, selten_hoechstens_treffer=0))
        self.kasten = kasten
        self.sammlung = sammlung
        self.ablage = OrdnerAblage(wurzel)
        self.speicher = speicher or Speicher()
        self.uhr = Uhr()
        self.modell = nachgestellt.Modell(kasten, self.konfig)
        self.kataloge = nachgestellt.Kataloge(kasten)
        self.ablage.anlegen(sammlung)

    def kontext(self, **anders):
        werte = dict(speicher=self.speicher, ablage=self.ablage, konfig=self.konfig,
                     modell=self.modell, abruf=self.kataloge, uhr=self.uhr, schlaf=lambda s: None)
        return lauf.kontext(self.sammlung, **(werte | anders))

    def lauf(self, nach_schritt=None, **anders):
        k = self.kontext(**anders)
        lauf.lauf(k, nach_schritt)
        return k

    def lege_ab(self, kasten=None, **angaben):
        return nachgestellt.lege_ab(self.ablage, self.sammlung, kasten or self.kasten, **angaben)

    def ereignis(self, art, daten, **angaben):
        return nachgestellt.lege_ereignis_ab(self.ablage, self.sammlung, art, daten, **angaben)

    def zeilen(self, tabelle) -> list[dict]:
        return self.speicher.lesen(self.sammlung.replace("-", "_"), tabelle)

    def stand(self) -> dict:
        return self.ablage.stand_lesen(self.sammlung)

    def abzug(self) -> dict:
        """Alle Tabellen und Dateien, zum Vergleichen."""
        tabellen = {
            name: sorted((repr(z) for z in zeilen.values()))
            for (_, name), zeilen in self.speicher.daten.items() if zeilen
        }
        ordner = self.ablage.ordner(self.sammlung)
        dateien = {
            str(p.relative_to(ordner)): p.read_bytes() for p in ordner.rglob("*") if p.is_file()
        }
        return {"tabellen": tabellen, "dateien": dateien}


def seitenbild(text: str, farbe=(230, 225, 210), *, exif: bytes | None = None,
               maße=(600, 900)) -> bytes:
    """Eine künstliche Buchseite; jeder Text ergibt ein anderes Bild."""
    bild = Image.new("RGB", maße, farbe)
    zeichner = ImageDraw.Draw(bild)
    zeichner.rectangle((20, 20, maße[0] - 20, 80), outline=(0, 0, 0), width=4)
    zeichner.text((40, 40), text, fill=(0, 0, 0))
    ablage = io.BytesIO()
    bild.save(ablage, "JPEG", quality=90, **({"exif": exif} if exif else {}))
    return ablage.getvalue()


def lege_buch_ab(welt, seiten: list[tuple[str, bytes, dict | None]], *, barcode=None,
                 exemplar=None, zeit="2026-11-01T11:00:00Z", kasten="K01") -> str:
    """Ein einzeln aufgenommenes Buch; `seiten`: (Seite, Bild, Antwort von `seite_lesen`)."""
    bilder, angaben = [], []
    for seite, inhalt, antwort in seiten:
        bilder.append({"inhalt": inhalt, "boden": 1, "name": seite, "ruecken": []})
        angaben.append({"seite": seite} | ({"barcode": barcode} if seite == "rueckseite" else {}))
        if antwort is not None:
            welt.modell.seiten[ids.sha256(fuer_modell(inhalt, welt.konfig))] = antwort
    aufnahme = str(uuid.uuid5(uuid.NAMESPACE_OID, f"buch:{zeit}:{kasten}"))
    nachgestellt.lege_ab(welt.ablage, welt.sammlung, bilder, aufnahme=aufnahme, art="buch",
                         standort={"raum": "Keller", "kasten": kasten, "boden": None}, zeit=zeit,
                         angaben=angaben)
    if exemplar:
        datei = welt.ablage.ordner(welt.sammlung) / "eingang" / f"{aufnahme}.json"
        inhalt = json.loads(datei.read_text()) | {"exemplar": exemplar}
        datei.write_text(json.dumps(inhalt))
    return aufnahme


def seite(**werte) -> dict:
    leer = {"titel": None, "autoren": [], "verlag": None, "auflage": None, "erscheinungsjahr": None,
            "druckjahr": None, "isbn_text": None, "widmung_handschriftlich": False, "sprache": None}
    return leer | werte
