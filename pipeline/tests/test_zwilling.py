"""Was für den digitalen Zwilling mitgeschrieben wird (contracts/, „Digitaler Zwilling“)."""
import json
from dataclasses import replace

import pytest

from hilfen import Speicher, Welt, lege_buch_ab, seite, seitenbild
from kolophon_pipeline import ids, lauf, programm
from kolophon_pipeline.mistral import lies_antwort
from kolophon_pipeline.modell import Antwort

NEU = ("ki_eingaben", "ki_prompts", "ki_aufrufe", "spuren", "laeufe")


def _spuren(welt, art, exemplar=None) -> set[str]:
    return {z["beleg"] for z in welt.zeilen("spuren")
            if z["art"] == art and exemplar in (None, z["exemplar"])}


def _ziel(welt) -> dict:
    return next(e for e in sorted(welt.zeilen("exemplare"), key=lambda e: e["exemplar"])
                if e["gelesen_titel"] and e["ausgabe"])


@pytest.fixture
def gelesen(welt):
    welt.lege_ab()
    welt.lauf()
    return welt


def test_zu_jedem_aufruf_steht_was_hinausging(gelesen):
    welt = gelesen
    eingaben = {(z["aufgabe"], z["eingabe"], z["inhalt"]): z for z in welt.zeilen("ki_eingaben")}
    prompts = {z["prompt_sha256"]: z for z in welt.zeilen("ki_prompts")}
    aufrufe = {z["ki_antwort"]: z for z in welt.zeilen("ki_aufrufe")}
    antworten = welt.zeilen("ki_antworten")
    assert antworten and aufrufe.keys() == {z["ki_antwort"] for z in antworten}
    verschickt = {(a.aufgabe, a.text, a.bild and ids.sha256(a.bild)) for a in welt.modell.aufrufe}
    festgehalten = set()
    for z in antworten:
        aufruf = aufrufe[z["ki_antwort"]]
        eingabe = eingaben[z["aufgabe"], z["eingabe"], aufruf["inhalt"]]
        prompt = prompts[aufruf["prompt_sha256"]]
        assert (prompt["aufgabe"], prompt["prompt_version"]) == (z["aufgabe"], z["prompt_version"])
        assert prompt["text"] == welt.konfig.prompts[z["aufgabe"]].text
        assert not eingabe["nachgetragen"]
        festgehalten.add((z["aufgabe"], eingabe["text"], eingabe["bild_sha256"]))
    assert festgehalten == verschickt
    for a in welt.modell.aufrufe:
        if a.bild is not None:
            assert welt.ablage.lesen(welt.sammlung, f"bilder/{ids.sha256(a.bild)}.jpg") == a.bild


def test_ein_zweiter_lauf_schreibt_nichts_mehr(gelesen):
    assert all(gelesen.zeilen(t) for t in NEU)
    vorher = gelesen.abzug()
    gelesen.uhr.weiter(hours=1)
    gelesen.lauf()
    assert gelesen.abzug() == vorher


def test_die_ueberlegung_wird_aufgehoben_auch_zur_unbrauchbaren_antwort(welt):
    welt.lege_ab()
    fragen = welt.modell.frage
    offen = ["kein JSON"]

    def frage(anfrage):
        antwort = fragen(anfrage)
        if offen:
            return Antwort(offen.pop(), 1000, 100, gedanken="erst \ud800 falsch gedacht")
        return replace(antwort, gedanken=f"zu {anfrage.aufgabe}")

    welt.modell.frage = frage
    welt.lauf()
    aufgaben = {z["ki_antwort"]: z for z in welt.zeilen("ki_antworten")}
    gedanken = {(aufgaben[z["ki_antwort"]]["gueltig"], z["gedanken"]) for z in welt.zeilen("ki_aufrufe")}
    assert (False, "erst ? falsch gedacht") in gedanken
    assert (True, "zu ruecken_lesen") in gedanken
    assert not any("gedacht" in (z["rohantwort"] or "") for z in welt.zeilen("ki_antworten"))


