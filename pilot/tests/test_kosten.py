"""Vor dem Start: geschätzte Kosten, und ohne ausdrückliche Bestätigung kein Aufruf."""
import os
import tomllib
from pathlib import Path

import pytest

from conftest import WURZEL
from kolophon_pilot import cli, schaetzung

KI = {
    "preis_eingabe_usd_je_million": 1.0, "preis_ausgabe_usd_je_million": 10.0, "tageslimit_usd": 2.0,
    "ungueltige_antworten_hoechstens": 2,
    "aufgaben": {
        "buchruecken_finden": {"eingabe_token_hoechstens": 2000, "ausgabe_token_hoechstens": 800},
        "ruecken_lesen": {"eingabe_token_hoechstens": 600, "ausgabe_token_hoechstens": 60},
        "seite_lesen": {"eingabe_token_hoechstens": 9999999, "ausgabe_token_hoechstens": 9999999},
    },
}
PILOT = {
    "ruecken_je_foto": 20,
    "schaetzung": {
        "buchruecken_finden": {"je": "foto", "eingabe_token": 1000, "ausgabe_token": 400},
        "ruecken_lesen": {"je": "ruecken", "eingabe_token": 300, "ausgabe_token": 30, "hoechstens_mal": 2},
        "seite_lesen": {"je": "nie"},
    },
}


def test_schaetzung_aus_fotos_ruecken_und_preisen():
    s = schaetzung.schaetze(3, KI, PILOT)
    assert (s.fotos, s.ruecken, s.tageslimit_usd) == (3, 60, 2.0)
    # 3 × (1000 + 4000) + 60 × (300 + 300) Millionstel
    assert s.erwartet_usd == pytest.approx(0.051)
    # Jeder Aufruf darf einmal wiederholt werden: 2 × (3 × (2000 + 8000) + 60 × 2 × (600 + 600))
    assert s.hoechstens_usd == pytest.approx(0.348)


def test_eine_unbekannte_aufgabe_zaehlt_je_ruecken_mit_ihrer_grenze():
    ki = KI | {"aufgaben": KI["aufgaben"] | {
        "neu": {"eingabe_token_hoechstens": 100, "ausgabe_token_hoechstens": 10}}}
    ohne, mit = schaetzung.schaetze(3, KI, PILOT), schaetzung.schaetze(3, ki, PILOT)
    assert mit.erwartet_usd - ohne.erwartet_usd == pytest.approx(60 * 0.0002)
    assert mit.hoechstens_usd - ohne.hoechstens_usd == pytest.approx(2 * 60 * 0.0002)


def test_ohne_eigenes_tageslimit_gilt_das_des_anbieters():
    ki = KI | {"modell": "m", "tageslimit_usd": float("inf")}
    text = schaetzung.text(schaetzung.schaetze(3000, ki, PILOT), ki)
    assert "Kein eigenes Tageslimit" in text and "Anbieter" in text
    assert "inf " not in text and "am nächsten Tag" not in text


def eigene_annahmen():
    """Eine eigene pilot.toml neben der kopierten ki.toml; weitere Aufgaben darin fallen nie an."""
    ordner = Path(os.environ["KOLOPHON_REGELN"])
    zaehlt = {"buchruecken_finden": ("foto", 5000), "ruecken_lesen": ("ruecken", 1000),
              "ausgabe_waehlen": ("ruecken", 500)}
    text = "ruecken_je_foto = 10\nzurueckgehalten_anteil = 0.3\n"
    for aufgabe in tomllib.loads((ordner / "ki.toml").read_text())["aufgaben"]:
        je, token = zaehlt.get(aufgabe, ("nie", 0))
        text += f'[schaetzung.{aufgabe}]\nje = "{je}"\neingabe_token = {token}\n'
    (ordner / "pilot.toml").write_text(text)


def test_nur_schaetzen_nennt_kosten_und_limit_ohne_etwas_zu_tun(welt, testkasten, capsys, regeln):
    # Eigene Preise: Der Betrag folgt aus ihnen, nicht aus config/
    regeln("ki.toml", "preis_eingabe_usd_je_million = 0.70", "preis_eingabe_usd_je_million = 10.0")
    regeln("ki.toml", "preis_ausgabe_usd_je_million = 2.10", "preis_ausgabe_usd_je_million = 0.0")
    regeln("ki.toml", "tageslimit_usd = inf", "tageslimit_usd = 3.5")
    eigene_annahmen()
    welt.bereit = lambda: pytest.fail("Zum Schätzen braucht es keine Umgebung")
    assert welt.befehl("einlesen", testkasten[0], "--nur-schaetzen") == 0
    text = capsys.readouterr().out
    # Nur Eingabe zählt: 6 × 5000 + 60 × (1000 + 500) Token zu 10 US-Dollar je Million
    for teil in ("6 Fotos", "60 Buchrücken", "KI-Kosten: 1,20 US-Dollar", "Tageslimit 3,50"):
        assert teil in text, teil
    assert not welt.dateien() and not welt.aufrufe and not welt.laeufe and not welt.fragen


