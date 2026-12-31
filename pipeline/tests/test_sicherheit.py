"""Was von außen kommt, bricht keinen Lauf ab und bringt Schlüssel und Werte nicht weiter."""
import email.message
import http.client
import io
import json
import os
import struct
import subprocess
import sys
import time
import urllib.request
import urllib.response

import pytest
from PIL import Image

from hilfen import CONFIG, WURZEL, Speicher, Uhr, Welt, lege_buch_ab, seite, seitenbild
from kolophon_pipeline import ausgaben, bilder, cli, konfiguration
from kolophon_pipeline.kataloge import KatalogDienst, netz
from kolophon_pipeline.kataloge.basis import Suche, text
from kolophon_pipeline.kataloge.bnf import Bnf
from kolophon_pipeline.mistral import Mistral, lies_antwort
from kolophon_pipeline.modell import Anfrage, Antwort, ModellLehntAb, ModellNichtErreichbar
from kolophon_pipeline.tabellen import Tabellen

ANFRAGE = Anfrage(aufgabe="ruecken_lesen", modell="erfunden-1", prompt="Lies.",
                  schema={}, ausgabe_token_hoechstens=10)


def _konfig():
    return konfiguration.laden(CONFIG, WURZEL / "prompts")


# --- Weiterleitungen ---

def _leitet_weiter(monkeypatch, ziel: str, gesehen: list) -> None:
    """Jede Verbindung wird mit 302 beantwortet; `gesehen` nennt Adresse und Köpfe."""

    def https_open(self, sendung):
        gesehen.append((sendung.full_url, {**sendung.headers, **sendung.unredirected_hdrs}))
        kopf = email.message.Message()
        kopf["Location"] = ziel
        code = 302 if len(gesehen) == 1 else 200
        antwort = urllib.response.addinfourl(io.BytesIO(b"{}"), kopf, sendung.full_url, code)
        antwort.msg = "Found"
        return antwort

    monkeypatch.setattr(urllib.request.HTTPSHandler, "https_open", https_open)


@pytest.mark.parametrize("ziel", [
    "https://anderswo.example.invalid/x", "http://api.example.invalid/x", "https://api.example.invalid/x",
])
def test_mistral_folgt_keiner_weiterleitung(monkeypatch, ziel):
    gesehen = []
    _leitet_weiter(monkeypatch, ziel, gesehen)
    with pytest.raises(ModellNichtErreichbar):
        Mistral("https://api.example.invalid/v1", "nur-ein-testwert", 5).frage(ANFRAGE)
    assert [adresse for adresse, _ in gesehen] == ["https://api.example.invalid/v1"]


@pytest.mark.parametrize("ziel", ["https://anderswo.example.invalid/x", "http://katalog.example.invalid/x"])
def test_katalog_folgt_keiner_weiterleitung_hinaus(monkeypatch, ziel):
    gesehen = []
    _leitet_weiter(monkeypatch, ziel, gesehen)
    assert netz.abrufer("test/1", 5)("https://katalog.example.invalid/a") == (302, "")
    assert len(gesehen) == 1


def test_katalog_folgt_auf_demselben_rechner(monkeypatch):
    gesehen = []
    _leitet_weiter(monkeypatch, "https://katalog.example.invalid/b", gesehen)
    assert netz.abrufer("test/1", 5)("https://katalog.example.invalid/a") == (200, "{}")
    assert [a for a, _ in gesehen][-1] == "https://katalog.example.invalid/b"


# --- Abgerissene und unsinnige Antworten ---

class _Abgerissen(io.BytesIO):
    status = 200

    def read(self, *args):
        raise http.client.IncompleteRead(b"")


def test_abgerissene_antwort_gilt_als_abgerechnet(monkeypatch):
    monkeypatch.setattr(urllib.request.OpenerDirector, "open", lambda *a, **kw: _Abgerissen())
    with pytest.raises(ModellNichtErreichbar) as gefangen:
        Mistral("https://api.example.invalid/v1", "x", 5).frage(ANFRAGE)
    assert gefangen.value.abgerechnet
    with pytest.raises(netz.KatalogNichtErreichbar):
        netz.abrufer("test/1", 5)("https://katalog.example.invalid/a")


@pytest.mark.parametrize("token", ['"viele"', "-5", "1.5", "true", "1" + "0" * 30, "null"])
def test_token_die_keine_sind(token):
    roh = ('{"choices": [{"message": {"content": "{}"}}], "usage": '
           f'{{"prompt_tokens": {token}, "completion_tokens": 3}}}}').encode()
    antwort = lies_antwort(roh)
    assert (antwort.inhalt, antwort.eingabe_token, antwort.ausgabe_token) == ("{}", None, 3)