@pytest.mark.parametrize("teil, gedanken", [
    ({"type": "thinking", "thinking": [{"type": "text", "text": "a"}, {"type": "text", "text": "b"}]}, "ab"),
    ({"type": "thinking", "thinking": "a"}, "a"),
    ({"type": "thinking", "thinking": [{"type": "bild"}, None, 3]}, None),
    ({"type": "thinking"}, None),
])
def test_mistral_nennt_die_ueberlegung_getrennt(teil, gedanken):
    roh = {"choices": [{"message": {"content": [teil, {"type": "text", "text": "{}"}]}}], "usage": {}}
    antwort = lies_antwort(json.dumps(roh).encode())
    assert (antwort.inhalt, antwort.gedanken) == ("{}", gedanken)


def test_nach_einer_berichtigung_bleiben_die_frueheren_fragen(gelesen):
    welt, e = gelesen, _ziel(gelesen)
    fragen = _spuren(welt, "ki_eingabe", e["exemplar"])
    assert {f.split("/")[0] for f in fragen} == {"ausgabe_waehlen", "buch_einordnen"}
    kennung = welt.ereignis(
        "angabe_korrigiert", {"exemplar": e["exemplar"], "feld": "titel", "wert": "Ganz anderer Titel"})
    welt.lauf()
    nachher = _spuren(welt, "ki_eingabe", e["exemplar"])
    assert fragen < nachher, "das berichtigte Buch wurde neu eingeordnet, die alte Frage bleibt"
    texte = {f"{z['aufgabe']}/{z['eingabe']}": z["text"] for z in welt.zeilen("ki_eingaben")}
    (neue,) = nachher - fragen
    assert "Ganz anderer Titel" in texte[neue]
    assert all("Ganz anderer Titel" not in texte[f] for f in fragen)
    assert _spuren(welt, "ereignis", e["exemplar"]) == {kennung}
    assert len(_spuren(welt, "ausgabe", e["exemplar"])) == 2, "auch die verworfene Ausgabe"


def test_funde_und_katalogantworten_auch_ohne_treffer(gelesen):
    for e in gelesen.zeilen("exemplare"):
        assert _spuren(gelesen, "fund", e["exemplar"]) == set(e["buchruecken"])
    antworten = {z["katalogantwort"] for z in gelesen.zeilen("katalogantworten")}
    assert _spuren(gelesen, "katalogantwort") == antworten, "jede Abfrage gehört zu einem Buch"


def test_auch_gescheiterte_katalogabfragen_gehoeren_zum_buch(welt):
    antwort, scheitert = welt.kataloge.__call__, [True] * 3

    def abruf(url):
        return (500, "") if scheitert and scheitert.pop() else antwort(url)

    welt.lege_ab()
    welt.lauf(abruf=abruf)
    zeilen = welt.zeilen("katalogantworten")
    assert sum(z["status"] == 500 for z in zeilen) == 3
    assert _spuren(welt, "katalogantwort") == {z["katalogantwort"] for z in zeilen}


def test_ein_einzeln_aufgenommenes_buch(welt):
    aufnahme = lege_buch_ab(welt, [
        ("vorderseite", seitenbild("vorn"), seite(titel="Der erfundene Garten"))])
    welt.lauf()
    (e,) = welt.zeilen("exemplare")
    assert _spuren(welt, "aufnahme", e["exemplar"]) == {aufnahme}


def test_was_vor_den_tabellen_gefragt_wurde_wird_nachgetragen(gelesen):
    welt = gelesen
    for tabelle in NEU:
        del welt.speicher.daten[welt.sammlung, tabelle]
    aufrufe = len(welt.modell.aufrufe)
    welt.lauf()
    assert len(welt.modell.aufrufe) == aufrufe, "nachtragen fragt niemanden"
    nachgetragen = welt.zeilen("ki_eingaben")
    assert nachgetragen and all(z["nachgetragen"] and z["bild_sha256"] is None for z in nachgetragen)
    verschickt = {(a.aufgabe, a.text) for a in welt.modell.aufrufe if a.text is not None}
    assert {(z["aufgabe"], z["text"]) for z in nachgetragen} == verschickt
    assert not welt.zeilen("ki_aufrufe"), "was das Modell überlegte, weiß niemand mehr"
    vorher = welt.abzug()
    welt.lauf()
    assert welt.abzug() == vorher


