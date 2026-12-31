"""Die Vorlage zum Prüfen von Hand: je Boden eine CSV und eine Seite mit den Rückenbildern."""
import csv
import json
import re

import pytest

from conftest import SAMMLUNG, WURZEL


@pytest.fixture
def gelaufen(welt, testkasten):
    assert welt.befehl("einlesen", testkasten[0]) == 0
    return welt


def vorlagen(welt, endung="csv") -> dict:
    return {p.stem: p for p in (welt.pilot / "vorlage").rglob(f"*.{endung}")}


def zeilen(datei) -> list[dict]:
    with datei.open(encoding="utf-8-sig", newline="") as offen:
        return list(csv.DictReader(offen, delimiter=";"))


def test_je_boden_eine_csv_mit_gelesen_bestimmt_sprache_und_leeren_spalten(gelaufen):
    assert gelaufen.befehl("vorlage") == 0
    dateien = vorlagen(gelaufen)
    assert set(dateien) == {"K01.B1", "K01.B2"} == set(vorlagen(gelaufen, "html"))
    alle = [z for d in dateien.values() for z in zeilen(d)]
    assert len(alle) == len(gelaufen.zeilen("exemplare"))
    assert set(alle[0]) == {
        "nr", "gelesener_autor", "gelesener_titel", "bestimmter_autor", "bestimmter_titel", "sprache",
        "richtig", "falsch", "erfunden", "übersehen", "nicht_werten", "richtiger_titel", "exemplar"}
    assert all(not z[s] for z in alle for s in (
        "richtig", "falsch", "erfunden", "übersehen", "nicht_werten", "richtiger_titel"))
    bestimmt = [z for z in alle if z["bestimmter_titel"]]
    assert bestimmt and all(z["gelesener_titel"] and z["sprache"] for z in bestimmt)
    assert sum(not z["gelesener_titel"] for z in alle) == 1  # das Unlesbare bleibt leer
    assert [z["nr"] for z in zeilen(dateien["K01.B1"])] == [
        str(n) for n in range(1, len(zeilen(dateien["K01.B1"])) + 1)]


def test_ein_boden_ist_zurueckgehalten_und_bleibt_es(gelaufen, capsys):
    gelaufen.befehl("vorlage")
    zurueck = list((gelaufen.pilot / "vorlage" / "zurueckgehalten").glob("*.csv"))
    assert len(zurueck) == 1 and "zurückgehalten" in capsys.readouterr().out
    gelaufen.befehl("vorlage")
    assert list((gelaufen.pilot / "vorlage" / "zurueckgehalten").glob("*.csv")) == zurueck
    assert len(vorlagen(gelaufen)) == 2


def test_die_seite_braucht_kein_netz_und_ist_hell_und_dunkel_lesbar(gelaufen):
    gelaufen.befehl("vorlage")
    for name, datei in vorlagen(gelaufen, "html").items():
        text = datei.read_text(encoding="utf-8")
        assert not re.search(r"https?:|//[a-z]|<script|<link|@import|url\(", text.split("base64,")[0])
        assert not re.search(r"(src|href)=\"(?!data:)", text)
        assert "color-scheme: light dark" in text and "prefers-color-scheme: dark" in text
        buecher = len(zeilen(vorlagen(gelaufen)[name]))
        # je Buch ein Rückenbild, dazu die drei Fotos des Bodens mit den Nummern darauf
        assert text.count('src="data:image/jpeg;base64,') == buecher + 3
        assert 'class="fund"' in text


def test_werte_aus_der_ki_sind_in_seite_und_tabelle_entschaerft(gelaufen):
    exemplar = next(e for e in gelaufen.zeilen("exemplare") if e["gelesen_titel"])
    boese = '=HYPERLINK("x")<script>alert(1)</script>'
    stand = gelaufen.speicher.daten[(SAMMLUNG, "exemplare")]
    stand[(exemplar["exemplar"],)]["gelesen_titel"] = boese
    gelaufen.befehl("vorlage")
    alle = [z for d in vorlagen(gelaufen).values() for z in zeilen(d)]
    (zeile,) = [z for z in alle if z["exemplar"] == exemplar["exemplar"]]
    assert zeile["gelesener_titel"] == "'" + boese
    assert not any("<script>" in d.read_text() for d in vorlagen(gelaufen, "html").values())


def test_eine_ausgefuellte_vorlage_wird_nie_ueberschrieben(gelaufen, capsys):
    gelaufen.befehl("vorlage")
    datei = vorlagen(gelaufen)["K01.B1"]
    text = datei.read_text(encoding="utf-8-sig").splitlines()
    spalten = text[0].split(";")
    felder = text[1].split(";")
    felder[spalten.index("richtig")] = "x"
    text[1] = ";".join(felder)
    datei.write_text("\n".join(text), encoding="utf-8")
    ausgefuellt = datei.read_bytes()
    capsys.readouterr()
    assert gelaufen.befehl("vorlage") == 0
    assert datei.read_bytes() == ausgefuellt
    assert "bleibt" in capsys.readouterr().out


def test_wartende_boeden_bekommen_noch_keine_vorlage(welt, testkasten, capsys):
    welt.konfig.ki["tageslimit_usd"] = 0.0
    welt.befehl("einlesen", testkasten[0])
    capsys.readouterr()
    assert welt.befehl("vorlage") == 0
    assert not vorlagen(welt)
    assert "warten" in capsys.readouterr().out


def test_ohne_einlesen_keine_vorlage(welt, capsys):
    assert welt.befehl("vorlage") == 2
    assert "einlesen" in capsys.readouterr().err


def test_die_kosten_werden_fuer_die_auswertung_festgehalten(gelaufen):
    gelaufen.befehl("vorlage")
    kosten = json.loads((gelaufen.pilot / "kosten.json").read_text())
    assert kosten["buecher"] == len(gelaufen.zeilen("exemplare"))
    assert kosten["kosten_usd"] == pytest.approx(
        sum(z["kosten_usd"] for z in gelaufen.zeilen("ki_antworten")))


def test_ergebnisse_nie_dort_wo_git_sie_saehe(welt, testkasten, capsys):
    welt.wurzel = WURZEL / "pilot" / "nicht-ausgeschlossen" / "bilder"
    assert welt.befehl("einlesen", testkasten[0]) == 2
    assert "nicht ausgeschlossen" in capsys.readouterr().err
    assert not welt.wurzel.parent.exists() and not welt.aufrufe


@pytest.mark.parametrize("eingriff", ["sprache", "neue Zeile"])
def test_auch_ohne_kreuz_bleibt_was_von_hand_geaendert_ist(gelaufen, eingriff):
    gelaufen.befehl("vorlage")
    datei = vorlagen(gelaufen)["K01.B1"]
    text = datei.read_text(encoding="utf-8-sig").splitlines()
    spalten = text[0].split(";")
    if eingriff == "sprache":
        felder = text[1].split(";")
        felder[spalten.index("sprache")] = "nl"
        text[1] = ";".join(felder)
    else:
        text.append(";".join("nl" if s == "sprache" else "" for s in spalten))
    datei.write_text("\n".join(text), encoding="utf-8")
    seite = datei.with_suffix(".html")
    seite.write_text("alt", encoding="utf-8")
    ausgefuellt = datei.read_bytes()
    assert gelaufen.befehl("vorlage") == 0
    # Die Seite mit ihren Nummern gehört zur Tabelle und bleibt mit ihr
    assert datei.read_bytes() == ausgefuellt and seite.read_text() == "alt"