def test_tief_verschachtelte_antwort_ist_leer():
    assert lies_antwort(b"[" * 100_000).inhalt is None


# --- Formal gültige Antworten ---

@pytest.mark.parametrize("aufgabe, alt, neu", [
    ("buchruecken_finden", '"boden": 1', '"boden": 1000000000000'),
    ("buchruecken_finden", '"winkel": 0', '"winkel": NaN'),
    ("buchruecken_finden", '"winkel": 0', '"winkel": Infinity'),
    ("buchruecken_finden", '"boden": 1', '"boden": 1.0'),
    ("ruecken_lesen", '"verlag": null', '"verlag": "Ver\\ud800lag"'),
    ("ruecken_lesen", '"verlag": null', '"verlag": "Ver\ud800lag"'),
], ids=["boden-riesig", "nan", "unendlich", "boden-1.0", "surrogat-im-wert", "surrogat-roh"])
def test_seltsame_antwort_haelt_keinen_lauf_auf(welt, aufgabe, alt, neu):
    welt.lege_ab()
    echtes, gesehen = welt.modell.frage, set()

    def frage(anfrage):
        """Zu jedem Bild zuerst die seltsame Antwort, bei einer Wiederholung die richtige."""
        antwort = echtes(anfrage)
        if anfrage.aufgabe != aufgabe or anfrage.bild in gesehen:
            return antwort
        gesehen.add(anfrage.bild)
        assert alt in antwort.inhalt
        return Antwort(antwort.inhalt.replace(alt, neu), 1000, 100)

    welt.modell.frage = frage
    welt.lauf()
    welt.lauf()
    assert gesehen
    for z in welt.zeilen("ki_antworten"):
        (z["rohantwort"] or "").encode()  # alles lässt sich speichern
    assert welt.zeilen("exemplare")
    for z in welt.zeilen("exemplare"):
        json.dumps(z, ensure_ascii=False, default=str).encode()


def test_index_als_kommazahl_waehlt_die_ausgabe(welt):
    welt.lege_ab()
    echtes = welt.modell.frage

    def frage(anfrage):
        antwort = echtes(anfrage)
        if anfrage.aufgabe != "ausgabe_waehlen":
            return antwort
        return Antwort(antwort.inhalt.replace('"index": 0', '"index": 0.0'), 1000, 100)

    welt.modell.frage = frage
    welt.lauf()
    welt.lauf()
    assert welt.zeilen("exemplare")


def test_surrogat_aus_einem_katalog_wird_entfernt():
    assert text("Er\ud800funden") == "Erfunden"


# --- Bilder ---

def _jpeg_mit_exif() -> bytes:
    """Gedrehtes JFIF, dessen Ausrichtung sich nicht zurückschreiben lässt (struct.error)."""
    eintraege = [struct.pack(">HHI", 0x0112, 3, 1) + b"\x00\x06\x00\x00",
                 struct.pack(">HHI", 0x0100, 2, 4) + b"abc\x00"]
    exif = (b"Exif\x00\x00MM\x00*\x00\x00\x00\x08" + struct.pack(">H", len(eintraege))
            + b"".join(eintraege) + bytes(4))
    ablage = io.BytesIO()
    Image.new("RGB", (40, 30)).save(ablage, "JPEG", exif=exif)
    return ablage.getvalue()


def _png(stelle: int, ersatz: bytes) -> bytes:
    ablage = io.BytesIO()
    Image.new("RGB", (40, 30), (200, 10, 10)).save(ablage, "PNG")
    daten = bytearray(ablage.getvalue())
    start = daten.find(b"IDAT") + stelle
    daten[start:start + len(ersatz)] = ersatz
    return bytes(daten)


def _breit() -> bytes:
    ablage = io.BytesIO()
    Image.new("L", (40_000, 2)).save(ablage, "PNG")
    return ablage.getvalue()


@pytest.mark.parametrize("inhalt", [
    _jpeg_mit_exif(), _png(-4, struct.pack(">I", 5)), _png(8, b"\xff\xff"), _breit(),
], ids=["exif", "png-laenge", "png-daten", "zu-breit"])
def test_kaputtes_bild_ist_unlesbar_und_haelt_nichts_auf(welt, inhalt):
    with pytest.raises(bilder.BildUnlesbar):
        bilder.oeffnen(inhalt, 60_000_000)
    lege_buch_ab(welt, [("vorderseite", inhalt, None)])
    welt.lauf()
    welt.lauf()
    assert [(z["stand"], z["fehler"]) for z in welt.zeilen("auftraege")] == [
        ("fehlgeschlagen", "bild_unlesbar")]


# --- Kataloge ---

