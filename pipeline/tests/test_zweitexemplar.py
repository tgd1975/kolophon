"""Der ganze Weg: Ein vorgemerktes Buch bekommt ein zweites Exemplar, am Regal ausdrücklich als
neues Buch gescannt (`eigenes_buch`; ohne das gälte das Buch als umgestellt)."""
import json

import pytest
from kolophon_core.hinweise import TITEL_FEHLT, VON_HAND
from kolophon_core.sperre import PRUEFUNG_AUSSTEHT

import nachgestellt
from hilfen import Welt, lege_buch_ab, seite, seitenbild
from kolophon_pipeline.modell import ModellNichtErreichbar
from test_gold_verkauf import (
    Beobachtet, _besondere, _ereignis, _fuer_app, _gelistet, _gueltig_fuer_den_server,
    _korrigieren, _regal, _tabellen, _verkauf, _verpackt, _zu_teuer,
)

FALSCH = {"raum": None, "kasten": "K09", "boden": None}


def _titel(welt) -> str:
    """Ein Titel, den der Testkasten nur einmal hat."""
    ruecken = [(b["boden"], r["exemplar"], r["titel"])
               for b in welt.kasten for r in b["ruecken"] if r["titel"] and not r["rest"]]
    titel = [t for _, _, t in set(ruecken)]
    return next(t for t in sorted(titel) if titel.count(t) == 1)


def _vormerken(welt, exemplar, minute=0):
    _ereignis(welt, "vorgemerkt", {"exemplar": exemplar, "art_des_werts": "persoenlich",
                                   "grund": None}, minute)


def _scan_am_regal(welt, titel, minute) -> str:
    """Scannt anderswo ein neues Buch und läuft; das neue Exemplar."""
    vorher = {e["exemplar"] for e in welt.zeilen("exemplare")}
    _scannen_am(welt, titel, minute, eigenes_buch=True)
    welt.lauf()
    (neu,) = {e["exemplar"] for e in welt.zeilen("exemplare")} - vorher
    return neu


def _verpacken(welt, exemplar, minute):
    _ereignis(welt, "paket_zugeordnet", {"exemplar": exemplar, "paket": "P1"}, minute)


def _doch_verkaufen(welt, exemplar, minute):
    arten = sorted({z["art_des_werts"] for z in _besondere(welt, exemplar)})
    _ereignis(welt, "entscheidung_besonders", {
        "exemplar": exemplar, "entscheidung": "doch_verkaufen", "arten": arten, "notiz": None}, minute)


def _nirgends(welt, exemplar):
    zeile = _verkauf(welt)[exemplar]
    assert exemplar not in _gelistet(welt) | _verpackt(welt)
    assert zeile["zurueckgehalten"] and zeile["weg"] is None and zeile["paket"] is None
    assert zeile["status"] == "zurueckgehalten"
    assert _fuer_app(welt, exemplar)["vorgemerkt"] is True


def _unveraendert(welt):
    stand = welt.abzug()
    welt.lauf()
    assert welt.abzug() == stand


def test_der_ganze_weg(welt):
    titel = _titel(welt)
    alt = _regal(welt)[titel]
    _vormerken(welt, alt)
    neu = _scan_am_regal(welt, titel, 1)
    _verpacken(welt, neu, 2)
    welt.lauf()

    _nirgends(welt, neu)
    (grund,) = _besondere(welt, neu)
    assert (grund["quelle"], grund["art_des_werts"]) == ("regel", "persoenlich")
    assert grund["ausloeser"] == f"persoenlich/zweitexemplar/{alt}"
    assert grund["grund"].startswith("Wegen eines gesperrten gleichen Buchs, laut Bestand in Kasten K01")
    assert titel in grund["grund"]
    assert nachgestellt.isbn_zu(titel) in grund["beleg"] and grund["kasten"] == "K09"
    _unveraendert(welt)

    _doch_verkaufen(welt, neu, 3)
    welt.lauf()
    assert neu in _gelistet(welt) and neu in _verpackt(welt)
    assert not _verkauf(welt)[neu]["zurueckgehalten"]
    assert [z["entscheidung"] for z in _besondere(welt, neu)] == ["doch_verkaufen"]
    _nirgends(welt, alt)
    _unveraendert(welt)


