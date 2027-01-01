"""Keine ISBN passt: Titel und Autor aus den Katalogen, nachgeschlagen im Hintergrund."""
import nachgestellt
from nachgestellt import ANDERE, DRITTE, GARTEN, ISBN, Welt, ausgabe, exemplar, kasten, kennung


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
