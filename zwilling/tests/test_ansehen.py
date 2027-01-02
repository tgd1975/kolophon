"""Ein Buch mit Fehlversuch, Korrektur und Umzug, von der Aufnahme bis zur Seite."""
import json
import re
import stat
import subprocess
from datetime import UTC, datetime

import pytest

from conftest import BOESE
from kolophon_core.lebenslauf import GEBRAUCHT, Bild, Eintrag, Sammlung, antwort, lebenslauf
from kolophon_zwilling import ansehen, cli, ordner, seite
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
    assert re.search(r'<span style="left:[\d.]+%;top:[\d.]+%;width:[\d.]+%;height:[\d.]+%"></span>', html)
    l = lebenslauf(Sammlung(_zeilen(erlebt)), erlebt.buch)
    for name, wert in (("Korrekturen", 1), ("Umzüge", 1), ("KI-Aufrufe", l.kennzahlen["versuche"])):
        assert f"<dt>{name}</dt><dd>{wert}</dd>" in html
    prompts = set(re.findall(r'href="(prompt-[0-9a-f]{64}\.txt)"', html))
    assert prompts and all((ziel / p).read_text().strip() for p in prompts)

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


@pytest.mark.parametrize("ziel", [".", "probe", "probe/bilder", "probe/neu", "probe/../probe/neu", "../bilder/probe/neu"])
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


def test_nie_ueber_einen_verweis_zu_den_bildern(erlebt, anschluss, tmp_path):
    (tmp_path / "weg").symlink_to(erlebt.ablage.ordner(erlebt.sammlung))
    for ziel in (tmp_path / "weg", tmp_path / "weg" / "neu", tmp_path / "x" / ".."):
        assert cli.main(["ansehen", "--sammlung", erlebt.sammlung, "--ziel", str(ziel)], anschluss=anschluss) == 2
    assert not (erlebt.ablage.ordner(erlebt.sammlung) / "neu").exists()


def test_ein_verweis_ist_auch_auf_einen_leeren_ordner_kein_ziel(erlebt, anschluss, tmp_path):
    (tmp_path / "leer").mkdir()
    weg = tmp_path / "weg"
    weg.symlink_to(tmp_path / "leer")
    assert cli.main(["ansehen", "--sammlung", erlebt.sammlung, "--ziel", str(weg)], anschluss=anschluss) == 2
    assert weg.is_symlink() and not any((tmp_path / "leer").iterdir())


def test_git_sieht_auch_den_zwischenordner_nicht(tmp_path):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)

    def status(neu):
        ordner.schreibe(neu / "buch.html", "Titel")
        offen = subprocess.run(["git", "-C", str(tmp_path), "status", "--porcelain", "-uall"],
                               capture_output=True, text=True, check=True).stdout
        assert offen == ""

    for _ in range(2):
        ordner.ersetze(tmp_path / "daten", "x\n", status)


def test_nach_einem_fehler_steht_das_alte_noch_da(tmp_path, monkeypatch):
    ziel = tmp_path / "aus"
    ordner.ersetze(ziel, "x\n", lambda neu: ordner.schreibe(neu / "a", "alt"))

    def scheitert(neu):
        raise RuntimeError

    with pytest.raises(RuntimeError):
        ordner.ersetze(ziel, "x\n", scheitert)
    # Was während des Schreibens dazukam, gehört jemand anderem, wenn die Marke fehlt
    with pytest.raises(ordner.Abgelehnt):
        ordner.ersetze(ziel, "x\n", lambda neu: (ziel / MARKE).unlink())
    assert (ziel / "a").read_text() == "alt"
    (ziel / MARKE).write_text("x\n")

    echt = ordner.os.replace
    monkeypatch.setattr(ordner.os, "replace", lambda von, nach: scheitert(von) if nach == ziel and ".alt." not in str(
        von) else echt(von, nach))
    with pytest.raises(RuntimeError):
        ordner.ersetze(ziel, "x\n", lambda neu: None)
    assert (ziel / "a").read_text() == "alt"
    assert [p.name for p in tmp_path.iterdir()] == ["aus"]


def test_ein_befehl_ersetzt_nicht_die_ausgabe_des_anderen(erlebt, anschluss, tmp_path):
    ziel = ["--sammlung", erlebt.sammlung, "--ziel", str(tmp_path / "aus")]
    assert cli.main(["ansehen", *ziel], anschluss=anschluss) == 0
    assert cli.main(["trainingsdaten", *ziel], anschluss=anschluss) == 2
    assert (tmp_path / "aus" / "index.html").is_file()


def test_reste_eines_abgebrochenen_aufrufs_werden_genannt(erlebt, anschluss, tmp_path, capsys):
    rest = tmp_path / ".aus.alt.abc"
    rest.mkdir()
    (rest / MARKE).touch()
    (tmp_path / ".aus.fremd").mkdir()
    (tmp_path / ".aus.toml").touch()
    for rat in ("zuerst ansehen", "kann weg"):  # Beim zweiten Mal gibt es wieder einen fertigen Stand
        assert cli.main(["ansehen", "--sammlung", erlebt.sammlung, "--ziel", str(tmp_path / "aus")],
                        anschluss=anschluss) == 0
        aus = capsys.readouterr().out
        assert f"{rest} – " in aus and rat in aus and ".aus.fremd" not in aus and ".aus.toml" not in aus
    assert rest.is_dir()


