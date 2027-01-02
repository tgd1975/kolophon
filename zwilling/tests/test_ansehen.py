"""Ein Buch mit Fehlversuch, Korrektur und Umzug, von der Aufnahme bis zur Seite."""
import json
import re
import stat

import pytest

from conftest import BOESE
from kolophon_core.lebenslauf import GEBRAUCHT, Sammlung, lebenslauf
from kolophon_zwilling import cli
from kolophon_zwilling.ordner import MARKE



def _zeilen(welt):
    return {t: welt.zeilen(t) for t in GEBRAUCHT}


def test_alles_steht_in_der_richtigen_reihenfolge(erlebt):
    l = lebenslauf(Sammlung(_zeilen(erlebt)), erlebt.buch)
    zeiten = {a: [i for i, e in enumerate(l.eintraege) if e.art == a] for a in {e.art for e in l.eintraege}}
    assert zeiten["gesehen"][0] == 0
    assert zeiten["gesehen"][0] < zeiten["gefragt"][0] < zeiten["fassung"][0] < zeiten["eingabe"][0]
    eingaben = [e for e in l.eintraege if e.art == "eingabe"]
    assert [e.daten["was"] for e in eingaben] == ["angabe_korrigiert", "standort_geaendert", "status_geaendert"]
    titel, umzug, status = eingaben
    assert titel.daten["vorher"] == erlebt.alter_titel
    assert umzug.daten["vorher"]["kasten"] == "K01"
    assert "vorher" not in status.daten, "den Anfangsstatus hält keine Tabelle fest: nicht raten"
    # Jede Fassung steht nach der Eingabe, die sie auslöste, und nennt nur das Geänderte
    nach_dem_titel = next(e for e in l.eintraege[l.eintraege.index(titel):] if e.art == "fassung")
    assert nach_dem_titel.daten["geaendert"]["titel"] == {"alt": erlebt.alter_titel, "neu": f"Richtig {BOESE}"}
    assert "standort" not in nach_dem_titel.daten["geaendert"]
    assert nach_dem_titel.daten["zeit_bekannt"] and nach_dem_titel.zeitpunkt > titel.zeitpunkt


def test_kennzahlen_und_fehlversuch(erlebt):
    l = lebenslauf(Sammlung(_zeilen(erlebt)), erlebt.buch)
    gefragt = [e for e in l.eintraege if e.art == "gefragt"]
    schlecht = [e for e in gefragt if not e.daten["gueltig"]]
    assert len(schlecht) == 1 and "verwirrt" in schlecht[0].daten["gedanken"]
    assert schlecht[0].daten["antwort"] == "kein JSON"
    k = l.kennzahlen
    assert (k["gescheitert"], k["korrekturen"], k["umzuege"], k["sichtungen"]) == (1, 1, 1, 1)
    eigene = {e.beleg for e in gefragt}
    kosten = sum(z["kosten_usd"] for z in erlebt.zeilen("ki_antworten") if z["ki_antwort"] in eigene)
    assert k["versuche"] == len(gefragt) and k["kosten_usd"] == pytest.approx(kosten, abs=1e-6)
    # Nach der Berichtigung wurde neu eingeordnet, beide Fragen stehen da
    assert sum(e.daten["aufgabe"] == "buch_einordnen" for e in gefragt) == 2


def test_jede_antwort_und_jede_abfrage_gehoert_zu_einem_buch(erlebt):
    s = Sammlung(_zeilen(erlebt))
    eintraege = [e for k in s.kennungen() for e in lebenslauf(s, k).eintraege]
    gefragt = {e.beleg for e in eintraege if e.art == "gefragt"}
    alle = {z["ki_antwort"] for z in erlebt.zeilen("ki_antworten") if z["aufgabe"] != "buchruecken_finden"}
    assert gefragt == alle
    assert {e.beleg for e in eintraege if e.art == "nachgeschlagen"} == {
        z["katalogantwort"] for z in erlebt.zeilen("katalogantworten")}


def test_ein_abgewanderter_beleg_bleibt_als_frueherer(erlebt):
    zeilen = _zeilen(erlebt)
    von, nach = [e for e in zeilen["exemplare"] if e["buchruecken"]][:2]
    fund = von["buchruecken"][0]
    von["buchruecken"], nach["buchruecken"] = von["buchruecken"][1:], [*nach["buchruecken"], fund]
    s = Sammlung(zeilen)
    zu = lambda k: {e.beleg: e.frueher for e in lebenslauf(s, k).eintraege if e.art == "gesehen"}
    assert zu(von["exemplar"])[fund] is True
    assert zu(nach["exemplar"])[fund] is False


def test_ein_buch_das_es_nicht_mehr_gibt_behaelt_seinen_lebenslauf(erlebt):
    zeilen = _zeilen(erlebt)
    zeilen["exemplare"] = [e for e in zeilen["exemplare"] if e["exemplar"] != erlebt.buch]
    s = Sammlung(zeilen)
    assert erlebt.buch in s.kennungen()
    l = lebenslauf(s, erlebt.buch)
    assert l.jetzt["vorhanden"] is False and l.jetzt["titel"].startswith("Richtig")
    assert any(e.art == "gesehen" for e in l.eintraege)