@pytest.mark.parametrize("antwort", ["nein", "", "j", "vielleicht", None])
def test_ohne_bestaetigung_kein_aufruf_und_nichts_geschrieben(welt, testkasten, capsys, antwort):
    assert welt.befehl("einlesen", testkasten[0], antwort=antwort) == 1
    assert len(welt.fragen) == 1 and "ja" in welt.fragen[0]
    assert not welt.dateien() and not welt.aufrufe and not welt.laeufe and not welt.kataloge.abrufe
    assert "US-Dollar" in capsys.readouterr().out


def test_die_kosten_stehen_vor_der_frage(welt, testkasten, capsys):
    gesehen = []

    def eingabe(frage):
        gesehen.append(capsys.readouterr().out)
        return "nein"

    assert cli.main(["einlesen", str(testkasten[0])], anschluss=welt, eingabe=eingabe) == 1
    assert "US-Dollar" in gesehen[0] and "Tageslimit" in gesehen[0]


def test_ohne_schluessel_wird_gar_nicht_erst_gefragt(welt, testkasten, capsys):
    welt.bereit = lambda: "MISTRAL_API_KEY ist nicht gesetzt."
    assert welt.befehl("einlesen", testkasten[0]) == 2
    assert "MISTRAL_API_KEY" in capsys.readouterr().err
    assert not welt.fragen and not welt.dateien()


def test_ein_abgebrochener_lauf_wird_gemeldet(welt, testkasten, capsys):
    welt.lauf = lambda sammlung: 1
    assert welt.befehl("einlesen", testkasten[0]) == 1
    assert "noch einmal" in capsys.readouterr().err


def test_wartende_fotos_werden_mit_grund_gemeldet(welt, testkasten, capsys):
    welt.konfig.ki["tageslimit_usd"] = 0.0
    assert welt.befehl("einlesen", testkasten[0]) == 0
    text = capsys.readouterr().out
    assert "6 Fotos warten" in text and "Tageslimit" in text and not welt.aufrufe


def test_keine_annahme_liegt_ueber_der_grenze_des_aufrufs():
    ki, pilot = (tomllib.loads((WURZEL / "config" / n).read_text()) for n in ("ki.toml", "pilot.toml"))
    for aufgabe, annahme in pilot["schaetzung"].items():
        grenzen = ki["aufgaben"][aufgabe]
        for art in ("eingabe_token", "ausgabe_token"):
            assert annahme.get(art, 0) <= grenzen[f"{art}_hoechstens"], (aufgabe, art)


def test_wartende_fotos_werden_erst_nach_einem_neuen_ja_gefragt(welt, testkasten, capsys):
    welt.konfig.ki["tageslimit_usd"] = 0.0
    assert welt.befehl("einlesen", testkasten[0]) == 0
    welt.konfig.ki["tageslimit_usd"] = 2.0
    capsys.readouterr()
    assert welt.befehl("einlesen", testkasten[0], antwort="nein") == 1
    assert len(welt.fragen) == 2 and welt.laeufe == 1 and not welt.aufrufe
    # Ohne neue Ordner startet der Lauf trotzdem und holt nach
    capsys.readouterr()
    assert welt.befehl("einlesen", testkasten[0]) == 0
    text = capsys.readouterr().out
    assert welt.laeufe == 2 and welt.aufrufe and "warten" not in text
    # Die Schätzung zählt auch schon Gelesenes; das wird gesagt
    assert "zählt alle Fotos" in text


def test_antwortet_die_datenbank_nicht_wird_das_verstaendlich_gemeldet(welt, testkasten, capsys):
    welt.befehl("einlesen", testkasten[0])

    class SparkConnectGrpcException(Exception):
        __module__ = "pyspark.errors.exceptions.connect"

    def kaputt():
        raise SparkConnectGrpcException("GEHEIMER TITEL")

    welt.tabellen = kaputt
    capsys.readouterr()
    for befehl in (["vorlage"], ["einlesen", testkasten[0]]):
        assert welt.befehl(*befehl) == 2
        meldung = capsys.readouterr().err
        assert "kolophon-lokal status" in meldung and "GEHEIM" not in meldung


def test_laeuft_spark_nicht_steht_das_vor_der_frage_da(tmp_path, monkeypatch, testkasten, capsys):
    import socket

    def zu(*args, **kwargs):
        raise ConnectionRefusedError

    monkeypatch.setattr(socket, "create_connection", zu)
    for name, wert in {"SPARK_REMOTE": "sc://localhost:15002", "KOLOPHON_KATALOG": "kolophon",
                       "KOLOPHON_BILDER": str(tmp_path / "bilder"), "MISTRAL_API_KEY": "x"}.items():
        monkeypatch.setenv(name, wert)
    assert cli.main(["einlesen", str(testkasten[0])], eingabe=lambda f: pytest.fail("gefragt")) == 2
    assert "Spark antwortet nicht" in capsys.readouterr().err
