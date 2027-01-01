"""Vom Lesen bis zum Ereignis: Kasten wählen, Buch für Buch, am Schluss die Zweifel."""
import pytest

import nachgestellt
from nachgestellt import ANDERE, DRITTE, ISBN, Welt, ausgabe, daten, exemplar, kasten, kennung
from kolophon_serienscan.sitzung import SitzungsFehler


def test_die_kaesten_stehen_zur_wahl(tmp_path):
    welt = Welt(tmp_path, kasten())
    welt.sitzung.verbinde()
    ansicht = welt.sitzung.ansicht()
    assert [(k["kasten"], k["buecher"], k["ohne_scan"]) for k in ansicht["kaesten"]] == [
        ("K01", 3, 3), ("K02", 1, 1)]
    assert (ansicht["phase"], ansicht["sammlung"]["name"]) == ("wahl", "Probe")


def test_eindeutig_ergibt_sofort_ein_ereignis(welt):
    m = welt.lies(ISBN)
    assert (m["ton"], m["titel"], m["bild"]) == ("ok", "Das erste Buch", nachgestellt.BILD)
    assert daten(welt.sende()) == [("isbn_gescannt", {"isbn": ISBN, "exemplar": kennung(1)})]
    ereignis = welt.sende()[0]
    assert (ereignis["sammlung"], ereignis["zeitpunkt"][-1]) == ("probe", "Z")
    assert len(ereignis["geraet"]) == 36


def test_ueber_die_moeglichen_ausgaben(welt):
    assert welt.lies(ANDERE)["ton"] == "ok"
    assert welt.sende()[0]["daten"]["exemplar"] == kennung(2)
    assert welt.gefragt == []  # der Katalog wird nur gefragt, wenn keine ISBN passt


def test_zweimal_dasselbe_buch_aendert_nichts(welt):
    welt.lies(ISBN)
    assert welt.lies(ISBN)["ton"] == "schon"
    assert len(welt.sende()) == 1
    assert welt.lies(ISBN)["ton"] == "schon"  # auch wenn der Server es noch nicht verarbeitet hat
    assert len(welt.sende()) == 1 and welt.zweifel == []


def test_zweimal_derselbe_zweifel_steht_einmal_da(welt):
    welt.lies(DRITTE)
    assert welt.lies(DRITTE)["ton"] == "schon"
    assert len(welt.zweifel) == 1


def test_ein_zweites_passendes_buch_ist_eine_frage_am_schluss(tmp_path):
    a = ausgabe(1, ISBN, "Doppelt")
    fern = nachgestellt.Server(
        [exemplar(1, ausgabe=a, gescannt=ISBN), exemplar(2, ausgabe=a, position=2)], [a])
    welt = Welt(tmp_path, fern).start()
    assert welt.lies(ISBN)["ton"] == "schon"
    assert welt.lies(ISBN)["ton"] == "schon"
    assert welt.sende() == []
    (zweifel,) = welt.zweifel
    assert (zweifel["grund"], [b["exemplar"] for b in zweifel["kandidaten"]]) == ("zweites", [kennung(2)])


def test_klaeren_mit_dem_richtigen_ruecken(welt):
    welt.lies(DRITTE)
    (zweifel,) = welt.zweifel
    assert [b["exemplar"] for b in zweifel["weitere"]] == [kennung(1), kennung(2), kennung(3)]
    welt.sitzung.klaere(zweifel["kennung"], "exemplar", kennung(3))
    assert welt.zweifel == []
    assert daten(welt.sende()) == [("isbn_gescannt", {"isbn": DRITTE, "exemplar": kennung(3)})]


def test_klaeren_als_neues_buch_nennt_den_standort(welt):
    welt.lies(DRITTE)
    welt.sitzung.klaere(welt.zweifel[0]["kennung"], "neu")
    assert daten(welt.sende()) == [("isbn_gescannt", {"isbn": DRITTE, "standort": {"kasten": "K01"}})]
    assert welt.lies(DRITTE)["ton"] == "schon"  # kein zweites neues Buch


def test_verwerfen_sendet_nichts(welt):
    welt.lies(DRITTE)
    welt.sitzung.klaere(welt.zweifel[0]["kennung"], "verwerfen")
    assert welt.zweifel == [] and welt.sende() == []


def test_ein_schon_gescanntes_buch_laesst_sich_nicht_waehlen(welt):
    welt.lies(ISBN)
    welt.lies(DRITTE)
    with pytest.raises(SitzungsFehler):
        welt.sitzung.klaere(welt.zweifel[0]["kennung"], "exemplar", kennung(1))
    with pytest.raises(SitzungsFehler):
        welt.sitzung.klaere(welt.zweifel[0]["kennung"], "exemplar", kennung(4))  # anderer Kasten


def test_am_schluss_die_buecher_ohne_scan_mit_ruecken_und_platz(welt):
    welt.lies(ISBN)
    welt.sitzung.fertig()
    ansicht = welt.sitzung.ansicht()
    assert ansicht["phase"] == "abschluss"
    assert [(b["exemplar"], b["boden"], b["position"], b["bild"]) for b in ansicht["ohne_scan"]] == [
        (kennung(2), "B1", 2, nachgestellt.BILD), (kennung(3), "B1", 3, nachgestellt.BILD)]
    assert (ansicht["zaehler"]["gescannt"], ansicht["zaehler"]["buecher"]) == (1, 3)