def test_die_bibliothek_ordnet_nicht_ein_und_traegt_nichts_dazu_nach(welt):
    welt.lege_ab()
    welt.lauf(zweck="bibliothek")
    assert {f.split("/")[0] for f in _spuren(welt, "ki_eingabe")} == {"ausgabe_waehlen"}


def test_je_lauf_mit_aenderungen_eine_zeile(gelesen):
    welt = gelesen
    (erster,) = welt.zeilen("laeufe")
    stand = welt.stand()
    assert erster["letzte_rueckmeldung"] == stand["letzte_rueckmeldung"] > 0
    assert erster["letzte_aenderung"] == stand["letzte_aenderung"] > 0
    assert (erster["vorige_rueckmeldung"], erster["vorige_aenderung"]) == (0, 0)
    assert erster["konfig_sha256"] == welt.konfig.pruefsumme and len(erster["konfig_sha256"]) == 64
    welt.uhr.weiter(hours=1)
    welt.ereignis("status_geaendert", {"exemplar": _ziel(welt)["exemplar"], "status": "spenden"})
    welt.lauf()
    zweiter = max(welt.zeilen("laeufe"), key=lambda z: z["beginn"])
    assert len(welt.zeilen("laeufe")) == 2
    assert zweiter["vorige_rueckmeldung"] == erster["letzte_rueckmeldung"] <= zweiter["letzte_rueckmeldung"]
    assert zweiter["vorige_aenderung"] == erster["letzte_aenderung"]
    assert zweiter["letzte_aenderung"] > erster["letzte_aenderung"]


def test_nummern_eines_abgebrochenen_laufs_bekommen_den_naechsten(welt):
    class Abbruch(Exception):
        pass

    def nach(schritt):
        if schritt == "aenderungen":
            raise Abbruch

    welt.lege_ab()
    with pytest.raises(Abbruch):
        welt.lauf(nach)
    assert not welt.zeilen("laeufe")
    welt.uhr.weiter(hours=1)
    welt.lauf()
    (einer,) = welt.zeilen("laeufe")
    assert einer["vorige_aenderung"] == 0 < einer["letzte_aenderung"] == welt.stand()["letzte_aenderung"]


def test_nummern_von_frueher_gehoeren_zu_keinem_lauf(gelesen):
    del gelesen.speicher.daten[gelesen.sammlung, "laeufe"]
    alt = gelesen.stand()["letzte_aenderung"]
    gelesen.uhr.weiter(hours=1)
    gelesen.ereignis("status_geaendert", {"exemplar": _ziel(gelesen)["exemplar"], "status": "spenden"})
    gelesen.lauf()
    (einer,) = gelesen.zeilen("laeufe")
    assert einer["vorige_aenderung"] == alt < einer["letzte_aenderung"]


def test_bei_einem_abbruch_bleibt_auch_das_mitgeschriebene(welt):
    def nach(schritt):
        if schritt == "finden":
            raise KeyboardInterrupt

    welt.lege_ab()
    with pytest.raises(KeyboardInterrupt):
        welt.lauf(nach)
    assert len(welt.zeilen("ki_aufrufe")) == len(welt.zeilen("ki_antworten")) > 0


def test_ohne_git_bleibt_der_programmstand_leer(monkeypatch):
    def fehlt(*args, **kwargs):
        raise FileNotFoundError("git")

    monkeypatch.setattr(programm.subprocess, "run", fehlt)
    assert programm.stand() is None


def test_git_sieht_weder_schluessel_noch_fremdes_verzeichnis(monkeypatch, tmp_path):
    erwartet = programm.stand()
    monkeypatch.setenv("GIT_DIR", str(tmp_path))
    assert programm.stand() == erwartet
    gesehen = {}
    monkeypatch.setenv("MISTRAL_API_KEY", "erfunden")
    monkeypatch.setattr(programm.subprocess, "run", lambda *a, env, **k: gesehen.update(env) or _fertig())
    assert programm.stand() == "abc"
    assert set(gesehen) <= {"PATH", "HOME"}


