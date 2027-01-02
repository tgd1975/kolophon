"""Was ein Beispiel sagt und in welchen Teil es kommt, mit wenigen künstlichen Zeilen."""
import json
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from hilfen import CONFIG, WURZEL
from kolophon_core.lebenslauf import GEBRAUCHT, Sammlung, gewendete_eingabe
from kolophon_pipeline import bilder, ids, konfiguration, vorbereiten
from kolophon_zwilling import trainingsdaten

T = datetime(2030, 3, 4, tzinfo=UTC)
ISBN = "9783000000003"
GARTEN = {"titel": "Der erfundene Garten", "autor": "Erika Erfunden"}


class Zeilen:
    """Baut die Tabellen auf. Jedes Buch ist gescannt, außer es heißt anders."""

    def __init__(self):
        self.t = {n: [] for n in GEBRAUCHT}

    def buch(self, e, *, titel=GARTEN["titel"], autoren=("Erika Erfunden",), kasten="K01", boden="B1", **anders):
        self.t["ausgaben"].append({
            "ausgabe": f"a-{e}", "titel": titel, "autoren": list(autoren), "verlag": "Verlag", "auflage": None,
            "erscheinungsjahr": 1998, "isbn": ISBN, "quelle": "dnb", "sprache": "de"})
        self.t["exemplare"].append({
            "exemplar": e, "buchruecken": [f"f-{e}"], "aufnahme": None, "ausgabe": f"a-{e}", "isbn_gescannt": ISBN,
            "erkennung": "sicher", "gelesen_titel": titel} | anders)
        self.t["fotos"].append({"bild": f"b-{e}", "datei": "x", "sha256": f"foto-{e}", "kasten": kasten, "boden": boden})
        self.t["buchruecken"].append({"buchruecken": f"f-{e}", "bild": f"b-{e}", "sha256": f"r-{e}"})
        self.t["standorte"].append({"exemplar": e, "kasten": kasten, "boden": boden})
        return self

    def antwort(self, aufgabe, eingabe, daten, minute=0, gueltig=True):
        self.t["ki_antworten"].append({
            "ki_antwort": f"{aufgabe}-{eingabe}-{minute}", "aufgabe": aufgabe, "eingabe": eingabe, "modell": "m",
            "prompt_version": "1", "gueltig": gueltig, "zeitpunkt": T + timedelta(minutes=minute),
            "rohantwort": daten if daten is None or isinstance(daten, str) else json.dumps(daten)})
        return self

    def dazu(self, tabelle, **zeile):
        self.t[tabelle].append(zeile)
        return self

    def beispiele(self, aufgabe=None, *, anteil=0.5, zurueck=()):
        alle = trainingsdaten.beispiele(Sammlung(self.t), lambda *a, **k: "bild", anteil, set(zurueck),
                                        {"titel": 150, "autoren": 60, "sonst": 20})
        return [b for b in alle if aufgabe in (None, b["aufgabe"])]


def ruecken(z, e, daten=GARTEN, minute=0):
    return z.antwort("ruecken_lesen", f"r-{e}", daten, minute)


def test_ungepruefte_felder_stehen_nie_in_richtig():
    (b,) = ruecken(Zeilen().buch("e1"), "e1", GARTEN | {"verlag": "Falsch", "sprache": "fr"}).beispiele()
    assert b["richtig"] == GARTEN and b["lesung"]["verlag"] == "Falsch" and b["falsch"] == []


@pytest.mark.parametrize("lesung, richtig", [
    ({"titel": "Der erfundene Garten", "autor": None}, {"titel": "Der erfundene Garten"}),
    ({"titel": "Der erfundene Garten: Zusatz", "autor": "Erfunden"}, GARTEN),
    ({"titel": "Der erfundene Garten", "autor": "Hans Erfunden; Niemand Dazu"}, GARTEN)])
def test_was_nicht_belegt_ist_kommt_nicht_in_richtig(lesung, richtig):
    (b,) = ruecken(Zeilen().buch("e1"), "e1", lesung).beispiele()
    assert b["richtig"] == richtig and b["falsch"] == []


def test_die_juengste_richtige_lesung_mit_autor_gilt():
    z = Zeilen().buch("e1")
    for minute, autor in enumerate(("Erfunden", "E. Erfunden", None)):
        ruecken(z, "e1", GARTEN | {"autor": autor}, minute)
    (b,) = z.beispiele()
    assert b["richtig"]["autor"] == "E. Erfunden"


