"""Ausgeschriebene Sollwerte: Was im Schema unbemerkt wegfallen könnte, fällt hier auf."""

import json

import pytest

import kolophon_contracts as vertrag

UUID = "00000000-0000-4000-8000-000000000001"
ZEIT = "2030-01-02T10:00:00Z"
ISBN = "9780000000002"
STANDORT = {"kasten": "K01"}
FACH = {"boden": "B1"}
KASTEN = {"kasten": "R1-A", "buchstabe": "A", "spalte": 1, "ebene": 1, "aufsatz": False, "faecher": [FACH]}
REGAL = {"regal": UUID, "wohnung": "Nordwohnung", "zimmer": "Lesezimmer", "name": "Fensterregal", "kaesten": [KASTEN]}

# Ereignisse: je Art ein vollständiges daten; jedes Feld darin ist Pflicht.
PFLICHT = [
    ("ausgabe_bestaetigt", {"exemplar": UUID, "ausgabe": UUID}),
    ("angabe_korrigiert", {"exemplar": UUID, "feld": "titel", "wert": None}),
    ("isbn_gescannt", {"isbn": ISBN, "exemplar": UUID}),
    ("isbn_gescannt", {"isbn": ISBN, "standort": STANDORT}),
    ("freigegeben", {"kasten": "K01", "boden": None, "exemplare": [{"exemplar": UUID, "ausgabe": None}]}),
    ("vorgemerkt", {"exemplar": UUID, "art_des_werts": "unbestimmt", "grund": None}),
    ("vorgemerkt", {"bild": UUID, "art_des_werts": "unbestimmt", "grund": None}),
    ("entscheidung_besonders", {"exemplar": UUID, "entscheidung": "behalten"}),
    ("entscheidung_besonders", {"exemplar": UUID, "entscheidung": "doch_verkaufen", "arten": []}),
    ("status_geaendert", {"exemplar": UUID, "status": "offen"}),
    ("standort_geaendert", {"exemplar": UUID, "standort": STANDORT}),
    ("ankauf_gemeldet", {"exemplar": UUID, "angenommen": True}),
    ("paket_zugeordnet", {"exemplar": UUID, "paket": None}),
    ("regal_beschrieben", REGAL),
    ("regal_entfernt", {"regal": UUID}),
    ("doch_zwei_buecher", {"umstellung": UUID}),
    ("umstellung_geklaert", {"frage": UUID, "gemeint": None}),
]


def ereignis_gilt(art: str, daten: dict) -> bool:
    ereignis = {"kennung": UUID, "geraet": UUID, "zeitpunkt": ZEIT, "sammlung": "probe-a", "art": art, "daten": daten}
    return vertrag.ist_gueltig("ereignisse/ereignis", ereignis)


@pytest.mark.parametrize("feld", ["kennung", "geraet", "zeitpunkt", "sammlung", "art", "daten"])
def test_pflichtfelder_jedes_ereignisses(feld):
    ereignis = {
        "kennung": UUID, "geraet": UUID, "zeitpunkt": ZEIT, "sammlung": "probe-a",
        "art": "status_geaendert", "daten": {"exemplar": UUID, "status": "offen"},
    }
    assert vertrag.ist_gueltig("ereignisse/ereignis", ereignis)
    del ereignis[feld]
    assert not vertrag.ist_gueltig("ereignisse/ereignis", ereignis)


@pytest.mark.parametrize(("art", "daten"), PFLICHT, ids=[f"{a}-{'-'.join(d)}" for a, d in PFLICHT])
def test_pflichtfelder_je_ereignisart(art, daten):
    assert ereignis_gilt(art, daten)
    for feld in daten:
        assert not ereignis_gilt(art, {k: v for k, v in daten.items() if k != feld}), feld
    assert not ereignis_gilt(art, daten | {"unbekannt": 1})


@pytest.mark.parametrize("feld", ["exemplar", "ausgabe"])
def test_pflichtfelder_je_freigegebenem_buch(feld):
    buch = {"exemplar": UUID, "ausgabe": None}
    del buch[feld]
    assert not ereignis_gilt("freigegeben", {"kasten": "K01", "boden": None, "exemplare": [buch]})


def _regal(**kasten) -> dict:
    return REGAL | {"kaesten": [KASTEN | kasten]}


@pytest.mark.parametrize("feld", sorted(KASTEN))
def test_pflichtfelder_je_kasten(feld):
    assert ereignis_gilt("regal_beschrieben", _regal())
    kasten = {k: v for k, v in KASTEN.items() if k != feld}
    assert not ereignis_gilt("regal_beschrieben", REGAL | {"kaesten": [kasten]})


@pytest.mark.parametrize("kaputt", [
    {"buchstabe": "a"}, {"buchstabe": "ABC"}, {"spalte": 0}, {"ebene": 0}, {"faecher": []},
    {"faecher": [{"boden": ""}]}, {"kasten": "R1 A"},
], ids=str)
def test_kasten_im_regal_hat_grenzen(kaputt):
    assert not ereignis_gilt("regal_beschrieben", _regal(**kaputt))


def test_regal_ohne_kaesten_ist_keine_beschreibung():
    """Entfernen ist ein eigenes Ereignis."""
    assert not ereignis_gilt("regal_beschrieben", REGAL | {"kaesten": []})


def test_plan_nennt_die_vergebenen_kennungen():
    kasten = {"kasten": "R1-A", "boeden": ["B1"]}
    assert vertrag.ist_gueltig("api/Regale", {"regale": [], "vergeben": [kasten]})
    assert not vertrag.ist_gueltig("api/Regale", {"regale": []})
    for feld in kasten:
        ohne = {k: v for k, v in kasten.items() if k != feld}
        assert not vertrag.ist_gueltig("api/Regale", {"regale": [], "vergeben": [ohne]}), feld