def test_ohne_laeufe_ist_die_zeit_einer_fassung_unbekannt(erlebt):
    l = lebenslauf(Sammlung(_zeilen(erlebt) | {"laeufe": []}), erlebt.buch)
    fassungen = [e for e in l.eintraege if e.art == "fassung"]
    assert fassungen and not any(e.daten["zeit_bekannt"] for e in fassungen)


def test_seiten_sind_vollstaendig_privat_und_harmlos(erlebt, anschluss, tmp_path, capsys):
    vorher = erlebt.abzug()
    ziel = tmp_path / "aus"
    assert cli.main(["ansehen", "--sammlung", erlebt.sammlung, "--ziel", str(ziel)], anschluss=anschluss) == 0
    assert erlebt.abzug() == vorher, "nur gelesen"
    kennungen = {e["exemplar"] for e in erlebt.zeilen("exemplare")}
    assert {p.stem for p in ziel.glob("*.html")} == kennungen | {"index"}
    assert {p.stem for p in ziel.glob("*.json")} == kennungen
    assert stat.S_IMODE(ziel.stat().st_mode) == 0o700
    assert {stat.S_IMODE(p.stat().st_mode) for p in ziel.iterdir()} == {0o600}

    html = (ziel / f"{erlebt.buch}.html").read_text()
    assert "<script" not in html and "onerror=alert(2)>" not in html
    assert "&lt;script&gt;alert(1)" in html
    assert "default-src 'none'" in html and "script-src" not in html
    assert f"vorher: {erlebt.alter_titel}" in html
    uebersicht = (ziel / "index.html").read_text()
    assert uebersicht.count("<script") == 1 and "script-src 'sha256-" in uebersicht
    bilder = set(re.findall(r'<img[^>]* src="([^"]+)"', html))
    assert bilder and all((ziel / b).is_file() for b in bilder)
    assert "Datei fehlt" not in html

    daten = json.loads((ziel / f"{erlebt.buch}.json").read_text())
    assert daten["exemplar"] == erlebt.buch
    assert [e["zeitpunkt"] for e in daten["eintraege"] if e["art"] == "eingabe"] == [
        f"2026-11-03T{h}:00:00Z" for h in (13, 14, 15)]
    assert str(tmp_path) not in html
    assert "Bücher. Öffnen: file://" in capsys.readouterr().out


def test_ein_zweiter_aufruf_ersetzt_das_eigene_und_nie_fremdes(erlebt, anschluss, tmp_path, capsys):
    ziel = tmp_path / "aus"
    aufruf = ["ansehen", "--sammlung", erlebt.sammlung, "--ziel", str(ziel)]
    assert cli.main(aufruf, anschluss=anschluss) == 0
    erster = {p.name: p.read_bytes() for p in ziel.iterdir()}
    (ziel / "alt.html").write_text("von früher")
    assert cli.main(aufruf, anschluss=anschluss) == 0
    assert {p.name: p.read_bytes() for p in ziel.iterdir()} == erster
    assert [p.name for p in tmp_path.iterdir() if "aus" in p.name] == ["aus"], "keine halben Ordner"

    (ziel / MARKE).unlink()
    (ziel / "eigenes.txt").write_text("wichtig")
    assert cli.main(aufruf, anschluss=anschluss) == 2
    assert (ziel / "eigenes.txt").read_text() == "wichtig"
    assert "schon anderes" in capsys.readouterr().err


@pytest.mark.parametrize("ziel", [".", "probe", "probe/bilder", "probe/neu"])
def test_nie_in_den_ordner_der_bilder(erlebt, anschluss, ziel):
    vorher = erlebt.abzug()
    ort = erlebt.ablage.wurzel / ziel
    assert cli.main(["ansehen", "--sammlung", erlebt.sammlung, "--ziel", str(ort)], anschluss=anschluss) == 2
    assert erlebt.abzug() == vorher


def test_unbekannte_sammlung_und_falscher_name(anschluss, capsys):
    assert cli.main(["ansehen", "--sammlung", "gibt-es-nicht"], anschluss=anschluss) == 2
    assert cli.main(["ansehen", "--sammlung", "../x"], anschluss=anschluss) == 2
    assert "gibt es hier nicht" in capsys.readouterr().err


def test_ziel_im_repository_wird_abgelehnt(erlebt, anschluss, capsys):
    from hilfen import WURZEL
    ziel = WURZEL / "docs" / "zwillinge"
    assert cli.main(["ansehen", "--sammlung", erlebt.sammlung, "--ziel", str(ziel)], anschluss=anschluss) == 2
    assert not ziel.exists() and "nicht ausgeschlossen" in capsys.readouterr().err