def test_ein_ausfall_ohne_antwort_sagt_nichts():
    z = ruecken(Zeilen().buch("e1"), "e1").antwort("ruecken_lesen", "r-e1", None, 1, gueltig=False)
    (b,) = z.beispiele()
    assert b["falsch"] == []


def test_war_der_ruecken_nur_gedreht_zu_lesen_ist_leer_kein_fehler():
    z = ruecken(Zeilen().buch("e1"), "e1", {"titel": None, "autor": None})
    z.antwort("ruecken_lesen", gewendete_eingabe("r-e1"), GARTEN, 1)
    (b,) = z.beispiele()
    assert b["eingabe"] == gewendete_eingabe("r-e1") and b["richtig"] == GARTEN


def _einzeln():
    z = Zeilen().buch("e1", aufnahme="x1").dazu("aufnahmen", aufnahme="x1", art="buch", exemplar=None)
    for seite in ("vorderseite", "rueckseite"):
        z.dazu("fotos", bild=seite, datei="x", sha256=f"s-{seite}", kasten=None, boden=None)
        z.dazu("buchseiten", aufnahme="x1", bild=seite, seite=seite, sha256=f"s-{seite}")
    return z


def test_eine_seite_mit_titel_gibt_ein_beispiel_eine_ohne_keines():
    z = _einzeln().antwort("seite_lesen", "s-vorderseite", {"titel": GARTEN["titel"], "autoren": ["Erika Erfunden"]})
    z.antwort("seite_lesen", "s-rueckseite", {"titel": None, "autoren": []})
    (b,) = z.beispiele("seite_lesen")
    assert (b["seite"], b["richtig"]) == ("vorderseite", {"titel": GARTEN["titel"], "autoren": ["Erika Erfunden"]})


def _wahl(liste, *gewaehlt, buch=GARTEN):
    z = Zeilen().buch("e1").dazu("spuren", exemplar="e1", art="ki_eingabe", beleg="ausgabe_waehlen/w")
    z.dazu("ki_eingaben", aufgabe="ausgabe_waehlen", eingabe="w", bild_sha256=None,
           text=json.dumps({"buch": buch, "ausgaben": liste}))
    for minute, index in enumerate(gewaehlt):
        z.antwort("ausgabe_waehlen", "w", {"index": index, "begruendung": "x"}, minute)
    return z.beispiele("ausgabe_waehlen")


def test_die_wahl_nennt_den_platz_der_gescannten_ausgabe():
    fremd = {"titel": "Anderes", "isbn": "9783000000010"}
    (b,) = _wahl([fremd, {"titel": GARTEN["titel"], "isbn": ISBN}], 0, 1)
    assert b["richtig"] == {"index": 1} and b["lesung"]["index"] == 1
    assert [a["antwort"]["index"] for a in b["falsch"]] == [0]
    (b,) = _wahl([fremd], 0)
    assert b["richtig"] == {"index": None} and b["lesung"] is None
    assert _wahl([fremd], 0, buch={"titel": "Anderes", "autor": None}) == [], "gefragt war nach einem anderen Buch"


def test_dieselbe_frage_zu_zwei_gleichen_buechern_steht_einmal_da(tmp_path):
    z = Zeilen().buch("e1").buch("e2").antwort("ausgabe_waehlen", "w", {"index": 0, "begruendung": "x"})
    for e in ("e1", "e2"):
        z.dazu("spuren", exemplar=e, art="ki_eingabe", beleg="ausgabe_waehlen/w")
    z.dazu("ki_eingaben", aufgabe="ausgabe_waehlen", eingabe="w", bild_sha256=None,
           text=json.dumps({"buch": GARTEN, "ausgaben": [{"titel": GARTEN["titel"], "isbn": ISBN}]}))
    assert len(z.beispiele("ausgabe_waehlen")) == 2
    konfig = konfiguration.laden(CONFIG, WURZEL / "prompts")
    zahlen = trainingsdaten.schreibe(z.t, "probe", None, konfig, 0.5, set(), tmp_path / "aus", "probe")
    assert len((tmp_path / "aus" / "ausgabe_waehlen.jsonl").read_text().splitlines()) == 1
    assert zahlen.total() == 1