def test_bnf_klammern_brauchen_keine_quadratische_zeit():
    eintrag = f"Name{' ' * 200_000}x"
    antwort = (
        '<r:searchRetrieveResponse xmlns:r="http://www.loc.gov/zing/srw/" '
        'xmlns:dc="http://purl.org/dc/elements/1.1/"><r:recordData>'
        f"<dc:publisher>{eintrag}</dc:publisher><dc:title>T (1)</dc:title>"
        "</r:recordData></r:searchRetrieveResponse>")
    beginn = time.perf_counter()
    (satz,) = Bnf().lies(antwort)
    assert time.perf_counter() - beginn < 5  # mit dem quadratischen Ausdruck Minuten
    assert satz["verlag"].startswith("Name")


def test_hoechstens_so_viele_treffer_wie_erbeten():
    docs = [{"title": f"T{i}", "editions": {"docs": [{"key": f"/books/OL{i}M", "title": f"T{i}"}]}}
            for i in range(40)]
    konfig = _konfig()
    dienst = KatalogDienst(Tabellen(Speicher(), "probe"), konfig.kataloge,
                           lambda url: (200, json.dumps({"docs": docs})), Uhr(), schlaf=lambda s: None)
    treffer = dienst.frage("openlibrary", Suche(titel="T"))
    assert len(treffer.saetze) == konfig.kataloge["treffer_hoechstens"]


def test_text_fuer_die_wahl_bleibt_unter_der_token_grenze():
    konfig = _konfig()
    lang = "ü" * 500
    kandidaten = tuple(
        {"autoren": [lang] * 100, "titel": lang, "verlag": lang, "auflage": lang,
         "erscheinungsjahr": 1999, "isbn": "9783000000010", "sprache": "de", "ausgabe": str(i)}
        for i in range(konfig.kataloge["treffer_hoechstens"]))
    text_ = ausgaben._auswahltext(
        {"titel": lang, "autor": lang, "verlag": lang, "sprache": "de", "isbn": None}, kandidaten,
        konfig.ki["aufgaben"]["ausgabe_waehlen"])
    grenze = konfig.ki["aufgaben"]["ausgabe_waehlen"]["eingabe_token_hoechstens"]
    assert len(text_) + len(konfig.prompts["ausgabe_waehlen"].text) < grenze


def test_fehlschlaege_zaehlen_je_tag():
    speicher, abrufe, uhr = Speicher(), [], Uhr()
    konfig = _konfig()

    def kaputt(url):
        abrufe.append(url)
        return 503, ""

    def lauf():
        dienst = KatalogDienst(Tabellen(speicher, "probe"), konfig.kataloge, kaputt, uhr,
                               schlaf=lambda s: None)
        dienst.frage("openlibrary", Suche(titel="a"))
        dienst.spuelen()

    for _ in range(5):
        lauf()
    assert len(abrufe) == konfig.kataloge["versuche_je_tag"]
    uhr.weiter(days=1)
    lauf()
    assert len(abrufe) == konfig.kataloge["versuche_je_tag"] + 2  # mit einer Wiederholung
    nummern = [z["katalogantwort"] for z in speicher.lesen("probe", "katalogantworten")]
    assert len(set(nummern)) == len(nummern) == len(abrufe)


# --- Abgelehnte Anfragen ---

def _lehnt_ab(welt, welche):
    """`welche(anfrage)` wird abgelehnt; zurück die Anfragen ans Finden."""
    echtes, gefragt = welt.modell.frage, []

    def frage(anfrage):
        if anfrage.aufgabe == "buchruecken_finden":
            gefragt.append(anfrage.bild)
        if welche(anfrage):
            raise ModellLehntAb("HTTP 422")
        return echtes(anfrage)

    welt.modell.frage = frage
    return gefragt


def _staende(welt):
    return sorted((z["stand"], z["fehler"]) for z in welt.zeilen("auftraege"))


def test_zwei_verschiedene_ablehnungen_halten_die_aufgabe_an(tmp_path, kasten_vorlage):
    """Dann liegt es wohl an der Form der Anfrage: kein Foto wird deswegen aufgegeben."""
    welt = Welt(tmp_path / "ablage", kasten_vorlage)
    welt.lege_ab()
    echtes = welt.modell.frage
    gefragt = _lehnt_ab(welt, lambda a: a.aufgabe == "buchruecken_finden")
    for i in range(1, 4):
        welt.lauf()
        welt.uhr.weiter(minutes=1)
        assert len(gefragt) == 2 * i, "je Lauf zwei Eingaben, dann Ruhe"
        # Zuerst kommt, was noch nicht abgelehnt wurde
        assert len(set(gefragt)) == min(2 * i, len(kasten_vorlage))
    assert set(_staende(welt)) == {("wartet", "ki_nicht_erreichbar")}
    welt.modell.frage = echtes
    welt.lauf()
    assert {s for s, _ in _staende(welt)} == {"verarbeitet"}