def _fertig():
    return programm.subprocess.CompletedProcess([], 0, "abc\n", "")


def test_programmstand_gilt_ab_beginn(welt, monkeypatch):
    monkeypatch.setattr(programm, "stand", lambda: "vorher")
    welt.lege_ab()
    welt.lauf(lambda schritt: monkeypatch.setattr(programm, "stand", lambda: "nachher"))
    assert [z["programm"] for z in welt.zeilen("laeufe")] == ["vorher"]


class Gesperrt(Speicher):
    """Die Tabellen des Zwillings lassen sich weder lesen noch schreiben."""

    def einfuegen(self, schema, tabelle, zeilen):
        if tabelle in NEU:
            raise RuntimeError("gesperrt")
        super().einfuegen(schema, tabelle, zeilen)


def test_scheitert_das_mitschreiben_bleibt_das_ergebnis_gleich(tmp_path, kleiner_kasten, caplog):
    def abzug(name, speicher, speichern_scheitert=False):
        w = Welt(tmp_path / name, kleiner_kasten, speicher=speicher)
        w.lege_ab()
        k = w.kontext()
        if speichern_scheitert:
            def voll(sha, bild):
                raise OSError("voll")
            k.ki._mitschrift.ablegen = voll
        lauf.lauf(k)
        assert w.stand()["stand"] is not None
        return {t: z for t, z in w.abzug()["tabellen"].items() if t not in NEU}

    assert abzug("mit", Gesperrt(), True) == abzug("ohne", Speicher())
    assert "ki_eingaben nicht geschrieben (RuntimeError)" in caplog.text
    assert "gesperrt" not in caplog.text and "voll" not in caplog.text


def test_abbruch_vor_dem_stand_vergibt_keine_nummer_zweimal(welt):
    def nach(schritt):
        if schritt == "laeufe":
            raise KeyboardInterrupt

    welt.lege_ab()
    with pytest.raises(KeyboardInterrupt):
        welt.lauf(nach)
    (erster,) = welt.zeilen("laeufe")
    welt.uhr.weiter(hours=1)
    welt.lauf()
    assert welt.zeilen("laeufe") == [erster]
    assert welt.stand()["letzte_aenderung"] == erster["letzte_aenderung"]


def test_bricht_ein_lauf_vor_den_spuren_ab_ist_die_frage_trotzdem_zugeordnet(welt):
    def nach(schritt):
        if schritt == "bestimmen":
            raise KeyboardInterrupt

    welt.lege_ab()
    with pytest.raises(KeyboardInterrupt):
        welt.lauf(nach)
    gefragt = {f"{z['aufgabe']}/{z['eingabe']}" for z in welt.zeilen("ki_antworten")
               if z["aufgabe"] == "ausgabe_waehlen"}
    assert gefragt and _spuren(welt, "ki_eingabe") == gefragt
    welt.lauf()
    assert {z["exemplar"] for z in welt.zeilen("spuren")} == {e["exemplar"] for e in welt.zeilen("exemplare")}


def test_geschrieben_wird_gebuendelt(welt):
    welt.lege_ab()
    k = welt.kontext()
    gebuendelt = k.ki._mitschrift.gebuendelt
    assert gebuendelt == welt.konfig.pipeline["mitschrift_gebuendelt"] > 1
    schreiben, schuebe = welt.speicher.einfuegen, []

    def einfuegen(schema, tabelle, zeilen):
        if tabelle == "ki_aufrufe":
            schuebe.append(len(zeilen))
        schreiben(schema, tabelle, zeilen)

    welt.speicher.einfuegen = einfuegen
    lauf.lauf(k)
    assert sum(schuebe) == len(welt.zeilen("ki_antworten"))
    assert len(schuebe) <= 1 + sum(schuebe) // gebuendelt + 1