def test_auch_eine_vormerkung_nach_dem_scan_sperrt(welt):
    titel = _titel(welt)
    alt = _regal(welt)[titel]
    neu = _scan_am_regal(welt, titel, 1)
    _verpacken(welt, neu, 2)
    welt.lauf()
    assert neu in _gelistet(welt) and neu in _verpackt(welt) and not _besondere(welt, neu)
    _vormerken(welt, alt, 3)
    welt.lauf()
    _nirgends(welt, neu)
    _unveraendert(welt)


def test_ohne_isbn_am_gegenstueck_zaehlen_titel_und_autor(welt):
    titel = _titel(welt)
    alt = _regal(welt)[titel]
    _korrigieren(welt, alt, "isbn", None, 0)
    _vormerken(welt, alt, 1)
    neu = _scan_am_regal(welt, titel, 2)
    _nirgends(welt, neu)
    assert [z["beleg"] for z in _besondere(welt, neu)] == ["Gleicher Titel und Autor"]


def test_ohne_gesperrtes_gegenstueck_aendert_sich_nichts(welt):
    titel = _titel(welt)
    buecher = _regal(welt)
    _vormerken(welt, buecher[next(t for t in sorted(buecher) if t != titel)])
    neu = _scan_am_regal(welt, titel, 1)
    assert neu in _gelistet(welt) and not _besondere(welt, neu)
    assert not _verkauf(welt)[neu]["zurueckgehalten"]
    _unveraendert(welt)


class _OhneAntwortZumErsten:
    """Die Einordnung zum Buch vom Regal (mit Rückenbild) bleibt aus, die zum Scan kommt."""

    def __init__(self, modell, titel):
        self.modell, self.titel = modell, titel

    def frage(self, anfrage):
        if (anfrage.aufgabe == "buch_einordnen" and anfrage.bild is not None
                and json.loads(anfrage.text).get("titel") == self.titel):
            raise ModellNichtErreichbar("aus", abgerechnet=False)
        return self.modell.frage(anfrage)


def _erstes_ungeprueft(welt, titel) -> str:
    welt.modell = _OhneAntwortZumErsten(welt.modell, titel)
    welt.lege_ab()
    welt.lauf()
    welt.lauf()  # Was nach dem Ausfall nicht mehr gefragt wurde
    alt = {e["gelesen_titel"]: e["exemplar"] for e in welt.zeilen("exemplare")}[titel]
    assert _verkauf(welt)[alt]["hinweis"] == PRUEFUNG_AUSSTEHT
    return alt


def test_das_zweite_exemplar_wartet_auf_die_pruefung_des_ersten(welt):
    titel = _titel(welt)
    echt = welt.modell
    alt = _erstes_ungeprueft(welt, titel)
    neu = _scan_am_regal(welt, titel, 1)
    _verpacken(welt, neu, 2)
    welt.lauf()
    zeile = _verkauf(welt)[neu]
    assert neu not in _gelistet(welt) | _verpackt(welt)
    assert zeile["hinweis"] == PRUEFUNG_AUSSTEHT and zeile["weg"] is None
    assert not zeile["zurueckgehalten"] and not _besondere(welt, neu)  # nur ein Warten
    stand = _tabellen(welt)
    welt.lauf()  # Ohne Modell kommt nur der gescheiterte Versuch in `ki_antworten` dazu
    assert _tabellen(welt) == stand

    welt.modell = echt
    welt.lauf()
    assert {alt, neu} <= set(_verkauf(welt)) and neu in _gelistet(welt) and neu in _verpackt(welt)


def test_auf_ein_erstes_mit_hindernis_wartet_niemand(welt):
    titel = _titel(welt)
    alt = _regal(welt)[titel]
    _korrigieren(welt, alt, "titel", None, 0)
    welt.lauf()
    assert _verkauf(welt)[alt]["hinweis"] == TITEL_FEHLT
    neu = _scan_am_regal(welt, titel, 1)
    assert neu in _gelistet(welt)


def test_auch_ein_freigegebenes_erstes_laesst_warten_solange_die_antwort_aussteht(welt):
    titel = _titel(welt)
    echt = welt.modell
    alt = _erstes_ungeprueft(welt, titel)
    _vormerken(welt, alt, 0)
    _ereignis(welt, "entscheidung_besonders", {
        "exemplar": alt, "entscheidung": "doch_verkaufen", "arten": ["persoenlich"], "notiz": None}, 1)
    neu = _scan_am_regal(welt, titel, 2)
    assert neu not in _gelistet(welt) and _verkauf(welt)[neu]["hinweis"] == PRUEFUNG_AUSSTEHT
    welt.modell = echt
    welt.lauf()
    assert neu in _gelistet(welt) and not _besondere(welt, neu)


