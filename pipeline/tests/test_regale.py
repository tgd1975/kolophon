"""Was am Regal gleich bleiben muss: Plätze, Böden und Exemplare über neue Antworten hinweg."""
import io
import json
import uuid
from dataclasses import replace

from PIL import Image, ImageDraw

from hilfen import Welt
from kolophon_pipeline import bilder, ids
from kolophon_pipeline.modell import ModellNichtErreichbar
from kolophon_pipeline.vorbereiten import fuer_modell


def _neuer_prompt(welt, *aufgaben, version="neu"):
    prompts = dict(welt.konfig.prompts)
    for aufgabe in aufgaben:
        prompts[aufgabe] = replace(prompts[aufgabe], version=version)
    welt.konfig = replace(welt.konfig, prompts=prompts)


def _andere_rahmen(welt, *, boden=None, ohne=()):
    """Die nächste Finde-Antwort rahmt ein wenig anders, also lauter neue Funde."""
    for b in welt.kasten:
        sha = ids.sha256(fuer_modell(b["inhalt"], welt.konfig))
        original = bilder.oeffnen(b["inhalt"], welt.konfig.grenzen.bild_pixel)

        def teil(rahmen):
            return ids.sha256(bilder.jpeg(bilder.ausschnitt(original, **rahmen, winkel=0.0)))

        funde = []
        for i, f in enumerate(welt.modell.finden[sha]["buchruecken"]):
            if (sha, i) in ohne:
                continue
            rahmen = f["rahmen"] | {"y": f["rahmen"]["y"] * 0.9, "hoehe": f["rahmen"]["hoehe"] * 0.98}
            welt.modell.ruecken[teil(rahmen)] = welt.modell.ruecken[teil(f["rahmen"])]
            funde.append(f | {"rahmen": rahmen, "boden": boden or f["boden"]})
        welt.modell.finden[sha] = {"buchruecken": funde}


def _ohne_lesen(welt):
    """Das Modell findet noch, liest aber nicht mehr."""
    echtes = welt.modell.frage

    def frage(anfrage):
        if anfrage.aufgabe == "ruecken_lesen":
            raise ModellNichtErreichbar("aus")
        return echtes(anfrage)

    welt.modell.frage = frage


def _geloescht(welt):
    return [(z["art"], z["kennung"]) for t in ("aenderungen", "rueckmeldungen")
            for z in welt.zeilen(t) if z["geloescht"]]


def _exemplare(welt) -> set:
    return {e["exemplar"] for e in welt.zeilen("exemplare")}


def _boeden(welt) -> dict:
    return {s["exemplar"]: s["boden"] for s in welt.zeilen("standorte") if s["gueltig_bis"] is None}


def test_reihe_und_platz_stehen_in_bronze(welt):
    welt.lege_ab(standort={"raum": "Keller", "kasten": "K01", "boden": "B1", "reihe": 2,
                           "position": None})
    welt.lauf()
    (a,) = welt.zeilen("aufnahmen")
    assert (a["reihe"], a["position"]) == (2, None)
    # Silber rechnet nur aus Bronze: Die Abschlussdatei braucht es dafür nicht mehr
    for datei in (welt.ablage.ordner(welt.sammlung) / "eingang").glob("*.json"):
        datei.unlink()
    welt.lauf()
    assert {s["reihe"] for s in welt.zeilen("standorte")} == {2}


def test_neue_funde_ohne_lesung_nehmen_kein_buch_weg(welt):
    welt.lege_ab()
    welt.lauf()
    vorher, standorte = _exemplare(welt), welt.zeilen("standorte")
    titel = sorted(e["gelesen_titel"] or "" for e in welt.zeilen("exemplare"))
    _neuer_prompt(welt, "buchruecken_finden", "ruecken_lesen")
    _andere_rahmen(welt)
    _ohne_lesen(welt)
    welt.lauf(neu=True)
    assert _exemplare(welt) == vorher and not _geloescht(welt)
    assert welt.zeilen("standorte") == standorte
    assert sorted(e["gelesen_titel"] or "" for e in welt.zeilen("exemplare")) == titel
    assert {z["stand"] for z in welt.zeilen("auftraege")} == {"verarbeitet"}


def test_aufgegebenes_bild_bleibt_fertig_bis_eine_antwort_gilt(welt):
    welt.lege_ab()
    kaputt = list(welt.modell.finden)[0]
    richtig = welt.modell.finden[kaputt]
    welt.modell.finden[kaputt] = {"buchruecken": "keine Liste"}
    welt.lauf()
    vorher = _exemplare(welt)
    assert vorher and "fehlgeschlagen" in {z["stand"] for z in welt.zeilen("auftraege")}
    # Neuer Prompt, das Modell antwortet nicht: Die Aufnahme bleibt fertig
    _neuer_prompt(welt, "buchruecken_finden")
    welt.lauf(modell=None)
    assert _exemplare(welt) == vorher and not _geloescht(welt)
    welt.modell.finden[kaputt] = richtig
    _ohne_lesen(welt)
    welt.lauf()
    assert _exemplare(welt) == vorher and not _geloescht(welt)


def test_neue_zaehlung_der_boeden_legt_nichts_doppelt_an(welt):
    welt.lege_ab()
    welt.lauf()
    vorher, boeden = _exemplare(welt), _boeden(welt)
    _neuer_prompt(welt, "buchruecken_finden")
    _andere_rahmen(welt, boden=2)
    welt.lauf(neu=True)
    assert _exemplare(welt) == vorher and _boeden(welt) == boeden


