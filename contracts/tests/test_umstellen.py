"""Umgestellt oder doppelt (contracts/, Konzept): Hinweis, Frage, Antwort und Rückenvergleich."""

import pytest

import kolophon_contracts as vertrag

UUID = "00000000-0000-4000-8000-000000000001"
ZEIT = "2030-01-02T10:00:00Z"
SHA = "a" * 64
ISBN = "9780000000002"
ALT = {"kasten": "R1-A", "boden": "B1"}
NEU = {"kasten": "R1-B", "boden": "B2"}


def umstellung(**felder) -> dict:
    return {
        "umstellung": UUID, "von": ALT, "nach": NEU, "vergleich": "passt",
        "ruecken_bild_vorher": SHA, "ruecken_bild_nachher": SHA,
    } | felder


def buch(**felder) -> dict:
    return dict.fromkeys(["autor", "titel", "verlag", "sprache", "schrift", "ausgabe", "ruecken_bild"]) | {
        "exemplar": UUID, "aufnahme": UUID, "standort": NEU, "erkennung": "sicher", "bestaetigt": False,
        "vorschlaege": [], "vorgemerkt": False,
    } | felder


def frage(**felder) -> dict:
    return {
        "grund": "mehrere_passen", "exemplar": UUID, "standort": NEU, "titel": None, "autor": None, "isbn": None,
        "ruecken_bild": SHA, "kandidaten": [{"exemplar": UUID, "standort": ALT, "ruecken_bild": None}],
    } | felder


def gilt(meldung: dict) -> bool:
    return vertrag.ist_gueltig("api/BuchMeldung", meldung)


def test_buch_ohne_hinweis_bleibt_gueltig():
    vertrag.pruefe("api/BuchMeldung", buch())


@pytest.mark.parametrize("hinweis", [
    umstellung(),
    umstellung(vergleich="unklar"),
    umstellung(vergleich="bild_fehlt", ruecken_bild_nachher=None),
    umstellung(vergleich="bild_fehlt", ruecken_bild_vorher=None),
    umstellung(vergleich="bild_fehlt", ruecken_bild_vorher=None, ruecken_bild_nachher=None),
], ids=["passt", "unklar", "neu-fehlt", "alt-fehlt", "beide-fehlen"])
def test_hinweis_umgestellt(hinweis):
    vertrag.pruefe("api/BuchMeldung", buch(umgestellt=hinweis))


@pytest.mark.parametrize("feld", sorted(umstellung()))
def test_hinweis_nennt_alles(feld):
    assert gilt(buch(umgestellt=umstellung()))
    assert not gilt(buch(umgestellt={k: v for k, v in umstellung().items() if k != feld}))


@pytest.mark.parametrize("kaputt", [
    {"vergleich": "verschieden"},
    {"vergleich": "passt", "ruecken_bild_vorher": None},
    {"vergleich": "unklar", "ruecken_bild_nachher": None},
    {"vergleich": "bild_fehlt"},
    {"von": None},
], ids=["verschieden", "passt-ohne-bild", "unklar-ohne-bild", "bild-fehlt-mit-beiden", "ohne-alten-platz"])
def test_widerspruechlicher_hinweis(kaputt):
    assert gilt(buch(umgestellt=umstellung()))
    assert not gilt(buch(umgestellt=umstellung(**kaputt)))


def meldung(daten: dict) -> bool:
    eintrag = {
        "nummer": 1, "zeitpunkt": ZEIT, "art": "umstellfrage", "kennung": UUID, "geloescht": False, "daten": daten,
    }
    return vertrag.ist_gueltig("api/Rueckmeldung", eintrag)


@pytest.mark.parametrize("daten", [
    frage(),
    frage(grund="wohnung_unbekannt"),
    # Ein Scan: noch kein Buch angelegt, kein Rückenbild
    frage(exemplar=None, ruecken_bild=None, isbn=ISBN),
], ids=["foto", "wohnung-unbekannt", "scan"])
def test_umstellfrage(daten):
    assert meldung(daten)


@pytest.mark.parametrize("feld", sorted(frage()))
def test_umstellfrage_nennt_alles(feld):
    assert meldung(frage())
    assert not meldung({k: v for k, v in frage().items() if k != feld})


@pytest.mark.parametrize("kaputt", [
    {"kandidaten": []},
    {"kandidaten": [{"exemplar": UUID, "standort": ALT}]},
    {"grund": "egal"},
    {"titel": ""},
], ids=["ohne-kandidaten", "kandidat-unvollstaendig", "grund", "leerer-titel"])
def test_unbrauchbare_umstellfrage(kaputt):
    assert meldung(frage())
    assert not meldung(frage(**kaputt))


def ereignis(art: str, daten: dict) -> bool:
    wert = {"kennung": UUID, "geraet": UUID, "zeitpunkt": ZEIT, "sammlung": "probe-a", "art": art, "daten": daten}
    return vertrag.ist_gueltig("ereignisse/ereignis", wert)


def test_antwort_auf_die_frage():
    assert ereignis("umstellung_geklaert", {"frage": UUID, "gemeint": UUID})
    # keines davon: ein eigenes Buch
    assert ereignis("umstellung_geklaert", {"frage": UUID, "gemeint": None})
    assert not ereignis("umstellung_geklaert", {"frage": None, "gemeint": UUID})


def test_doch_zwei_buecher_nennt_die_umstellung():
    assert ereignis("doch_zwei_buecher", {"umstellung": UUID})
    assert not ereignis("doch_zwei_buecher", {"umstellung": None})


def test_scan_zu_einem_buch_an_einem_platz():
    """Gab es im Vertrag schon; jetzt heißt es: Das Buch wurde dort gesehen."""
    assert ereignis("isbn_gescannt", {"isbn": ISBN, "exemplar": UUID, "standort": NEU})


@pytest.mark.parametrize("urteil", ["gleich", "verschieden", "unklar"])
def test_rueckenvergleich(urteil):
    vertrag.pruefe("ki/ruecken_vergleichen", {"urteil": urteil, "selbsteinschaetzung": 0.5})


@pytest.mark.parametrize("antwort", [
    {"urteil": "vielleicht", "selbsteinschaetzung": 0.5},
    {"urteil": None, "selbsteinschaetzung": 0.5},
    {"urteil": "gleich", "selbsteinschaetzung": 1.5},
    {"urteil": "gleich"},
])
def test_unbrauchbarer_rueckenvergleich(antwort):
    assert not vertrag.ist_gueltig("ki/ruecken_vergleichen", antwort)
