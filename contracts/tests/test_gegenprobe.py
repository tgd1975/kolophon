"""Gegenprobe (contracts/): Ein zweites Lesen ergab etwas anderes."""

import pytest

import kolophon_contracts as vertrag

UUID = "00000000-0000-4000-8000-000000000001"
AUSGABE = dict.fromkeys(["katalognummer", "titel", "verlag", "auflage", "erscheinungsjahr", "isbn", "sprache",
                         "begruendung"]) | {"ausgabe": UUID, "quelle": "dnb", "autoren": []}


def buch(**felder) -> dict:
    return dict.fromkeys(["aufnahme", "autor", "verlag", "sprache", "schrift", "ausgabe", "ruecken_bild"]) | {
        "exemplar": UUID, "standort": {"kasten": "K03"}, "erkennung": "unsicher", "bestaetigt": False,
        "titel": "Die Gezeiten der Papierstadt", "vorschlaege": [], "vorgemerkt": False,
    } | felder


def gilt(**felder) -> bool:
    return vertrag.ist_gueltig("api/BuchMeldung", buch(**felder))


@pytest.mark.parametrize("gelesen", [
    {"autor": "Aurelia Fantasius", "titel": "Die Gezeiten der Papageienstadt"},
    {"autor": None, "titel": "Gezeiten"},
    {"autor": None, "titel": None},  # beim zweiten Mal war nichts zu erkennen
])
def test_gegenprobe_nennt_was_beim_zweiten_mal_herauskam(gelesen):
    assert gilt()
    assert gilt(gegenprobe=gelesen)


@pytest.mark.parametrize("kaputt", [None, {}, {"titel": "Gezeiten"}, {"autor": None}, {"autor": None, "titel": ""}])
def test_gegenprobe_nennt_immer_beides_und_wird_sonst_weggelassen(kaputt):
    assert not gilt(gegenprobe=kaputt)


@pytest.mark.parametrize("felder", [
    {"erkennung": "sicher"}, {"erkennung": "unlesbar"}, {"bestaetigt": True}, {"ausgabe": AUSGABE},
], ids=["sicher", "unlesbar", "bestaetigt", "ausgabe"])
def test_gegenprobe_steht_nur_bei_unsicheren_buechern_ohne_ausgabe_und_bestaetigung(felder):
    assert gilt(**felder)
    assert not gilt(**felder, gegenprobe={"autor": None, "titel": None})