def test_vormerkung_haelt_auch_wenn_die_neue_antwort_das_buch_nicht_findet(welt):
    welt.lege_ab()
    welt.lauf()
    eingabe = ids.sha256(fuer_modell(welt.kasten[0]["inhalt"], welt.konfig))
    bild = next(f["bild"] for f in welt.zeilen("fotos") if f["reihenfolge"] == 1)
    erster = welt.modell.finden[eingabe]["buchruecken"][0]["rahmen"]
    punkt = {"x": erster["x"] + erster["breite"] / 2, "y": erster["y"] + erster["hoehe"] / 2}
    welt.ereignis("vorgemerkt", {"bild": bild, "punkt": punkt, "art_des_werts": "persoenlich",
                                 "grund": None})
    welt.lauf()
    gesperrt = {e["exemplar"] for e in welt.zeilen("exemplare") if e["status"] == "zurueckgehalten"}
    assert gesperrt
    _neuer_prompt(welt, "buchruecken_finden")
    _andere_rahmen(welt, ohne={(eingabe, 0)})
    welt.lauf(neu=True)
    assert gesperrt <= {
        e["exemplar"] for e in welt.zeilen("exemplare") if e["status"] == "zurueckgehalten"}


def test_gewendete_lesung_haengt_nicht_vom_gerechneten_bild_ab(welt, monkeypatch):
    welt.lege_ab()
    leer = {"autor": None, "titel": None, "verlag": None, "sprache": None, "schrift": None,
            "selbsteinschaetzung": 0.1}
    welt.modell.ruecken = {sha: leer for sha in welt.modell.ruecken}
    echtes = welt.modell.antworte
    welt.modell.antworte = lambda a: leer if a.aufgabe == "ruecken_lesen" else echtes(a)
    welt.lauf()
    eingaben = {z["eingabe"] for z in welt.zeilen("ki_antworten") if z["aufgabe"] == "ruecken_lesen"}
    ausschnitte = {f["sha256"] for f in welt.zeilen("buchruecken")}
    assert eingaben == ausschnitte | {ids.sha256(sha + "gewendet") for sha in ausschnitte}
    # Rechnet Pillow das gedrehte Bild später anders, wird trotzdem nicht neu gefragt
    monkeypatch.setattr(bilder, "gewendet", lambda daten, grenze: daten + b"anders")
    aufrufe = len(welt.modell.aufrufe)
    welt.lauf()
    assert len(welt.modell.aufrufe) == aufrufe


def test_regal_noch_einmal_fotografiert(welt):
    welt.lege_ab()
    welt.lauf()
    vorher = _exemplare(welt)
    welt.lege_ab(aufnahme=str(uuid.uuid4()), zeit="2026-11-02T09:00:00Z")
    welt.lauf()
    assert _exemplare(welt) == vorher and not _geloescht(welt)


def test_regalfoto_mit_etikett(welt):
    welt.lege_ab(welt.kasten[:1], art="regalfoto",
                 standort={"raum": None, "kasten": "K02", "boden": "B7"})
    welt.lauf()
    orte = welt.zeilen("standorte")
    assert {(s["kasten"], s["boden"]) for s in orte} == {("K02", "B7")}
    assert sorted(s["position"] for s in orte) == list(range(1, len(orte) + 1))
    links = {f["buchruecken"]: f["x"] for f in welt.zeilen("buchruecken")}
    platz = {s["exemplar"]: s["position"] for s in orte}
    nach_platz = sorted(welt.zeilen("exemplare"), key=lambda e: platz[e["exemplar"]])
    assert [links[e["buchruecken"][0]] for e in nach_platz] == sorted(links.values())


def _regalbild(*rahmen: tuple[int, str]) -> bytes:
    """Stehende Rücken an den genannten Stellen; jeder mit eigener Farbe."""
    bild = Image.new("RGB", (1000, 600), (250, 250, 250))
    zeichner = ImageDraw.Draw(bild)
    for i, (links, titel) in enumerate(rahmen):
        zeichner.rectangle((links, 100, links + 60, 500), fill=(40 + 60 * i, 90, 160))
        zeichner.text((links + 5, 120), titel, fill=(255, 255, 255))
    ablage = io.BytesIO()
    bild.save(ablage, "JPEG", quality=95)
    return ablage.getvalue()


def test_plaetze_von_links_und_eine_gemeldete_luecke(tmp_path):
    stellen = [(700, "Rechts"), (100, "Links"), (170, "Mitte")]
    kasten = [{"name": "eins", "boden": 1, "inhalt": _regalbild(*stellen), "ruecken": [
        {"rahmen": [links, 100, links + 61, 501], "titel": titel, "autor": "Erna Erfunden",
         "sprache": "de", "rest": False} for links, titel in stellen]}]
    welt = Welt(tmp_path / "ablage", kasten)
    welt.lege_ab()
    welt.lauf()
    titel = {e["exemplar"]: e["gelesen_titel"] for e in welt.zeilen("exemplare")}
    plaetze = {titel[s["exemplar"]]: s["position"] for s in welt.zeilen("standorte")}
    assert plaetze == {"Links": 1, "Mitte": 2, "Rechts": 3}
    (meldung,) = [json.loads(z["daten"]) for z in welt.zeilen("rueckmeldungen") if z["art"] == "kasten"]
    assert [x["hinweis"] for x in meldung["luecken"]] == [welt.konfig.pipeline["meldungen"]["luecke_ohne_fund"]]
