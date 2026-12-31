"""Der künstliche Testkasten durch alle Schritte bis Silber, mit nachgestellten Antworten."""
from collections import Counter

import kolophon_contracts as vertrag
import pytest

from hilfen import Welt
from kolophon_pipeline.lauf import SCHRITTE


def _titel_je_boden(kasten) -> Counter:
    """Laut Wahrheit: je Exemplar einmal sein Titel, auch gleiche Titel mehrfach."""
    buecher = {(b["boden"], r["exemplar"]): r["titel"]
               for b in kasten for r in b["ruecken"] if not r["rest"]}
    return Counter((boden, titel) for (boden, _), titel in buecher.items())


def _gefunden(welt) -> Counter:
    boden = {s["exemplar"]: int(s["boden"].removeprefix("B"))
             for s in welt.zeilen("standorte") if s["gueltig_bis"] is None}
    return Counter((boden[e["exemplar"]], e["gelesen_titel"]) for e in welt.zeilen("exemplare"))


@pytest.fixture(scope="module")
def durchlauf(tmp_path_factory, kasten_vorlage):
    welt = Welt(tmp_path_factory.mktemp("durchlauf"), kasten_vorlage)
    welt.lege_ab()
    welt.lauf()
    return welt


def test_jedes_buch_des_kastens_steht_in_silber(durchlauf):
    wahrheit, gefunden = _titel_je_boden(durchlauf.kasten), _gefunden(durchlauf)
    assert not wahrheit - gefunden
    assert len(durchlauf.zeilen("fotos")) == len(durchlauf.kasten)
    assert {z["stand"] for z in durchlauf.zeilen("auftraege")} == {"verarbeitet"}


def test_kein_buch_wird_doppelt_gezaehlt(durchlauf):
    assert _gefunden(durchlauf) == _titel_je_boden(durchlauf.kasten)


def test_doppelexemplare_bleiben_zwei(durchlauf):
    wahrheit, gefunden = _titel_je_boden(durchlauf.kasten), _gefunden(durchlauf)
    doppelte = [schluessel for schluessel, zahl in wahrheit.items() if zahl == 2]
    assert doppelte
    assert all(gefunden[schluessel] == 2 for schluessel in doppelte)


def test_unlesbares_bleibt_leer(durchlauf):
    unlesbare = [e for e in durchlauf.zeilen("exemplare") if e["gelesen_titel"] is None]
    assert len(unlesbare) == 1
    assert (unlesbare[0]["erkennung"], unlesbare[0]["ausgabe"], unlesbare[0]["gelesen_autor"]) == (
        "unlesbar", None, None)


def test_silber_hat_ausschnitt_standort_ausgabe_und_kleine_bilder(durchlauf):
    exemplare = durchlauf.zeilen("exemplare")
    ausgaben = {a["ausgabe"] for a in durchlauf.zeilen("ausgaben")}
    ordner = durchlauf.ablage.ordner(durchlauf.sammlung)
    for e in exemplare:
        assert (ordner / "bilder" / f"{e['ruecken_sha256']}.jpg").is_file()
        assert (ordner / "bilder" / "klein" / f"{e['ruecken_sha256']}.jpg").is_file()
        assert (ordner / "bilder" / "gross" / f"{e['ruecken_sha256']}.jpg").is_file()
        if e["gelesen_titel"]:
            assert e["ausgabe"] in ausgaben
    orte = [s for s in durchlauf.zeilen("standorte") if s["gueltig_bis"] is None]
    assert len(orte) == len(exemplare)
    assert {(s["kasten"], s["boden"]) for s in orte} == {("K01", "B1"), ("K01", "B2")}


def test_rohantworten_liegen_in_bronze(durchlauf):
    antworten = durchlauf.zeilen("ki_antworten")
    assert len(antworten) == len(durchlauf.modell.aufrufe)
    for z in antworten:
        assert z["rohantwort"] and z["gueltig"] and z["modell"] and z["prompt_version"]
        assert z["eingabe_token"] == 1000 and z["ausgabe_token"] == 100 and z["kosten_usd"] > 0
    kataloge = durchlauf.zeilen("katalogantworten")
    assert sorted(z["anfrage"] for z in kataloge) == sorted(durchlauf.kataloge.abrufe)
    assert all(z["status"] == 200 and z["rohantwort"] for z in kataloge)


def test_eintraege_fuer_die_apps_passen_zum_vertrag(durchlauf):
    stand = durchlauf.stand()
    vertrag.pruefe("ablage/stand", stand)
    assert stand["letzte_aenderung"] == len(durchlauf.zeilen("aenderungen")) > 0
    assert stand["letzte_rueckmeldung"] == len(durchlauf.zeilen("rueckmeldungen")) > 0
    arten = Counter(z["art"] for z in durchlauf.zeilen("rueckmeldungen"))
    exemplare = len(durchlauf.zeilen("exemplare"))
    assert (arten["foto"], arten["boden"], arten["kasten"], arten["buch"]) == (6, 2, 1, exemplare)