def test_nach_einer_ablehnung_geht_es_mit_der_naechsten_eingabe_weiter(tmp_path, kasten_vorlage):
    welt = Welt(tmp_path / "ablage", kasten_vorlage)
    welt.lege_ab()
    erstes = []

    def das_erste_bild(anfrage):
        if anfrage.aufgabe != "buchruecken_finden":
            return False
        erstes.append(anfrage.bild) if not erstes else None
        return anfrage.bild == erstes[0]

    gefragt = _lehnt_ab(welt, das_erste_bild)
    welt.lauf()
    assert len(gefragt) == len(kasten_vorlage) == len(set(gefragt)), "jedes Bild genau einmal"
    assert _staende(welt).count(("wartet", "ki_nicht_erreichbar")) == 1
    assert _staende(welt).count(("verarbeitet", None)) == len(kasten_vorlage) - 1

    # Jetzt gibt es brauchbare Antworten: Die Ablehnungen dieses Bilds zählen wie jede andere
    welt.uhr.weiter(minutes=1)
    welt.lauf()
    assert _staende(welt).count(("fehlgeschlagen", "ki_antwort_ungueltig")) == 1
    assert len(gefragt) == len(kasten_vorlage) + 2


@pytest.mark.parametrize("aufgabe", ["buchruecken_finden", "ruecken_lesen", "seite_lesen"])
def test_zwei_dauerhaft_abgelehnte_erste_eingaben_halten_den_rest_nicht_auf(
        tmp_path, kasten_vorlage, aufgabe):
    welt = Welt(tmp_path / "ablage", kasten_vorlage)
    if aufgabe == "seite_lesen":
        lege_buch_ab(welt, [(s, seitenbild(s), seite(titel="Gelesen"))
                            for s in ("vorderseite", "rueckseite", "impressum", "ruecken")])
    else:
        welt.lege_ab()
    abgelehnt, echtes, beantwortet = [], welt.modell.frage, []

    def frage(anfrage):
        if anfrage.aufgabe != aufgabe:
            return echtes(anfrage)
        if len(abgelehnt) < 2 and anfrage.bild not in abgelehnt:
            abgelehnt.append(anfrage.bild)
        if anfrage.bild in abgelehnt:
            raise ModellLehntAb("HTTP 422")
        beantwortet.append(anfrage.bild)
        return echtes(anfrage)

    welt.modell.frage = frage
    welt.lauf()
    assert len(abgelehnt) == 2 and not beantwortet
    welt.uhr.weiter(minutes=1)
    welt.lauf()
    assert beantwortet


# --- Protokoll von pyspark ---

PRUEFUNG = """
import logging
from kolophon_pipeline.speicher_spark import ohne_werte_im_protokoll
ohne_werte_im_protokoll()
from pyspark.sql.connect.logging import logger
print(logger.isEnabledFor(logging.CRITICAL))
"""


def test_pyspark_protokolliert_auch_mit_stufe_keine_werte():
    umgebung = os.environ | {"SPARK_CONNECT_LOG_LEVEL": "debug"}
    lauf = subprocess.run([sys.executable, "-c", PRUEFUNG], env=umgebung, capture_output=True,
                          text=True)
    assert lauf.stdout.strip() == "False", lauf.stderr[-2000:]


def test_protokoll_ist_vor_dem_aufbau_der_sitzung_aus(monkeypatch):
    from pyspark.logger import PySparkLogger
    from pyspark.sql import SparkSession

    logger = PySparkLogger.getLogger("pyspark.sql.connect.logging")
    monkeypatch.setattr(logger, "disabled", False)
    beim_aufbau = []
    monkeypatch.setattr(type(SparkSession.builder), "getOrCreate",
                        lambda self: beim_aufbau.append(logger.disabled))
    cli._speicher("kolophon_test")
    assert beim_aufbau == [True]


@pytest.mark.parametrize("pfad, ausgeschlossen", [
    ("besondere.toml", True), ("besondere.eigene.toml", True), ("config/besondere-kopie.toml", True),
    ("pipeline/besondere.toml", True), ("config/besondere.toml", False),
])
def test_eigene_listen_landen_nicht_im_repository(pfad, ausgeschlossen):
    """S4: auch nicht, wenn eine Kopie außerhalb von data/ liegt."""
    lauf = subprocess.run(
        ["git", "-c", "core.excludesFile=/dev/null", "check-ignore", "-q", "--no-index", pfad], cwd=WURZEL)
    assert (lauf.returncode == 0) is ausgeschlossen