def test_ein_nachfoto_am_ersten_laesst_das_zweite_warten_auch_nach_der_freigabe(welt):
    titel = _titel(welt)
    alt = _regal(welt)[titel]
    neu = _scan_am_regal(welt, titel, 1)
    _verpacken(welt, neu, 2)
    _vormerken(welt, alt, 3)
    welt.lauf()
    for exemplar, minute in ((alt, 4), (neu, 5)):
        _doch_verkaufen(welt, exemplar, minute)
    welt.lauf()
    assert neu in _gelistet(welt) and neu in _verpackt(welt)

    konfig = welt.konfig
    welt.konfig = _zu_teuer(konfig, "seite_lesen")
    lege_buch_ab(welt, [("vorderseite", seitenbild("Nachfoto"), seite(titel=titel))],
                 exemplar=alt, zeit="2026-11-02T12:00:00Z")
    welt.lauf()
    assert neu not in _gelistet(welt) | _verpackt(welt)
    assert _verkauf(welt)[neu]["hinweis"] == PRUEFUNG_AUSSTEHT
    welt.konfig = konfig
    welt.lauf()
    assert neu in _gelistet(welt) and neu in _verpackt(welt)


def test_auch_ein_zweites_mit_hindernis_zeigt_dass_noch_etwas_aussteht(welt):
    titel = _titel(welt)
    echt = welt.modell
    _erstes_ungeprueft(welt, titel)
    neu = _scan_am_regal(welt, titel, 1)
    _korrigieren(welt, neu, "titel", None, 2)
    welt.lauf()
    assert _verkauf(welt)[neu]["hinweis"] == PRUEFUNG_AUSSTEHT
    welt.modell = echt
    welt.lauf()
    assert _verkauf(welt)[neu]["hinweis"] == TITEL_FEHLT


def test_die_spaete_antwort_findet_die_vormerkung_und_das_zweite_war_nie_in_der_liste(welt):
    titel = _titel(welt)
    echt = welt.modell
    alt = _erstes_ungeprueft(welt, titel)
    neu = _scan_am_regal(welt, titel, 1)
    _verpacken(welt, neu, 2)
    welt.lauf()
    assert neu not in _gelistet(welt) | _verpackt(welt)
    _vormerken(welt, alt, 3)
    welt.modell = echt
    welt.lauf()
    _nirgends(welt, neu)
    _nirgends(welt, alt)
    _unveraendert(welt)


def test_auf_ein_erstes_mit_unbrauchbarer_antwort_wartet_niemand(welt):
    titel = _titel(welt)
    welt.modell.einordnungen[titel] = {"unsinn": True}
    alt = _regal(welt)[titel]
    welt.lauf()
    welt.lauf()
    assert _verkauf(welt)[alt]["hinweis"] == VON_HAND
    welt.modell.einordnungen.clear()
    neu = _scan_am_regal(welt, titel, 1)
    assert neu in _gelistet(welt)


# --- Jede Richtung, jeder Weg zur gescannten ISBN ---

def _scannen_am(welt, titel, minute, standort=FALSCH, **daten):
    _ereignis(welt, "isbn_gescannt",
              {"isbn": nachgestellt.isbn_zu(titel), "standort": standort} | daten, minute)


def test_vorgemerkt_am_gescannten_eintrag_sperrt_auch_das_buch_vom_regal(welt):
    titel = _titel(welt)
    alt = _regal(welt)[titel]
    neu = _scan_am_regal(welt, titel, 1)
    _vormerken(welt, neu, 2)
    _scannen_am(welt, titel, 3, {"raum": None, "kasten": "K01", "boden": None})
    welt.lauf()
    assert _verkauf(welt)[alt]["isbn_aus_scan"]
    _nirgends(welt, neu)
    _nirgends(welt, alt)
    _unveraendert(welt)


def test_ein_foto_nach_scan_und_vormerkung_ist_ueber_die_isbn_gesperrt(welt):
    titel = _titel(welt)
    _scannen_am(welt, titel, 0)
    welt.lauf()
    (scan,) = {e["exemplar"] for e in welt.zeilen("exemplare")}
    _vormerken(welt, scan, 1)
    foto = _regal(welt)[titel]
    # Ohne Fach gescannt und dann fotografiert: ein Buch, und es bleibt gesperrt
    assert foto == scan
    _nirgends(welt, foto)
    _unveraendert(welt)