def test_zweiter_lauf_aendert_keine_zeile_und_keine_nummer(welt):
    welt.lege_ab()
    welt.lauf()
    vorher = welt.abzug()
    aufrufe, abrufe = len(welt.modell.aufrufe), len(welt.kataloge.abrufe)
    welt.uhr.weiter(days=1)
    k = welt.lauf()
    assert welt.abzug() == vorher
    assert not k.tabellen.geaendert
    assert (len(welt.modell.aufrufe), len(welt.kataloge.abrufe)) == (aufrufe, abrufe)


def test_neu_rechnen_braucht_keinen_neuen_aufruf(welt):
    welt.lege_ab()
    welt.lauf()
    silber = welt.zeilen("exemplare"), welt.zeilen("ausgaben"), welt.zeilen("standorte")
    for schema, tabelle in list(welt.speicher.daten):
        if vertrag.tabelle(tabelle)["schicht"] != "bronze":
            del welt.speicher.daten[schema, tabelle]
    welt.lauf(modell=None, abruf=None)
    nach = welt.zeilen("exemplare"), welt.zeilen("ausgaben"), welt.zeilen("standorte")
    for alt, neu in zip(silber, nach):
        assert sorted(map(repr, alt)) == sorted(map(repr, neu))


def _ohne_datenbestand(welt) -> dict:
    """Die Kennung des Datenbestands ist je Sammlung zufällig."""
    abzug = welt.abzug()
    stand = welt.stand()
    del stand["datenbestand"]
    abzug["dateien"]["stand.json"] = stand
    return abzug


class Abbruch(Exception):
    pass


@pytest.fixture(scope="module")
def ohne_abbruch(tmp_path_factory, kleiner_kasten):
    welt = Welt(tmp_path_factory.mktemp("ohne_abbruch"), kleiner_kasten)
    welt.lege_ab()
    welt.lauf()
    return _ohne_datenbestand(welt)


@pytest.mark.parametrize("nach", [name for name, _ in SCHRITTE])
def test_abbruch_nach_jedem_schritt_endet_im_selben_stand(welt, ohne_abbruch, nach):
    welt.lege_ab()

    def abbrechen(name):
        if name == nach:
            raise Abbruch

    with pytest.raises(Abbruch):
        welt.lauf(abbrechen)
    welt.lauf()
    assert _ohne_datenbestand(welt) == ohne_abbruch


@pytest.mark.parametrize("beim_aufruf", [1, 3, 12, 40])
def test_abbruch_mitten_in_einem_schritt_verliert_keine_bezahlte_antwort(
        welt, ohne_abbruch, beim_aufruf):
    welt.lege_ab()
    echtes, zaehler = welt.modell.frage, []

    def bricht(anfrage):
        zaehler.append(1)
        if len(zaehler) == beim_aufruf:
            raise Abbruch
        return echtes(anfrage)

    welt.modell.frage = bricht
    with pytest.raises(Abbruch):
        welt.lauf()
    welt.modell.frage = echtes
    welt.lauf()
    assert _ohne_datenbestand(welt) == ohne_abbruch
    # Jede Anfrage ging genau einmal durch
    assert len(welt.modell.aufrufe) == len(welt.zeilen("ki_antworten"))


def test_abbruch_beim_schreiben_wird_nachgeholt(welt, ohne_abbruch):
    welt.lege_ab()
    speicher, echt = welt.speicher, welt.speicher.aendern

    def bricht(schema, tabelle, zeilen):
        if tabelle == "exemplare":
            raise Abbruch
        echt(schema, tabelle, zeilen)

    speicher.aendern = bricht
    with pytest.raises(Abbruch):
        welt.lauf()
    speicher.aendern = echt
    welt.lauf()
    assert _ohne_datenbestand(welt) == ohne_abbruch


def test_ohne_bewegung_trennt_das_zeichen_die_boeden(tmp_path, kasten_vorlage):
    """Wie die Erfassungs-App heute: von Hand ausgelöst, ohne Bewegung."""
    welt = Welt(tmp_path / "ablage", kasten_vorlage)
    welt.lege_ab(zeichen=True)
    welt.lauf()
    fotos = sorted(welt.zeilen("fotos"), key=lambda f: f["reihenfolge"])
    assert {(f["bewegung_x"], f["bewegung_y"]) for f in fotos} == {(None, None)}
    assert [f["naechster_boden"] for f in fotos] == [False, False, False, True, False, False]
    assert _gefunden(welt) == _titel_je_boden(kasten_vorlage)
    assert {boden for boden, _ in _gefunden(welt)} == {1, 2}
