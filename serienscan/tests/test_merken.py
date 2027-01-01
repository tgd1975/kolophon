"""Merken und Vergessen: Was gesendet ist, gilt, bis der Server es zeigt (contracts/README.md, „Stand“)."""
import pytest

import nachgestellt
from nachgestellt import ANDERE, DRITTE, ISBN, Welt, ausgabe, exemplar, kasten, kennung, meldung
from kolophon_serienscan import abgleich
from kolophon_serienscan.sitzung import SitzungsFehler
from kolophon_serienscan.warteschlange import Warteschlange


SPAETER = "2027-01-01T10:01:00Z"  # ein Lauf, der nach der Annahme begonnen hat


def gesendet(welt):
    return Warteschlange(welt.ordner).gesendet()


def lauf(welt, stand=SPAETER):
    welt.fern.stand = stand
    assert welt.sitzung.verbinde()


def zaehler(welt):
    z = welt.sitzung.ansicht()["zaehler"]
    return z["gescannt"], z["buecher"]


def test_angenommenes_gilt_bis_der_stand_juenger_ist_als_die_annahme(welt):
    welt.lies(ISBN)
    welt.sende()
    welt.fern.exemplare[0]["isbn_gescannt"] = ISBN  # schon sichtbar, aber der Stand ist noch alt
    lauf(welt, nachgestellt.ZEIT)
    assert len(gesendet(welt)) == 1
    welt.fern.stand = None  # nie gelaufen
    welt.sitzung.verbinde()
    assert len(gesendet(welt)) == 1
    lauf(welt)
    assert gesendet(welt) == []


def test_am_handy_geleert_laesst_sich_das_buch_wieder_scannen(welt):
    welt.lies(ISBN)
    welt.sende()
    lauf(welt)  # verarbeitet und am Handy wieder geleert, bevor neu geladen wird
    assert gesendet(welt) == []
    assert welt.lies(ISBN)["ton"] == "ok"
    assert len(welt.sende()) == 2


def test_am_handy_geaendert_gilt_der_server(welt):
    welt.lies(ISBN)
    welt.sende()
    welt.fern.exemplare[0]["isbn_gescannt"] = DRITTE
    lauf(welt)
    assert gesendet(welt) == []
    assert welt.lies(ISBN)["ton"] == "zweifel"


def test_eine_gewaehlte_ausgabe_weicht_der_spaeteren_korrektur(welt):
    welt.sitzung.fertig()
    buch = next(b for b in welt.sitzung.ansicht()["ohne_scan"] if b["exemplar"] == kennung(2))
    welt.sitzung.waehle_ausgabe(kennung(2), buch["vorschlaege"][0]["ausgabe"])
    welt.sende()
    welt.fern.exemplare[1].update(ausgabe=kennung(1001), bestaetigt=True)  # anders korrigiert
    lauf(welt)
    assert gesendet(welt) == []
    buch = next(b for b in welt.sitzung.ansicht()["ohne_scan"] if b["exemplar"] == kennung(2))
    assert (buch["gewaehlt"], buch["bestaetigt"]) == (None, True)


def neues_buch(tmp_path):
    welt = Welt(tmp_path, kasten()).start()
    welt.lies(DRITTE)
    welt.sitzung.klaere(welt.zweifel[0]["kennung"], "neu")
    welt.sende()
    return welt


def test_ein_neues_buch_bleibt_gemerkt_solange_der_server_es_nicht_zeigt(tmp_path):
    welt = neues_buch(tmp_path)
    lauf(welt)  # der Lauf hat den Scan offen gelassen
    welt.sitzung.zur_wahl()
    welt.sitzung.waehle("K02", None)
    welt.sitzung.zur_wahl()
    welt.sitzung.waehle("K01", None)
    assert welt.lies(DRITTE)["ton"] == "schon"
    assert zaehler(welt) == (1, 3)

    neu = Welt(tmp_path, welt.fern).start()
    welt.fern.weg = True
    neu.sitzung.verbinde()
    welt.fern.weg = False
    assert neu.lies(DRITTE)["ton"] == "schon"
    assert zaehler(neu) == (1, 3)
    assert len(neu.sende()) == 1 and neu.zweifel == []
    neu.sitzung.fertig()
    assert [w["isbn"] for w in neu.sitzung.ansicht()["wartet_am_server"]] == [DRITTE]

    welt.fern.exemplare.append(exemplar(5, gescannt=DRITTE, position=9))
    lauf(neu)
    assert gesendet(neu) == [] and neu.sitzung.ansicht()["wartet_am_server"] == []
    assert zaehler(neu) == (1, 4)


def test_vor_dem_lauf_wartet_noch_nichts_am_server(tmp_path):
    welt = neues_buch(tmp_path)
    welt.sitzung.fertig()
    assert welt.sitzung.ansicht()["wartet_am_server"] == []


def test_nicht_mehr_merken(tmp_path):
    welt = neues_buch(tmp_path)
    (eintrag,) = gesendet(welt)
    with pytest.raises(SitzungsFehler):
        welt.sitzung.vergiss(eintrag["kennung"])  # noch kein Lauf seit der Annahme
    welt.sitzung.fertig()
    lauf(welt)
    (wartet,) = welt.sitzung.ansicht()["wartet_am_server"]
    welt.sitzung.vergiss(wartet["kennung"])
    assert gesendet(welt) == [] and zaehler(welt) == (0, 3)


def test_zwei_neue_buecher_derselben_isbn_werden_einzeln_vergessen(tmp_path):
    zwei = [ausgabe(n, ISBN, "Zwei Auflagen") for n in (1, 2)]
    buecher = [exemplar(n, position=n) for n in (1, 2)]
    fern = nachgestellt.Server(buecher, [], [meldung(e, vorschlaege=zwei) for e in buecher])
    welt = Welt(tmp_path, fern).start()
    for grund in ("mehrere", "zweites"):
        welt.lies(ISBN)
        (zweifel,) = welt.zweifel
        assert (zweifel["grund"], zweifel["neu"]) == (grund, True)
        welt.sitzung.klaere(zweifel["kennung"], "neu")
    assert len(welt.sende()) == 2
    fern.exemplare.append(exemplar(5, gescannt=ISBN, position=8))
    lauf(welt)
    assert len(gesendet(welt)) == 1 and zaehler(welt) == (2, 3)
    fern.exemplare.append(exemplar(6, gescannt=ISBN, position=9))
    lauf(welt)
    assert gesendet(welt) == [] and zaehler(welt) == (2, 4)


def test_ohne_kopf_date_zaehlt_die_eigene_uhr(welt):
    welt.fern.uhr = None
    welt.lies(ISBN)
    welt.sende()
    (eintrag,) = gesendet(welt)
    assert eintrag["angenommen"].startswith("2027-01-01T10:00:")
    lauf(welt)
    assert gesendet(welt) == []


@pytest.mark.parametrize(("stand", "gilt"), [
    ("2027-01-01T10:00:10.500Z", False), ("2027-01-01T10:00:11.000Z", True)])
def test_in_der_sekunde_der_annahme_ist_offen_was_der_lauf_gelesen_hat(stand, gilt):
    eintrag = {"angenommen": "2027-01-01T10:00:10+00:00",
               "ereignis": {"art": "isbn_gescannt", "daten": {"exemplar": "x", "isbn": ISBN}}}
    assert abgleich.angekommen(None, stand, eintrag) is gilt