def _zwei_wohnungen(welt):
    """K01 steht in der einen Wohnung, K02 in der anderen: Dort ist es sicher ein zweites Buch."""
    for nummer, (wohnung, kasten) in enumerate((("Nord", "K01"), ("Süd", "K02")), start=1):
        welt.ereignis("regal_beschrieben", {
            "regal": f"00000000-0000-4000-8000-00000000000{nummer}", "wohnung": wohnung,
            "zimmer": "Lesezimmer", "name": "Regal", "kaesten": [
                {"kasten": kasten, "buchstabe": "A", "spalte": 1, "ebene": 1, "aufsatz": False,
                 "faecher": [{"boden": "B1"}]}]}, zeit="2026-11-01T09:00:00Z")


def test_eine_einzelaufnahme_mit_barcode_zaehlt_auch_nach_titel_und_autor(welt):
    _zwei_wohnungen(welt)
    titel = _titel(welt)
    alt = _regal(welt)[titel]
    autoren = _verkauf(welt)[alt]["autoren"]
    _korrigieren(welt, alt, "isbn", None, 0)
    _vormerken(welt, alt, 1)
    vorher = set(_verkauf(welt))
    lege_buch_ab(welt, [("rueckseite", seitenbild("Rueckseite"), seite(titel=titel, autoren=autoren))],
                 barcode=nachgestellt.isbn_zu(titel), zeit="2026-11-02T11:00:00Z", kasten="K02")
    welt.lauf()
    (neu,) = set(_verkauf(welt)) - vorher
    _nirgends(welt, neu)


def test_vom_scan_angelegt_bleibt_auch_ohne_isbn_erfasst(welt):
    titel = _titel(welt)
    alt = _regal(welt)[titel]
    neu = _scan_am_regal(welt, titel, 1)
    _korrigieren(welt, neu, "isbn", None, 2)
    _vormerken(welt, alt, 3)
    welt.lauf()
    _nirgends(welt, neu)


def _doppel(welt) -> tuple[str, str, str]:
    """Ein Titel, den der Testkasten zweimal hat, und seine beiden Exemplare."""
    _regal(welt)
    je = {}
    for e in welt.zeilen("exemplare"):
        je.setdefault(e["gelesen_titel"], []).append(e["exemplar"])
    titel, (eins, zwei) = next((t, x) for t, x in sorted(je.items(), key=str) if t and len(x) == 2)
    return titel, eins, zwei


def test_bei_einem_echten_doppel_fragt_die_app_auch_beim_zweiten(welt):
    _, eins, zwei = _doppel(welt)
    _vormerken(welt, eins)
    welt.lauf()
    (grund,) = _besondere(welt, zwei)
    assert grund["ausloeser"] == f"persoenlich/zweitexemplar/{eins}"
    assert _verkauf(welt)[zwei]["zurueckgehalten"]
    _unveraendert(welt)
    _doch_verkaufen(welt, zwei, 1)
    welt.lauf()
    assert not _verkauf(welt)[zwei]["zurueckgehalten"] and _verkauf(welt)[eins]["zurueckgehalten"]


def test_gleicher_titel_ohne_scan_und_mit_anderer_isbn_bleibt_frei(welt):
    _, eins, zwei = _doppel(welt)
    _korrigieren(welt, zwei, "isbn", "9783161484100", 0)
    _vormerken(welt, eins, 1)
    welt.lauf()
    assert not _verkauf(welt)[zwei]["zurueckgehalten"] and not _besondere(welt, zwei)


# --- Was bleibt und was noch einmal gefragt wird ---

def test_die_eigene_vormerkung_bleibt_neben_dem_grund_vom_anderen(welt):
    titel = _titel(welt)
    alt = _regal(welt)[titel]
    _vormerken(welt, alt)
    neu = _scan_am_regal(welt, titel, 1)
    _ereignis(welt, "vorgemerkt",
              {"exemplar": neu, "art_des_werts": "historisch", "grund": "Zettel"}, 2)
    welt.lauf()
    assert {(z["quelle"], z["art_des_werts"]) for z in _besondere(welt, neu)} >= {
        ("hand", "historisch"), ("regel", "persoenlich")}
    _ereignis(welt, "entscheidung_besonders", {
        "exemplar": neu, "entscheidung": "doch_verkaufen", "arten": ["persoenlich"], "notiz": None}, 3)
    welt.lauf()
    _nirgends(welt, neu)