def test_vorgemerkt_nennt_genau_ein_ziel():
    daten = {"art_des_werts": "unbestimmt", "grund": None}
    assert not ereignis_gilt("vorgemerkt", daten | {"exemplar": UUID, "bild": UUID})
    assert not ereignis_gilt("vorgemerkt", daten | {"exemplar": UUID, "punkt": {"x": 0, "y": 0}})


# API und Ablage: jede Eigenschaft ist Pflicht, außer den hier genannten.
FREIWILLIG = {
    "api/schema.json#/$defs/Fehler/properties/fehler/properties/details": {"feld", "fehlende", "vorgang"},
    "api/schema.json#/$defs/AufnahmeAnlegen": {"exemplar"},
    "api/schema.json#/$defs/BildAngabe": {"seite", "barcode", "bewegung", "naechster_boden"},
    "gemeinsam.schema.json#/$defs/Standort": {"raum", "boden", "reihe", "position"},
    "ablage/abschluss.schema.json#": {"exemplar"},
    "ablage/abschluss.schema.json#/properties/bilder/items": {
        "seite", "barcode", "bewegung", "naechster_boden"},
    # Später ergänzt: Gespeicherte Rückmeldungen ohne sie bleiben gültig
    "api/schema.json#/$defs/Kandidat": {"einband", "seiten", "hoehe_cm"},
    "api/schema.json#/$defs/BuchMeldung": {"mehr_ausgaben", "umgestellt", "gegenprobe"},
    "api/schema.json#/$defs/Exemplar": {"ausgabe_wahrscheinlich", "werk"},
}


def test_jede_eigenschaft_ist_pflicht():
    ist = {}

    def suche(knoten, weg: str):
        if isinstance(knoten, list):
            for i, wert in enumerate(knoten):
                suche(wert, f"{weg}/{i}")
        if not isinstance(knoten, dict):
            return
        if offen := set(knoten.get("properties", {})) - set(knoten.get("required", [])):
            ist[weg] = offen
        for schluessel, wert in knoten.items():
            # Bedingungen schränken nur ein, sie beschreiben keinen eigenen Körper.
            if schluessel not in {"if", "then", "else", "not"}:
                suche(wert, f"{weg}/{schluessel}")

    pfade = ["api/schema.json", "gemeinsam.schema.json"]
    pfade += [f"ablage/{name}.schema.json" for name in ("abschluss", "ereignis", "stand")]
    for pfad in pfade:
        suche(json.loads((vertrag.WURZEL / pfad).read_text(encoding="utf-8")), f"{pfad}#")
    assert ist == FREIWILLIG


# Tabellen: Schlüssel und ob nur angehängt wird.
TABELLEN = {
    "aufnahmen": (["aufnahme"], True),
    "fotos": (["bild"], True),
    "buchseiten": (["bild"], True),
    "buchruecken": (["buchruecken"], True),
    "ki_antworten": (["aufgabe", "eingabe", "modell", "prompt_version", "versuch"], True),
    "katalogantworten": (["katalogantwort"], True),
    "ereignisse": (["ereignis"], True),
    "ausgaben": (["ausgabe"], False),
    "exemplare": (["exemplar"], False),
    "werke": (["exemplar"], False),
    "vorschlaege": (["exemplar", "ausgabe"], False),
    "sichtungen": (["sichtung"], False),
    "standorte": (["exemplar", "gueltig_von"], False),
    "korrekturen": (["ereignis", "exemplar", "feld"], False),
    "statusverlauf": (["exemplar", "zeitpunkt", "status"], False),
    "verkauf": (["exemplar"], False),
    "besondere": (["exemplar", "quelle", "ausloeser"], False),
    "isbn_listen": (["liste", "platz"], False),
    "pakete": (["exemplar"], False),
    "kennzahlen": (["kennzahl", "gruppe"], False),
    "auftraege": (["bild"], False),
    "rueckmeldungen": (["nummer"], True),
    "aenderungen": (["nummer"], True),
    "verarbeitet": (["ereignis"], True),
    "ki_eingaben": (["aufgabe", "eingabe", "inhalt"], True),
    "ki_prompts": (["prompt_sha256"], True),
    "ki_aufrufe": (["ki_antwort"], True),
    "spuren": (["exemplar", "art", "beleg"], True),
    "laeufe": (["lauf"], True),
}


def test_jede_tabelle_hat_einen_sollwert():
    assert set(vertrag.tabellen()) == set(TABELLEN)


@pytest.mark.parametrize("name", TABELLEN)
def test_schluessel_und_anhaengen(name):
    schluessel, anhaengen = TABELLEN[name]
    definition = vertrag.tabelle(name)
    assert (definition["schluessel"], definition["anhaengen"]) == (schluessel, anhaengen)
    pflicht = {s["name"] for s in definition["spalten"] if s["pflicht"]}
    assert set(schluessel) <= pflicht


# KI: Eine leere Antwort ist keine Antwort.


@pytest.mark.parametrize("leer", [None, {}, [], ""], ids=["null", "objekt", "liste", "text"])
@pytest.mark.parametrize(
    "aufgabe", ["buchruecken_finden", "ruecken_lesen", "ausgabe_waehlen", "seite_lesen", "buch_einordnen"]
)
def test_ki_lehnt_leere_antwort_ab(aufgabe, leer):
    assert not vertrag.ist_gueltig(f"ki/{aufgabe}", leer)
