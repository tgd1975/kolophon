"""Regeln aus Konzept und Entscheidungen, die der Vertrag festhalten muss."""

import json

import pytest

import kolophon_contracts as vertrag

UUID = "00000000-0000-4000-8000-000000000001"
ZEIT = "2030-01-02T10:00:00Z"
ARTEN = {
    "ausgabe_bestaetigt",
    "angabe_korrigiert",
    "isbn_gescannt",
    "freigegeben",
    "vorgemerkt",
    "entscheidung_besonders",
    "status_geaendert",
    "standort_geaendert",
    "ankauf_gemeldet",
    "paket_zugeordnet",
    "regal_beschrieben",
    "regal_entfernt",
    "doch_zwei_buecher",
    "umstellung_geklaert",
}
STATUS_AUFLOESEN = {
    "offen", "zurueckgehalten", "verkaufen", "antiquariat", "spenden", "entnommen", "abgegeben",
}
TABELLEN = {
    "bronze": {
        "aufnahmen", "fotos", "buchseiten", "buchruecken", "ki_antworten", "katalogantworten", "ereignisse",
        "ki_eingaben", "ki_prompts", "ki_aufrufe",
    },
    "silber": {"ausgaben", "exemplare", "vorschlaege", "standorte", "korrekturen", "statusverlauf",
               "sichtungen", "spuren", "werke"},
    "gold_verkauf": {"verkauf", "besondere", "isbn_listen", "pakete", "kennzahlen"},
    "technik": {"auftraege", "rueckmeldungen", "aenderungen", "verarbeitet", "laeufe"},
}


def ereignis() -> dict:
    return {
        "kennung": UUID,
        "geraet": UUID,
        "zeitpunkt": ZEIT,
        "sammlung": "probe-a",
        "art": "status_geaendert",
        "daten": {"exemplar": UUID, "status": "offen"},
    }


def test_alle_ereignisarten():
    assert set(vertrag.schema("ereignisse/ereignis")["properties"]["art"]["enum"]) == ARTEN


def test_status_einer_sammlung_zum_aufloesen():
    gemeinsam = json.loads((vertrag.WURZEL / "gemeinsam.schema.json").read_text(encoding="utf-8"))
    assert STATUS_AUFLOESEN <= set(gemeinsam["$defs"]["Status"]["enum"])


@pytest.mark.parametrize("feld", ["kennung", "geraet", "zeitpunkt", "sammlung"])
def test_ereignis_braucht_kennung_geraet_zeit_und_sammlung(feld):
    daten = ereignis()
    assert vertrag.ist_gueltig("ereignisse/ereignis", daten)
    del daten[feld]
    assert not vertrag.ist_gueltig("ereignisse/ereignis", daten)


@pytest.mark.parametrize("zeit", ["2030-01-02T10:00:00+01:00", "2030-01-02 10:00:00Z", "2030-01-02T10:00:00"])
def test_zeit_nur_in_utc(zeit):
    assert not vertrag.ist_gueltig("ereignisse/ereignis", ereignis() | {"zeitpunkt": zeit})


def test_unlesbarer_ruecken_bleibt_leer():
    antwort = dict.fromkeys(["autor", "titel", "verlag", "sprache", "schrift"]) | {"selbsteinschaetzung": 0.0}
    vertrag.pruefe("ki/ruecken_lesen", antwort)


@pytest.mark.parametrize("name", ["exemplare", "ausgaben"])
def test_gelesenes_ist_in_keiner_tabelle_pflicht(name):
    gelesen = {"autor", "titel", "verlag", "sprache", "schrift", "isbn"}
    for spalte in vertrag.tabelle(name)["spalten"]:
        if spalte["name"].removeprefix("gelesen_") in gelesen:
            assert not spalte["pflicht"], spalte["name"]


def test_unlesbares_buch_im_posteingang():
    buch = dict.fromkeys(["autor", "titel", "verlag", "sprache", "schrift", "ausgabe", "ruecken_bild"]) | {
        "exemplar": UUID,
        "aufnahme": UUID,
        "standort": {"kasten": "K01"},
        "erkennung": "unlesbar",
        "bestaetigt": False,
        "vorschlaege": [],
        "vorgemerkt": False,
    }
    vertrag.pruefe("api/BuchMeldung", buch)
    assert not vertrag.ist_gueltig("api/BuchMeldung", buch | {"titel": ""})


@pytest.mark.parametrize(
    "aufgabe",
    ["buchruecken_finden", "ruecken_lesen", "ausgabe_waehlen", "seite_lesen", "buch_einordnen", "ruecken_vergleichen"],
)
def test_ki_antworten_sind_geschlossen_und_ohne_verweise(aufgabe):
    """Für strukturierte Ausgaben: jedes Objekt geschlossen, jedes Feld Pflicht, kein $ref."""

    def pruefe(knoten):
        if isinstance(knoten, dict):
            assert "$ref" not in knoten
            if "properties" in knoten:
                assert knoten["additionalProperties"] is False
                assert set(knoten["required"]) == set(knoten["properties"])
            for wert in knoten.values():
                pruefe(wert)
        elif isinstance(knoten, list):
            for wert in knoten:
                pruefe(wert)

    pruefe(vertrag.schema(f"ki/{aufgabe}"))