@pytest.mark.parametrize("roh", [
    "[1]", "5", "0", "true", "null", '"Text"', '{"index": "2"}', '{"index": true}', '{"index": 1}', '{"index": null}',
    '{"standort": "x", "ausgabe": [1], "bestaetigt": {"a": 1}}', "[" * 5000 + "]" * 5000, "kein JSON", "", None])
def test_jede_antwort_laesst_sich_zeigen(roh):
    daten = {"aufgabe": "ausgabe_waehlen", "modell": "m", "prompt_version": "1", "versuch": 1, "gueltig": False,
             "antwort": antwort(roh), "gewendet": False, "text": None, "gedanken": None, "prompt_sha256": None,
             "kosten_usd": None}
    zeigt = seite._eintrag(Eintrag(datetime(2030, 3, 4, tzinfo=UTC), "gefragt", "b", daten), lambda d: None)
    assert zeigt.startswith("<li") and ("Nummer 2 der Liste" in zeigt) == (roh == '{"index": 1}')


def test_pfade_und_kennungen_aus_den_tabellen_werden_geprueft(erlebt, tmp_path):
    (tmp_path / "geheim.jpg").write_bytes(b"x")
    zeilen = _zeilen(erlebt)
    for z in zeilen["fotos"]:
        z["datei"] = str(tmp_path / "geheim.jpg")
    bilder = erlebt.ablage.ordner(erlebt.sammlung)
    ansehen.schreibe(zeilen, erlebt.sammlung, bilder, tmp_path / "aus", "x")
    assert not any("geheim" in p.read_text() for p in (tmp_path / "aus").glob("*.html"))
    for tabelle, feld in (("exemplare", "exemplar"), ("ki_prompts", "prompt_sha256")):
        fremd = _zeilen(erlebt)
        fremd[tabelle][0] = fremd[tabelle][0] | {feld: "../daneben"}
        with pytest.raises(ordner.Abgelehnt):
            ansehen.schreibe(fremd, erlebt.sammlung, bilder, tmp_path / "zwei", "x")


def test_ein_unerwarteter_fehler_nennt_keinen_inhalt(erlebt, anschluss, tmp_path, monkeypatch, capsys):
    def scheitert(*args):
        raise KeyError("Geheimer Titel")

    monkeypatch.setattr(ansehen, "schreibe", scheitert)
    aufruf = ["ansehen", "--sammlung", erlebt.sammlung, "--ziel", str(tmp_path / "aus")]
    assert cli.main(aufruf, anschluss=anschluss) == 1
    fehler = capsys.readouterr().err
    assert "KeyError in test_ansehen.py" in fehler and "Geheimer" not in fehler
    with pytest.raises(KeyError):
        cli.main([*aufruf, "--stapel"], anschluss=anschluss)


def test_freigabe_und_unbekannte_zeit_in_worten():
    zeit = datetime(2030, 3, 4, tzinfo=UTC)
    ausgabe = {"autoren": ["Erfunden"], "titel": "B", "verlag": None, "auflage": None, "erscheinungsjahr": None,
               "isbn": None, "quelle": "hand"}
    def zeige(art, daten):
        return seite._eintrag(Eintrag(zeit, art, "b", daten), lambda d: None)
    frei = {"was": "freigegeben", "daten": {"kasten": "K07", "boden": None, "exemplare": [], "ausgabe": "a", "angaben": ausgabe}}
    assert "<p>K07</p><p>Erfunden, B, von Hand</p><p>vorher: keine</p>" in zeige("eingabe", frei | {"vorher": None})
    frei["daten"]["angaben"] = None
    assert "von Hand damals" in zeige("eingabe", frei)
    frei["daten"]["ausgabe"] = None
    assert "nur gesehen" in zeige("eingabe", frei)
    fassung = {"geloescht": False, "geaendert": {}, "programm": None}
    assert "mit Belegen bis <time" in zeige("fassung", fassung | {"zeit_bekannt": False})
    assert "mit Belegen bis" not in zeige("fassung", fassung | {"zeit_bekannt": True})
    assert "zurückgehalten" in zeige("status", {"status": "zurueckgehalten"})


def test_der_rahmen_sitzt_wo_der_fund_ist_und_frueheres_ist_gekennzeichnet():
    bild = Bild("foto", "bilder/x.jpg", (0.1, 0.2, 0.3, 0.4))
    daten = {"kasten": "K1", "boden": None}
    html = seite._eintrag(Eintrag(datetime(2030, 3, 4, tzinfo=UTC), "gesehen", "b", daten, (bild,), True), lambda d: d)
    assert 'style="left:10.00%;top:20.00%;width:30.00%;height:40.00%"' in html
    assert "Gehört inzwischen zu einem anderen Buch" in html and "frueher" in html


def test_eine_halb_wiederhergestellte_sammlung_wird_abgelehnt(erlebt, anschluss, tmp_path, capsys):
    from kolophon_pipeline.ablage import UNVOLLSTAENDIG
    marke = erlebt.ablage.ordner(erlebt.sammlung) / UNVOLLSTAENDIG
    marke.touch()
    try:
        aufruf = ["ansehen", "--sammlung", erlebt.sammlung, "--ziel", str(tmp_path / "aus")]
        assert cli.main(aufruf, anschluss=anschluss) == 2
    finally:
        marke.unlink()
    assert "Wiederherstellung" in capsys.readouterr().err
