"""Keine ISBN passt: Titel und Autor aus den Katalogen, nachgeschlagen im Hintergrund."""
import pytest

import nachgestellt
from nachgestellt import ANDERE, DRITTE, GARTEN, ISBN, Welt, ausgabe, daten, exemplar, kasten, kennung


def test_ueber_titel_und_autor_aus_dem_katalog_im_hintergrund(tmp_path):
    welt = Welt(tmp_path, kasten(), {DRITTE: [GARTEN]}).start()
    m = welt.lies(DRITTE)
    assert m["ton"] is None and welt.gefragt == []  # hält den nächsten Scan nicht auf
    assert welt.lies(ISBN)["ton"] == "ok"
    welt.nachschlagen_fertig()
    assert welt.sitzung.ansicht()["meldungen"][-1]["ton"] == "ok"
    assert welt.zweifel == []
    assert {e["daten"]["exemplar"] for e in welt.sende()} == {kennung(1), kennung(3)}


def test_ohne_katalogantwort_bleibt_ein_zweifel(welt):
    welt.lies(DRITTE)
    welt.nachschlagen_fertig()
    assert welt.sitzung.ansicht()["meldungen"][-1]["ton"] == "zweifel"
    assert [z["isbn"] for z in welt.zweifel] == [DRITTE]
    assert welt.sende() == []


def test_ueber_den_titel_nicht_an_eine_bestaetigte_ausgabe(tmp_path):
    a = ausgabe(1, ANDERE)
    buch = exemplar(1, ausgabe=a, titel=GARTEN["titel"], autor="Vera Muster")
    buch["bestaetigt"] = True
    welt = Welt(tmp_path, nachgestellt.Server([buch], [a]), {DRITTE: [GARTEN]}).start()
    welt.lies(DRITTE)
    welt.nachschlagen_fertig()
    (zweifel,) = welt.zweifel
    assert [b["exemplar"] for b in zweifel["kandidaten"]] == [kennung(1)]
    assert welt.sende() == []


def test_der_titel_laut_katalog_steht_beim_spaeten_zweifel(welt):
    welt.katalog[DRITTE] = [{"titel": "Ein fremdes Werk", "autoren": ["Karl Fremd"], "sprache": "de"}]
    assert welt.lies(DRITTE)["katalog"] is None
    welt.nachschlagen_fertig()
    assert welt.sitzung.ansicht()["meldungen"][-1]["katalog"] == "Ein fremdes Werk – Karl Fremd"
    assert (welt.zweifel[0]["titel"], welt.zweifel[0]["autor"]) == ("Ein fremdes Werk", "Karl Fremd")
    neu = Welt(welt.ordner, welt.fern).start()
    assert neu.zweifel[0]["titel"] == "Ein fremdes Werk"  # auch nach einem Neustart


def zwei_kaesten():
    """Das gesuchte Buch steht nur in K01, beschriftet wie laut Katalog; K02 hat es auch dem Titel nach."""
    hier = exemplar(3, titel="Garten der Zahlen", autor="Muster, Vera")
    dort = exemplar(4, kasten="K02", titel=GARTEN["titel"], autor="Vera Muster")
    return nachgestellt.Server([hier, dort])


@pytest.mark.parametrize("wechsel", [
    lambda sitzung: sitzung.waehle("K02", None),
    lambda sitzung: (sitzung.fertig(), sitzung.zur_wahl()),
], ids=["anderer_kasten", "zur_wahl"])
@pytest.mark.parametrize("titel,ereignisse,zweifel", [
    (GARTEN["titel"], [("isbn_gescannt", {"isbn": DRITTE, "exemplar": kennung(3)})], []),
    ("Ein fremdes Werk", [], [DRITTE]),
], ids=["zugeordnet", "zweifel"])
def test_eine_spaete_antwort_schweigt_nach_dem_kastenwechsel(tmp_path, wechsel, titel, ereignisse, zweifel):
    """Zugeordnet wird wie sonst zum Kasten des Scans; Meldung und Ton gälten dem falschen."""
    welt = Welt(tmp_path, zwei_kaesten(), {DRITTE: [{**GARTEN, "titel": titel}]}).start()
    welt.lies(DRITTE)
    wechsel(welt.sitzung)
    vorher = welt.sitzung.ansicht()["meldungen"]
    welt.nachschlagen_fertig()
    assert welt.sitzung.ansicht()["meldungen"] == vorher
    assert [m["ton"] for m in vorher if m["ton"]] == []
    assert daten(welt.sende()) == ereignisse
    welt.sitzung.waehle("K01", None)
    assert [z["isbn"] for z in welt.zweifel] == zweifel


@pytest.mark.parametrize("wahl,erwartet", [
    ("neu", [("isbn_gescannt", {"isbn": DRITTE, "standort": {"kasten": "K01"}, "eigenes_buch": True})]),
    ("verwerfen", []),
    ("exemplar", [("isbn_gescannt", {"isbn": DRITTE, "exemplar": kennung(1)})]),
])
def test_wer_waehrend_des_nachschlagens_entscheidet_behaelt_recht(tmp_path, wahl, erwartet):
    welt = Welt(tmp_path, kasten())

    def katalog(isbn):
        gewaehlt = kennung(1) if wahl == "exemplar" else None
        welt.sitzung.klaere(welt.zweifel[0]["kennung"], wahl, gewaehlt)
        return [GARTEN]

    welt.katalog_fragt = katalog
    welt.start().lies(DRITTE)
    welt.nachschlagen_fertig()
    assert welt.zweifel == [] and daten(welt.sende()) == erwartet


def test_ist_das_buch_inzwischen_vergeben_bleibt_ein_zweifel(tmp_path):
    zweite = "9783000000034"
    welt = Welt(tmp_path, kasten(), {DRITTE: [GARTEN], zweite: [GARTEN]}).start()
    welt.lies(DRITTE)
    welt.lies(zweite)
    welt.nachschlagen_fertig()
    assert len(welt.sende()) == 1
    assert [z["isbn"] for z in welt.zweifel] == [zweite]


def test_faellt_der_katalog_aus_bleibt_es_beim_zweifel(tmp_path):
    welt = Welt(tmp_path, kasten())

    def katalog(isbn):
        raise RuntimeError("kaputt")

    welt.katalog_fragt = katalog
    welt.start().lies(DRITTE)
    welt.nachschlagen_fertig()
    assert welt.sitzung.ansicht()["meldungen"][-1]["ton"] == "zweifel"
    assert [z["isbn"] for z in welt.zweifel] == [DRITTE]


def test_passt_eine_isbn_wird_kein_katalog_gefragt(tmp_path):
    """Auch nicht, wenn das Buch schon anders gescannt ist."""
    a = ausgabe(1, ISBN)
    fern = nachgestellt.Server(
        [exemplar(1, ausgabe=a, gescannt=ANDERE), exemplar(2, titel="Ein Titel")], [a])
    welt = Welt(tmp_path, fern).start()
    welt.lies(ISBN)
    assert welt.spaeter == []


def test_die_spaete_antwort_nennt_die_kandidaten(tmp_path):
    buecher = [exemplar(n, titel="Garten der Zahlen", autor="Muster, Vera", position=n) for n in (1, 2)]
    welt = Welt(tmp_path, nachgestellt.Server(buecher), {DRITTE: [GARTEN]}).start()
    welt.lies(DRITTE)
    assert welt.zweifel[0]["kandidaten"] == []
    welt.nachschlagen_fertig()
    assert len(welt.zweifel[0]["kandidaten"]) == 2 and welt.sende() == []