def test_am_bildrand_gestutzt_wie_in_der_pipeline():
    ragt = {"rahmen": {"x": 0.9, "y": 0.1, "breite": 0.11, "hoehe": 0.5}, "winkel": 0, "boden": 1}
    fremd = {"rahmen": {"x": 0.1, "y": 0.1, "breite": 0.1, "hoehe": 0.5}, "winkel": 0, "boden": 1}
    gestutzt = ragt["rahmen"] | {"breite": 1 - 0.9}
    z = Zeilen().buch("e1", buchruecken=[vorbereiten.fund_kennung("b-e1", gestutzt)])
    (b,) = z.antwort("buchruecken_finden", "foto-e1", {"buchruecken": [fremd, ragt]}).beispiele("buchruecken_finden")
    assert [r["rahmen"] for r in b["richtig"]["buchruecken"]] == [fremd["rahmen"], gestutzt]
    assert b["herkunft"] == [None, "scan"]


def test_fotos_eines_kastens_bleiben_beisammen():
    z = Zeilen()
    for i in range(24):
        r = {"x": 0.1, "y": 0.1, "breite": 0.1, "hoehe": 0.5}
        z.buch(f"e{i}", titel=f"Buch {chr(65 + i)}", kasten=f"K{i // 2}",
               buchruecken=[vorbereiten.fund_kennung(f"b-e{i}", r)])
        z.antwort("buchruecken_finden", f"foto-e{i}", {"buchruecken": [{"rahmen": r, "winkel": 0, "boden": 1}]})
    teil = {b["eingabe"]: b["teil"] for b in z.beispiele("buchruecken_finden")}
    assert all(teil[f"foto-e{i}"] == teil[f"foto-e{i + 1}"] for i in range(0, 24, 2))
    assert set(teil.values()) == {"lernen", "pruefen"}


def test_ein_werk_bleibt_auf_einer_seite_auch_ohne_oder_mit_anderen_autoren():
    z = Zeilen()
    for i in range(16):
        for j, autoren in enumerate((["Erika Erfunden", "Otto Zweiter"], ["Otto Zweiter", "Erika Erfunden"], [])):
            ruecken(z.buch(f"e{i}-{j}", titel=f"Buch {chr(65 + i)}", autoren=autoren), f"e{i}-{j}", {"titel": None})
    teile = {}
    for b in z.beispiele():
        teile.setdefault(b["werk"]["titel"], set()).add(b["teil"])
    assert len(teile) == 16 and all(len(t) == 1 for t in teile.values())
    assert set().union(*teile.values()) == {"lernen", "pruefen"}


@pytest.mark.parametrize("anders", [{}, {"isbn_gescannt": None, "erkennung": "unsicher"}])
def test_ein_zurueckgehaltenes_werk_lernt_auch_von_keinem_anderen_boden(anders):
    """Auch dann nicht, wenn für das Exemplar am zurückgehaltenen Boden selbst nichts bestätigt ist."""
    z = ruecken(Zeilen().buch("e1", **anders), "e1")
    ruecken(ruecken(z.buch("e2", kasten="K02"), "e2").buch("e3", titel="Anderes", kasten="K02"), "e3")
    teil = {b["exemplar"]: b["teil"] for b in z.beispiele(anteil=1e-9, zurueck={"K01.B1"})}
    assert (teil["e2"], teil["e3"]) == ("pruefen", "lernen")


def test_ein_standort_ohne_boden_heisst_wie_im_pilot():
    z = ruecken(Zeilen().buch("e1", boden=None), "e1")
    assert [b["teil"] for b in z.beispiele(anteil=1e-9, zurueck={"K01.ohne-Boden"})] == ["pruefen"]


@pytest.mark.parametrize("gewendet", [False, True])
def test_ohne_mitschrift_wird_dasselbe_bild_nachgerechnet(gewendet, tmp_path):
    from hilfen import seitenbild
    konfig = konfiguration.laden(CONFIG, WURZEL / "prompts")
    roh = seitenbild("Rücken")
    datei = f"bilder/{ids.sha256(roh)}.jpg"
    lager = SimpleNamespace(lesen=lambda sammlung, name: roh if name == datei else None)
    (tmp_path / "bilder").mkdir()
    hole = trainingsdaten._Bilder(Sammlung(Zeilen().t), lager, "probe", konfig, tmp_path).hole
    pfad = hole("ruecken_lesen", "x", datei, gewendet=gewendet)
    erwartet = bilder.gewendet(roh, konfig.grenzen.bild_pixel) if gewendet else roh
    assert (tmp_path / pfad).read_bytes() == erwartet
    assert (tmp_path / hole("seite_lesen", "x", datei)).read_bytes() == vorbereiten.fuer_modell(roh, konfig)