def test_zweimal_falsch_gescannt_wird_jedes_einzeln_entschieden(welt):
    titel = _titel(welt)
    alt = _regal(welt)[titel]
    _vormerken(welt, alt)
    vorher = set(_verkauf(welt))
    _scannen_am(welt, titel, 1, eigenes_buch=True)
    _scannen_am(welt, titel, 2, eigenes_buch=True)
    welt.lauf()
    eins, zwei = sorted(set(_verkauf(welt)) - vorher)
    _nirgends(welt, eins)
    _nirgends(welt, zwei)
    _unveraendert(welt)
    _doch_verkaufen(welt, eins, 3)
    welt.lauf()
    assert eins in _gelistet(welt)
    _nirgends(welt, zwei)
    _nirgends(welt, alt)

    # Wer danach das andere behält, wird beim freigegebenen noch einmal gefragt
    _ereignis(welt, "entscheidung_besonders", {
        "exemplar": zwei, "entscheidung": "behalten", "arten": ["persoenlich"], "notiz": None}, 4)
    welt.lauf()
    assert eins not in _gelistet(welt)
    assert "unbestimmt" in {z["art_des_werts"] for z in _besondere(welt, eins)}
    _doch_verkaufen(welt, eins, 5)
    welt.lauf()
    assert eins in _gelistet(welt)
    _unveraendert(welt)


def test_behalten_am_ersten_nach_der_freigabe_des_zweiten_aendert_nichts(welt):
    titel = _titel(welt)
    alt = _regal(welt)[titel]
    _vormerken(welt, alt)
    neu = _scan_am_regal(welt, titel, 1)
    _doch_verkaufen(welt, neu, 2)
    welt.lauf()
    _ereignis(welt, "entscheidung_besonders", {
        "exemplar": alt, "entscheidung": "behalten", "arten": ["persoenlich"], "notiz": None}, 3)
    welt.lauf()
    assert neu in _gelistet(welt)


def test_die_freigabe_des_ersten_gibt_das_zweite_nicht_frei(welt):
    titel = _titel(welt)
    alt = _regal(welt)[titel]
    _vormerken(welt, alt)
    neu = _scan_am_regal(welt, titel, 1)
    _doch_verkaufen(welt, alt, 2)
    welt.lauf()
    _nirgends(welt, neu)
    _unveraendert(welt)
    _doch_verkaufen(welt, neu, 3)
    welt.lauf()
    assert neu in _gelistet(welt) and alt not in {
        z["exemplar"] for z in welt.zeilen("verkauf") if z["zurueckgehalten"]}


def test_der_grund_folgt_dem_standort_des_ersten(welt):
    titel = _titel(welt)
    alt = _regal(welt)[titel]
    _vormerken(welt, alt)
    neu = _scan_am_regal(welt, titel, 1)
    (vorher,) = _besondere(welt, neu)
    _ereignis(welt, "standort_geaendert", {
        "exemplar": alt, "standort": {"raum": None, "kasten": "K07", "boden": "B3"}}, 2)
    welt.lauf()
    (grund,) = _besondere(welt, neu)
    assert "Kasten K07, Boden B3" in grund["grund"] and grund["zeitpunkt"] == vorher["zeitpunkt"]
    _unveraendert(welt)


def test_nur_eine_neue_art_am_ersten_sperrt_das_freigegebene_zweite_wieder(welt):
    titel = _titel(welt)
    alt = _regal(welt)[titel]
    _vormerken(welt, alt)
    neu = _scan_am_regal(welt, titel, 1)
    _doch_verkaufen(welt, neu, 2)
    welt.lauf()
    _vormerken(welt, alt, 3)  # dieselbe Art
    welt.lauf()
    assert neu in _gelistet(welt)
    _ereignis(welt, "vorgemerkt",
              {"exemplar": alt, "art_des_werts": "historisch", "grund": None}, 4)
    welt.lauf()
    _nirgends(welt, neu)


def test_korrekturen_am_ersten_nehmen_den_grund_nicht_zurueck(welt):
    titel = _titel(welt)
    alt = _regal(welt)[titel]
    _vormerken(welt, alt)
    neu = _scan_am_regal(welt, titel, 1)
    _korrigieren(welt, alt, "isbn", "9783161484100", 2)
    _korrigieren(welt, alt, "titel", "Ganz anders", 3)
    welt.lauf()
    _nirgends(welt, neu)
    _unveraendert(welt)