def test_alle_tabellen_in_ihrer_schicht():
    ist = {}
    for name in vertrag.tabellen():
        ist.setdefault(vertrag.tabelle(name)["schicht"], set()).add(name)
    assert ist == TABELLEN


@pytest.mark.parametrize("name", [n for namen in TABELLEN.values() for n in namen])
def test_tabellendefinition(name):
    t = vertrag.tabelle(name)
    vertrag.pruefe("tabelle", t)
    assert t["name"] == name
    spalten = {s["name"]: s for s in t["spalten"]}
    assert len(spalten) == len(t["spalten"]), "Spaltenname doppelt"
    assert "sammlung" not in spalten, "je Sammlung ein eigenes Schema (Entscheidung 0011)"
    for teil in t["schluessel"]:
        assert spalten[teil]["pflicht"], f"Schlüsselspalte {teil} muss Pflicht sein"
    assert t["anhaengen"] or t["schicht"] != "bronze", "Bronze wird nur ergänzt"


@pytest.mark.parametrize("name", ["rueckmeldungen", "aenderungen"])
def test_aenderungsnummern_sind_bigint(name):
    typen = {s["name"]: s["typ"] for s in vertrag.tabelle(name)["spalten"]}
    assert typen["nummer"] == "BIGINT"


def test_hoechstens_100_isbn_je_liste():
    eintrag = {"isbn": "9780000000002", "exemplar": UUID, "titel": None, "standort": {"kasten": "K01"}, "paket": None}
    seite = {"stand": ZEIT, "listen": [{"liste": 1, "weg": "verkaufen", "eintraege": [eintrag] * 100}]}
    vertrag.pruefe("api/IsbnListen", seite)
    seite["listen"][0]["eintraege"].append(eintrag)
    assert not vertrag.ist_gueltig("api/IsbnListen", seite)


def kandidat() -> dict:
    return dict.fromkeys(["katalognummer", "titel", "verlag", "auflage", "erscheinungsjahr", "isbn", "sprache",
                          "begruendung"]) | {"ausgabe": UUID, "quelle": "dnb", "autoren": []}


def buchmeldung() -> dict:
    return dict.fromkeys(["autor", "titel", "verlag", "sprache", "schrift", "ausgabe", "ruecken_bild"]) | {
        "exemplar": UUID,
        "aufnahme": UUID,
        "standort": {"kasten": "K01"},
        "erkennung": "unsicher",
        "bestaetigt": False,
        "vorschlaege": [kandidat()],
        "vorgemerkt": False,
    }


def test_gespeicherte_rueckmeldungen_ohne_die_neuen_angaben_bleiben_gueltig():
    """Nur ergänzt (api/): Nichts davon ist Pflicht, und leer darf jede Angabe sein."""
    vertrag.pruefe("api/BuchMeldung", buchmeldung())
    leer = kandidat() | dict.fromkeys(["einband", "seiten", "hoehe_cm"])
    vertrag.pruefe("api/BuchMeldung", buchmeldung() | {"vorschlaege": [leer], "mehr_ausgaben": False})
    defs = json.loads((vertrag.WURZEL / "api/schema.json").read_text(encoding="utf-8"))["$defs"]
    for name in ("Kandidat", "BuchMeldung"):
        assert not {"einband", "seiten", "hoehe_cm", "mehr_ausgaben"} & set(defs[name]["required"])


@pytest.mark.parametrize("angabe", [
    {"einband": "gebunden"}, {"einband": "broschiert"}, {"seiten": 320}, {"hoehe_cm": 20.5},
])
def test_was_eine_ausgabe_unterscheidet(angabe):
    vertrag.pruefe("api/Kandidat", kandidat() | angabe)


@pytest.mark.parametrize("angabe", [
    {"einband": "unklar"}, {"einband": ""}, {"seiten": 0}, {"seiten": "320 Seiten"}, {"seiten": 320.5},
    {"hoehe_cm": 0}, {"hoehe_cm": "21 cm"},
])
def test_unbrauchbare_angaben_zur_ausgabe_sind_ungueltig(angabe):
    assert not vertrag.ist_gueltig("api/Kandidat", kandidat() | angabe)


def test_mehr_ausgaben_ist_ja_oder_nein():
    vertrag.pruefe("api/BuchMeldung", buchmeldung() | {"mehr_ausgaben": True})
    assert not vertrag.ist_gueltig("api/BuchMeldung", buchmeldung() | {"mehr_ausgaben": "ja"})