def test_ohne_lesbare_isbn_die_ausgabe_waehlen(welt):
    welt.sitzung.fertig()
    buch = next(b for b in welt.sitzung.ansicht()["ohne_scan"] if b["exemplar"] == kennung(2))
    wahl = buch["vorschlaege"][1]["ausgabe"]
    welt.sitzung.waehle_ausgabe(kennung(2), wahl)
    assert daten(welt.sende()) == [("ausgabe_bestaetigt", {"exemplar": kennung(2), "ausgabe": wahl})]
    buch = next(b for b in welt.sitzung.ansicht()["ohne_scan"] if b["exemplar"] == kennung(2))
    assert buch["gewaehlt"] == wahl and buch["bestaetigt"]  # gescannt ist es trotzdem nicht
    with pytest.raises(SitzungsFehler):
        welt.sitzung.waehle_ausgabe(kennung(3), wahl)


def test_abgegebene_buecher_zaehlen_nicht(tmp_path):
    fern = nachgestellt.Server([exemplar(1), exemplar(2, status="abgegeben")])
    welt = Welt(tmp_path, fern).start()
    assert welt.sitzung.ansicht()["zaehler"]["buecher"] == 1


def test_kein_neues_buch_wenn_ein_buch_ohne_scan_die_isbn_hat(tmp_path):
    a = ausgabe(1, ISBN, "Doppelt")
    fern = nachgestellt.Server([exemplar(1, ausgabe=a), exemplar(2, ausgabe=a, position=2)], [a])
    welt = Welt(tmp_path, fern).start()
    welt.lies(ISBN)
    (zweifel,) = welt.zweifel
    assert zweifel["neu"] is False
    with pytest.raises(SitzungsFehler, match="ordnet den Scan"):
        welt.sitzung.klaere(zweifel["kennung"], "neu")
    assert welt.sende() == []


def test_ein_kasten_mit_wartendem_steht_immer_zur_wahl(tmp_path):
    welt = Welt(tmp_path, kasten()).start("K02")
    welt.lies(DRITTE)
    del welt.fern.exemplare[3]  # der Bestand nennt den Kasten nicht mehr
    welt.sitzung.zur_wahl()
    welt.sitzung.verbinde()
    assert [(k["kasten"], k["buecher"], k["zweifel"]) for k in welt.sitzung.ansicht()["kaesten"]] == [
        ("K01", 3, 0), ("K02", 0, 1)]
    welt.sitzung.waehle("K02", None)
    assert [z["isbn"] for z in welt.zweifel] == [DRITTE]


def test_ein_fehlender_raum_passt(tmp_path):
    a = ausgabe(1, ISBN, "Ohne Raum")
    fern = nachgestellt.Server(
        [exemplar(1, raum="Keller", titel="Mit Raum"), exemplar(2, ausgabe=a, position=2)], [a])
    welt = Welt(tmp_path, fern)
    welt.sitzung.verbinde()
    assert [(k["kasten"], k["raum"], k["buecher"]) for k in welt.sitzung.ansicht()["kaesten"]] == [
        ("K01", "Keller", 2)]
    welt.sitzung.waehle("K01", "Keller")
    assert welt.lies(ISBN)["ton"] == "ok"
    welt.lies(DRITTE)
    welt.sitzung.klaere(welt.zweifel[0]["kennung"], "neu")
    assert welt.sende()[1]["daten"]["standort"] == {"kasten": "K01", "raum": "Keller"}


def test_ein_zweifel_ohne_raum_bleibt_sichtbar_wenn_der_raum_bekannt_wird(tmp_path):
    fern = nachgestellt.Server([exemplar(1)])
    welt = Welt(tmp_path, fern).start()
    welt.lies(DRITTE)
    fern.exemplare[0]["standort"]["raum"] = "Keller"
    welt.sitzung.zur_wahl()
    welt.sitzung.verbinde()
    welt.sitzung.waehle("K01", "Keller")
    assert [z["isbn"] for z in welt.zweifel] == [DRITTE]


def test_die_ausgabe_laesst_sich_aendern(welt):
    welt.sitzung.fertig()

    def buch():
        return next(b for b in welt.sitzung.ansicht()["ohne_scan"] if b["exemplar"] == kennung(2))

    erste, zweite = (v["ausgabe"] for v in buch()["vorschlaege"])
    for wahl in (erste, zweite, zweite):
        welt.sitzung.waehle_ausgabe(kennung(2), wahl)
    assert buch()["gewaehlt"] == zweite and len(buch()["vorschlaege"]) == 2
    assert [e["daten"]["ausgabe"] for e in welt.sende()] == [erste, zweite]


def test_ein_ereignis_gegen_den_vertrag_verraet_nichts(welt, capsys):
    welt.sitzung._neue_kennung = lambda: "keine-kennung"
    meldung_ = welt.lies(ISBN)
    assert meldung_["ton"] == "zweifel" and "Vertrag" in meldung_["kopf"]
    assert welt.sende() == [] and capsys.readouterr() == ("", "")

    welt.sitzung.fertig()
    buch = next(b for b in welt.sitzung.ansicht()["ohne_scan"] if b["exemplar"] == kennung(2))
    with pytest.raises(SitzungsFehler) as fehler:
        welt.sitzung.waehle_ausgabe(kennung(2), buch["vorschlaege"][0]["ausgabe"])
    assert fehler.value.__suppress_context__ and fehler.value.__cause__ is None
    assert "keine-kennung" not in str(fehler.value) and kennung(2) not in str(fehler.value)