def test_die_gleiche_isbn_genuegt_auch_bei_anderem_titel(welt):
    titel = _titel(welt)
    alt = _regal(welt)[titel]
    _korrigieren(welt, alt, "titel", "Ganz etwas anderes", 0)
    _vormerken(welt, alt, 1)
    _nirgends(welt, _scan_am_regal(welt, titel, 2))


def test_die_verworfene_isbn_schuetzt_auch_neben_einem_anderen_scan(welt):
    titel = _titel(welt)
    alt = _regal(welt)[titel]
    _ereignis(welt, "isbn_gescannt", {
        "exemplar": alt, "isbn": nachgestellt.isbn_zu("Kennt kein Katalog")}, 0)
    _korrigieren(welt, alt, "titel", "Ganz etwas anderes", 1)
    _vormerken(welt, alt, 2)
    _nirgends(welt, _scan_am_regal(welt, titel, 3))


@pytest.mark.parametrize("isbn", ["9783161484100", None])
def test_mit_einer_isbn_von_hand_zaehlt_die_verworfene_nicht(welt, isbn):
    titel = _titel(welt)
    alt = _regal(welt)[titel]
    _korrigieren(welt, alt, "titel", "Ganz etwas anderes", 0)
    _korrigieren(welt, alt, "isbn", isbn, 0)
    _vormerken(welt, alt, 1)
    neu = _scan_am_regal(welt, titel, 2)
    assert neu in _gelistet(welt) and not _besondere(welt, neu)
    _nirgends(welt, alt)


def test_nach_bestaetigter_anderer_ausgabe_zaehlt_die_gescannte_isbn_weiter(welt):
    buecher = _regal(welt)
    titel = _titel(welt)
    alt = buecher[titel]
    fremd = next(z for z in welt.zeilen("ausgaben")
                 if z["isbn"] and z["isbn"] != nachgestellt.isbn_zu(titel))
    _ereignis(welt, "isbn_gescannt", {"exemplar": alt, "isbn": nachgestellt.isbn_zu(titel)}, 1)
    _ereignis(welt, "ausgabe_bestaetigt", {"exemplar": alt, "ausgabe": fremd["ausgabe"]}, 2)
    _vormerken(welt, alt, 3)
    _nirgends(welt, _scan_am_regal(welt, titel, 4))


def test_ohne_katalog_bleibt_das_zweite_draussen_bis_beides_feststeht(welt):
    titel = _titel(welt)
    welt.lege_ab()
    welt.lauf(abruf=None)
    alt = {e["gelesen_titel"]: e["exemplar"] for e in welt.zeilen("exemplare")}[titel]
    _vormerken(welt, alt)
    vorher = set(_verkauf(welt))
    _scannen_am(welt, titel, 1, eigenes_buch=True)
    welt.lauf(abruf=None)
    (neu,) = set(_verkauf(welt)) - vorher
    assert neu not in _gelistet(welt)
    welt.lauf()
    _nirgends(welt, neu)


def _vor_der_vormerkung(ordner, kasten):
    """Das zweite Exemplar steht in Liste und Paket, das erste wird gerade vorgemerkt."""
    welt = Welt(ordner, kasten, speicher=Beobachtet())
    titel = _titel(welt)
    alt = _regal(welt)[titel]
    neu = _scan_am_regal(welt, titel, 1)
    _verpacken(welt, neu, 2)
    welt.lauf()
    assert neu in _gelistet(welt) and neu in _verpackt(welt)
    _vormerken(welt, alt, 3)

    def pruefen():
        _gueltig_fuer_den_server(welt)
        verkauf = _verkauf(welt)
        if verkauf[alt]["zurueckgehalten"]:
            assert verkauf[neu]["zurueckgehalten"]

    welt.speicher.zaehler, welt.speicher.pruefen = 0, pruefen
    return welt, neu


def test_abbruch_bei_jedem_schreiben_laesst_das_zweite_exemplar_nie_allein_frei(
        tmp_path, kleiner_kasten):
    welt, neu = _vor_der_vormerkung(tmp_path / "ganz", kleiner_kasten)
    welt.lauf()
    _nirgends(welt, neu)
    schreibzugriffe, soll = welt.speicher.zaehler, _tabellen(welt)

    for bei in range(1, schreibzugriffe + 1):
        welt, _ = _vor_der_vormerkung(tmp_path / str(bei), kleiner_kasten)
        welt.speicher.bei = bei
        with pytest.raises(RuntimeError):
            welt.lauf()
        welt.speicher.pruefen()
        welt.lauf()
        assert _tabellen(welt) == soll, f"Abbruch beim {bei}. Schreiben"
