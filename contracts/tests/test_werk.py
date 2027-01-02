"""Werk und Ausgabe (contracts/): Was schon vom Werk bekannt ist und ob die Ausgabe belegt ist."""

import json

import pytest

import kolophon_contracts as vertrag

# Gehört immer zu einer bestimmten Ausgabe und nie zum Werk.
NUR_AUSGABE = {"ausgabe", "isbn", "quelle", "katalognummer", "druckjahr"}
UUID = "00000000-0000-4000-8000-000000000001"


def defs() -> dict:
    return json.loads((vertrag.WURZEL / "api/schema.json").read_text(encoding="utf-8"))["$defs"]


def spalten(tabelle: str) -> dict:
    return {s["name"]: (s["typ"], s["pflicht"]) for s in vertrag.tabelle(tabelle)["spalten"]}


def werk(**felder) -> dict:
    return dict.fromkeys([
        "titel", "originaltitel", "originalsprache", "reihe", "band", "verlag", "auflage",
        "erscheinungsjahr", "sprache", "originalschreibweise", "umschrift",
    ]) | {"autoren": ["Aurelia Fantasius"], "uebersetzer": [], "illustratoren": []} | felder


def exemplar(**felder) -> dict:
    return dict.fromkeys([
        "ausgabe", "aufnahme", "zustand", "signiert", "widmung", "isbn_gescannt", "entscheidung",
        "paket", "angenommen", "ruecken_bild",
    ]) | {
        "exemplar": UUID, "standort": {"kasten": "K03"}, "status": "offen", "erkennung": "sicher",
        "bestaetigt": False, "gelesen": dict.fromkeys(["autor", "titel", "verlag", "sprache"]),
        "vorgemerkt": False,
    } | felder


def gilt(daten: dict) -> bool:
    return vertrag.ist_gueltig("api/Exemplar", daten)


def test_werk_hat_die_felder_der_ausgabe():
    """Kommt in `Ausgabe` ein Feld dazu, fällt hier auf, dass es beim Werk fehlt."""
    ausgabe, ganzes = defs()["Ausgabe"], defs()["Werk"]
    assert ganzes["properties"] == {n: s for n, s in ausgabe["properties"].items() if n not in NUR_AUSGABE}
    assert set(ganzes["required"]) == set(ausgabe["required"]) - NUR_AUSGABE
    assert {n for verbot in ganzes["not"]["anyOf"] for n in verbot["required"]} == NUR_AUSGABE


def test_tabelle_werke_hat_die_spalten_der_ausgaben():
    """Dasselbe für die Tabellen, dazu das Exemplar und die verglichenen Ausgaben."""
    soll = {n: s for n, s in spalten("ausgaben").items() if n not in NUR_AUSGABE}
    soll |= {"exemplar": ("STRING", True), "ausgaben": ("ARRAY<STRING>", True)}
    assert spalten("werke") == soll


def test_exemplar_mit_werk():
    assert gilt(exemplar())
    assert gilt(exemplar(werk=werk()))
    # Antworten dürfen wachsen
    assert gilt(exemplar(werk=werk(spaeter="neu")))


@pytest.mark.parametrize("feld", sorted(NUR_AUSGABE))
def test_werk_nennt_nichts_was_nur_zur_ausgabe_gehoert(feld):
    assert not gilt(exemplar(werk=werk(**{feld: None})))


@pytest.mark.parametrize("feld", sorted(werk()))
def test_werk_nennt_jedes_feld(feld):
    ohne = werk()
    del ohne[feld]
    assert not gilt(exemplar(werk=ohne))


def test_werk_wird_weggelassen_nie_leer():
    assert not gilt(exemplar(werk=None))


def test_werk_nie_neben_einer_bestimmten_ausgabe():
    assert not gilt(exemplar(ausgabe=UUID, werk=werk()))


def test_wahrscheinliche_ausgabe():
    assert gilt(exemplar(ausgabe=UUID, ausgabe_wahrscheinlich=True))


@pytest.mark.parametrize("wert", [False, None, "true", 1], ids=["falsch", "null", "text", "zahl"])
def test_wahrscheinlich_steht_nur_wenn_es_zutrifft(wert):
    assert not gilt(exemplar(ausgabe=UUID, ausgabe_wahrscheinlich=wert))


def test_ohne_ausgabe_ist_nichts_wahrscheinlich():
    assert not gilt(exemplar(ausgabe_wahrscheinlich=True))
