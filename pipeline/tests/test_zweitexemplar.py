"""Der ganze Weg: Ein Scan mit falschem Standort legt ein vorgemerktes Buch ein zweites Mal an."""
import json

import pytest
from kolophon_core.hinweise import TITEL_FEHLT
from kolophon_core.sperre import PRUEFUNG_AUSSTEHT

import nachgestellt
from hilfen import Welt
from kolophon_pipeline.modell import ModellNichtErreichbar
from test_gold_verkauf import (
    Beobachtet, _antwort, _besondere, _ereignis, _fuer_app, _gelistet, _gueltig_fuer_den_server,
    _korrigieren, _regal, _tabellen, _verkauf, _verpackt,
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
    """Scannt am falschen Standort und läuft; das neue Exemplar."""
    vorher = {e["exemplar"] for e in welt.zeilen("exemplare")}
    _ereignis(welt, "isbn_gescannt",
              {"isbn": nachgestellt.isbn_zu(titel), "standort": FALSCH}, minute)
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
    assert "Kasten K01" in grund["grund"] and titel in grund["grund"]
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


def test_auch_ein_grund_der_ki_am_gegenstueck_sperrt(welt):
    titel = _titel(welt)
    welt.modell.einordnungen[titel] = _antwort(merkmale=["erstausgabe_moeglich"])
    alt = _regal(welt)[titel]
    welt.modell.einordnungen.clear()
    neu = _scan_am_regal(welt, titel, 1)
    _nirgends(welt, neu)
    assert {z["ausloeser"] for z in _besondere(welt, neu)} >= {f"bibliophil/zweitexemplar/{alt}"}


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


def test_auf_ein_nach_entscheidung_freies_erstes_wartet_niemand(welt):
    titel = _titel(welt)
    alt = _erstes_ungeprueft(welt, titel)
    _vormerken(welt, alt, 0)
    _ereignis(welt, "entscheidung_besonders", {
        "exemplar": alt, "entscheidung": "doch_verkaufen", "arten": ["persoenlich"], "notiz": None}, 1)
    neu = _scan_am_regal(welt, titel, 2)
    assert neu in _gelistet(welt) and not _besondere(welt, neu)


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
