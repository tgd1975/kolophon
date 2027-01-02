"""Sperre, Übergabe, Wiederholbarkeit und Sicherheit, soweit ein Schema sie festhalten kann."""

import json

import pytest
import yaml

import kolophon_contracts as vertrag

UUID = "00000000-0000-4000-8000-000000000001"
ZEIT = "2030-01-02T10:00:00Z"
SHA = "a" * 64


def datei(pfad: str) -> dict:
    return json.loads((vertrag.WURZEL / pfad).read_text(encoding="utf-8"))


def gemeinsam(name: str) -> dict:
    return datei("gemeinsam.schema.json")["$defs"][name]


def spalten(tabelle: str) -> dict:
    return {s["name"]: s for s in vertrag.tabelle(tabelle)["spalten"]}


def ereignis(art: str, daten: dict) -> dict:
    return {"kennung": UUID, "geraet": UUID, "zeitpunkt": ZEIT, "sammlung": "probe-a", "art": art, "daten": daten}


def antwort(**felder) -> bool:
    eintrag = {"stelle": 0, "kennung": UUID, "ergebnis": "abgelehnt", "grund": "schema", "meldung": None} | felder
    return vertrag.ist_gueltig("api/EreignisAntwort", {"ergebnisse": [eintrag]})


def fehler(code: str, details: dict | None = None) -> bool:
    return vertrag.ist_gueltig("api/Fehler", {"fehler": {"code": code, "meldung": "x", "details": details}})


# Sperre und besondere Bücher


def test_gruende_derselben_art_stehen_nebeneinander():
    assert vertrag.tabelle("besondere")["schluessel"] == ["exemplar", "quelle", "ausloeser"]
    assert "notiz" in spalten("besondere")
    assert "notiz" in datei("api/schema.json")["$defs"]["BesonderesBuch"]["required"]


def test_unbestimmt_ist_eine_art_des_werts():
    assert "unbestimmt" in gemeinsam("WertArt")["enum"]
    daten = {"exemplar": UUID, "art_des_werts": "unbestimmt", "grund": None}
    assert vertrag.ist_gueltig("ereignisse/ereignis", ereignis("vorgemerkt", daten))
    assert not vertrag.ist_gueltig("ereignisse/ereignis", ereignis("vorgemerkt", daten | {"art_des_werts": None}))


def test_unbekanntes_ziel_ist_kein_ablehnungsgrund():
    assert not antwort(grund="unbekanntes_ziel")


@pytest.mark.parametrize("grund", ["plan_widerspruechlich", "kasten_vergeben"])
def test_ablehnung_eines_regalplans_ist_endgueltig(grund):
    assert antwort(grund=grund)
    assert grund in datei("api/schema.json")["$defs"]["EreignisGrundEndgueltig"]["enum"]


def test_verkaufsweg_ist_ein_status():
    assert gemeinsam("Verkaufsweg")["enum"] == ["verkaufen", "antiquariat", "spenden"]


# Bedarf der App


def test_nachscan_nennt_sein_exemplar_nur_bei_art_buch():
    anlegen = {
        "aufnahme": UUID, "sammlung": "probe-a", "geraet": UUID, "art": "buch",
        "standort": {"kasten": "K01"}, "begonnen": ZEIT, "exemplar": UUID,
    }
    assert vertrag.ist_gueltig("api/AufnahmeAnlegen", anlegen)
    assert not vertrag.ist_gueltig("api/AufnahmeAnlegen", anlegen | {"art": "regalfoto"})
    assert "exemplar" in spalten("aufnahmen")
    assert "exemplar" in vertrag.schema("ablage/abschluss")["properties"]


def test_freigabe_ohne_behauptete_ausgabe():
    daten = {"kasten": "K01", "boden": None, "exemplare": [{"exemplar": UUID, "ausgabe": None}]}
    vertrag.pruefe("ereignisse/ereignis", ereignis("freigegeben", daten))


# Pipeline und Wiederholbarkeit


def test_funde_und_lesungen_sind_getrennt():
    assert not {"rohantwort", "modell", "prompt_version"} & set(spalten("buchruecken"))
    assert not {"gelesener_text", "modell", "prompt_version"} & set(spalten("buchseiten"))
    assert vertrag.tabelle("ki_antworten")["schluessel"] == ["aufgabe", "eingabe", "modell", "prompt_version", "versuch"]
    assert "gefunden" in spalten("buchruecken")
    assert "vollstaendig" not in spalten("aufnahmen")


def test_keine_uhr_in_den_kennzahlen():
    assert "stand" not in spalten("kennzahlen")
    assert not spalten("kennzahlen")["wert"]["pflicht"]
    assert "gemeldet" not in spalten("auftraege")


def test_isbn_herkunft_hat_einen_eigenen_namen():
    assert "isbn_gescannt" not in spalten("verkauf")
    assert spalten("verkauf")["isbn_aus_scan"]["typ"] == "BOOLEAN"


PLATZ = {"raum", "kasten", "boden", "reihe", "position"}
ANZEIGE = {
    "verkauf": PLATZ | {"titel", "autoren", "ruecken_sha256", "weg", "hinweis", "begruendung", "isbn", "isbn_aus_scan"},
    "isbn_listen": PLATZ | {"liste", "weg", "exemplar", "isbn", "titel", "paket"},
    "besondere": PLATZ | {"exemplar", "titel", "autoren", "ruecken_sha256"},
}


@pytest.mark.parametrize("name", ANZEIGE)
def test_server_braucht_nur_gold(name):
    assert ANZEIGE[name] <= set(spalten(name))


def test_keine_ungenutzten_spalten():
    assert not {"autoren", "ruecken_sha256"} & set(spalten("isbn_listen"))
    assert "paket" not in spalten("besondere")


def test_vorschlag_sagt_ob_die_isbn_vom_barcode_stammt():
    assert "isbn_aus_scan" in datei("api/schema.json")["$defs"]["VerkaufsVorschlag"]["required"]


def test_server_kann_vormerkungen_zu_bildern_filtern():
    assert spalten("verkauf")["bilder"]["typ"] == "ARRAY<STRING>"


def test_stand_datei():
    assert set(vertrag.schema("ablage/stand")["required"]) == {
        "datenbestand", "stand", "letzte_aenderung", "letzte_rueckmeldung",
    }


# KI


@pytest.mark.parametrize("aufgabe", ["seite_lesen", "buch_einordnen"])
def test_neue_ki_antworten_sind_geschlossen(aufgabe):
    text = json.dumps(vertrag.schema(f"ki/{aufgabe}"))
    assert "$ref" not in text and '"additionalProperties": false' in text


def test_einordnung_darf_leer_sein():
    vertrag.pruefe("ki/buch_einordnen", {"gattung": None, "merkmale": []})


def test_die_ki_stuft_kein_buch_als_besonders_ein():
    """Nur ein Mensch merkt vor: Die Antwort hat keinen Platz für Hinweise und keinen freien Text."""
    leer = {"gattung": None, "merkmale": []}
    assert not vertrag.ist_gueltig("ki/buch_einordnen", leer | {"hinweise": []})
    assert "widmung_handschriftlich" not in vertrag.schema("ki/seite_lesen")["properties"]

def test_einordnung_hat_einen_platz_in_silber():
    assert {"gattung", "merkmale", "katalogtreffer"} <= set(spalten("exemplare"))
    assert {"themen", "orte", "reihe_baende"} <= set(spalten("ausgaben"))


# Sicherheit


@pytest.mark.parametrize("grund", ["geraet_falsch", "zeit_falsch"])
def test_neue_ablehnungsgruende(grund):
    assert antwort(grund=grund)


@pytest.mark.parametrize(
    "code", ["geraet_falsch", "zeit_falsch", "ortsdaten_enthalten", "zu_viele_anfragen", "intern"]
)
def test_neue_fehlercodes(code):
    assert fehler(code)


def test_fremde_sammlung_ist_kein_eigener_fehler():
    assert not fehler("sammlung_falsch")


def test_fehlerdetails_sind_geschlossen():
    assert fehler("intern", {"vorgang": UUID})
    assert not fehler("intern", {"wert": "aus der Anfrage"})


def test_info_meldet_die_grenzen():
    info = datei("api/schema.json")["$defs"]["Info"]
    assert "grenzen" in info["required"]
    assert set(info["properties"]["grenzen"]["required"]) == {
        "bild_bytes", "bild_pixel", "bilder_je_aufnahme", "json_bytes",
    }


def offene_grenzen(start: str, knoten) -> list[str]:
    """Texte ohne Längengrenze und Listen ohne Höchstzahl, Verweise eingeschlossen."""
    offen = []

    def suche(knoten, hier: str, weg: str):
        if isinstance(knoten, list):
            for i, wert in enumerate(knoten):
                suche(wert, hier, f"{weg}/{i}")
        if not isinstance(knoten, dict):
            return
        if ziel := knoten.get("$ref"):
            pfad, _, zeiger = ziel.partition("#")
            neu = hier
            if pfad:
                neu = str((vertrag.WURZEL / hier).parent.joinpath(pfad).resolve().relative_to(vertrag.WURZEL))
            inhalt = datei(neu)
            for teil in zeiger.strip("/").split("/"):
                inhalt = inhalt[teil]
            suche(inhalt, neu, f"{weg}>{zeiger}")
        typen = knoten.get("type", [])
        typen = [typen] if isinstance(typen, str) else typen
        if "string" in typen and not {"maxLength", "pattern", "enum", "const"} & set(knoten):
            offen.append(f"{weg}: Text ohne maxLength")
        if "array" in typen and "maxItems" not in knoten:
            offen.append(f"{weg}: Liste ohne maxItems")
        for schluessel, wert in knoten.items():
            suche(wert, hier, f"{weg}/{schluessel}")

    suche(knoten, start, start)
    return offen


@pytest.mark.parametrize("name", ["AufnahmeAnlegen", "AufnahmeAbschluss", "EreignisStapel"])
def test_anfragen_sind_begrenzt(name):
    assert not offene_grenzen("api/schema.json", {"$ref": f"#/$defs/{name}"})


def test_ereignisse_sind_begrenzt():
    pfad = "ereignisse/ereignis.schema.json"
    assert not offene_grenzen(pfad, datei(pfad))


@pytest.mark.parametrize("jahr", [999, 2101])
def test_jahre_haben_grenzen(jahr):
    daten = {"exemplar": UUID, "feld": "erscheinungsjahr", "wert": jahr}
    assert not vertrag.ist_gueltig("ereignisse/ereignis", ereignis("angabe_korrigiert", daten))


@pytest.mark.parametrize("feld", ["reihe", "position"])
def test_platz_am_boden_hat_grenzen(feld):
    assert not vertrag.ist_gueltig("gemeinsam/Standort", {"kasten": "K01", feld: 100000})


def test_ungueltige_kennung_verwirft_nicht_den_stapel():
    vertrag.pruefe("api/EreignisStapel", {"ereignisse": [{"kennung": "kaputt"}, {}]})
    assert antwort(kennung=None)
    assert not antwort(kennung=None, ergebnis="angenommen", grund=None)


def test_ereignisse_halten_den_empfang_fest():
    assert spalten("ereignisse")["empfangen"]["pflicht"]
    assert set(vertrag.schema("ablage/ereignis")["required"]) == {"empfangen", "ereignis"}


@pytest.mark.parametrize(
    ("typ", "wert"),
    [
        ("Uuid", UUID), ("Zeit", ZEIT), ("Sha256", SHA), ("Isbn13", "9780000000002"), ("Sprache", "de"),
        ("Schrift", "Latn"), ("SammlungKennung", "probe-a"), ("Code", "K01"), ("Version", "1.0.0"),
        ("Barcode", "9780000000002"),
    ],
)
def test_kein_zeilenumbruch_am_ende(typ, wert):
    assert vertrag.ist_gueltig(f"gemeinsam/{typ}", wert)
    assert not vertrag.ist_gueltig(f"gemeinsam/{typ}", wert + "\n")


def test_jedes_muster_laeuft_auch_ohne_lookahead():
    """Go kennt kein Lookahead, und das Synology-Plugin liest dieselben Dateien."""

    def muster(knoten):
        if isinstance(knoten, dict):
            if isinstance(knoten.get("pattern"), str):
                yield knoten["pattern"]
            knoten = list(knoten.values())
        if isinstance(knoten, list):
            for wert in knoten:
                yield from muster(wert)

    ordner = ["api", "ki", "ablage", "ereignisse"]
    pfade = [vertrag.WURZEL / "gemeinsam.schema.json", *(p for o in ordner for p in (vertrag.WURZEL / o).glob("*.json"))]
    alle = [m for p in pfade for m in muster(json.loads(p.read_text(encoding="utf-8")))]
    spec = yaml.safe_load((vertrag.WURZEL / "api/openapi.yaml").read_text(encoding="utf-8"))
    alle += muster(spec)
    assert alle
    for eines in alle:
        assert eines.startswith("^") and eines.endswith("$") and "(?" not in eines, eines


def aufrufe():
    spec = yaml.safe_load((vertrag.WURZEL / "api/openapi.yaml").read_text(encoding="utf-8"))
    return [
        (f"{methode} {pfad}", aufruf)
        for pfad, eintrag in spec["paths"].items()
        for methode, aufruf in eintrag.items()
        if methode in {"get", "post", "put"}
    ]


@pytest.mark.parametrize(("name", "aufruf"), aufrufe(), ids=[n for n, _ in aufrufe()])
def test_jeder_aufruf_kennt_429_500_503(name, aufruf):
    assert {"429", "500", "503"} <= set(aufruf["responses"])


def test_fremdes_ist_unbekannt_statt_verboten():
    for name, aufruf in aufrufe():
        erlaubt = {"403"} if name.startswith(("post /v1/captures", "put ")) else set()
        assert not ({"403"} & set(aufruf["responses"])) - erlaubt, name


# Entscheidung je Art, Höchstlängen


@pytest.mark.parametrize("arten", [[], ["unbestimmt"], ["bibliophil", "unbestimmt"]])
def test_doch_verkaufen_nennt_die_gesehenen_arten(arten):
    daten = {"exemplar": UUID, "entscheidung": "doch_verkaufen", "arten": arten}
    vertrag.pruefe("ereignisse/ereignis", ereignis("entscheidung_besonders", daten))
    falsch = daten | {"arten": ["teuer"]}
    assert not vertrag.ist_gueltig("ereignisse/ereignis", ereignis("entscheidung_besonders", falsch))


def test_doch_verkaufen_ohne_arten_ist_ungueltig():
    daten = {"exemplar": UUID, "entscheidung": "doch_verkaufen"}
    assert not vertrag.ist_gueltig("ereignisse/ereignis", ereignis("entscheidung_besonders", daten))
    daten["entscheidung"] = "behalten"
    vertrag.pruefe("ereignisse/ereignis", ereignis("entscheidung_besonders", daten))


def test_ki_werte_passen_zu_den_gemeinsamen():
    einordnen = vertrag.schema("ki/buch_einordnen")["properties"]
    assert einordnen["gattung"]["enum"] == [*gemeinsam("Gattung")["enum"], None]
    assert einordnen["merkmale"]["items"]["enum"] == gemeinsam("Merkmal")["enum"]


def test_jeder_grund_hat_eine_zeit():
    assert spalten("besondere")["zeitpunkt"]["pflicht"]


@pytest.mark.parametrize(
    "pfad",
    sorted(
        str(p.relative_to(vertrag.WURZEL))
        for gruppe in ("ki", "ablage", "ereignisse")
        for p in (vertrag.WURZEL / gruppe).glob("*.schema.json")
    )
    + ["api/schema.json", "gemeinsam.schema.json"],
)
def test_jeder_text_hat_eine_hoechstlaenge(pfad):
    offen = []

    def suche(knoten, weg: str):
        if isinstance(knoten, list):
            for i, wert in enumerate(knoten):
                suche(wert, f"{weg}/{i}")
        if not isinstance(knoten, dict):
            return
        typen = knoten.get("type", [])
        if "string" in ([typen] if isinstance(typen, str) else typen):
            if not {"maxLength", "pattern", "enum", "const"} & set(knoten):
                offen.append(weg)
        for schluessel, wert in knoten.items():
            suche(wert, f"{weg}/{schluessel}")

    suche(datei(pfad), pfad)
    assert not offen


@pytest.mark.parametrize(("feld", "lang"), [("titel", 500), ("widmung", 2000)])
def test_hoechstlaenge_je_feld(feld, lang):
    daten = {"exemplar": UUID, "feld": feld, "wert": "x" * lang}
    assert vertrag.ist_gueltig("ereignisse/ereignis", ereignis("angabe_korrigiert", daten))
    daten["wert"] += "x"
    assert not vertrag.ist_gueltig("ereignisse/ereignis", ereignis("angabe_korrigiert", daten))


def test_notiz_darf_lang_sein():
    daten = {"exemplar": UUID, "entscheidung": "behalten", "notiz": "x" * 2000}
    assert vertrag.ist_gueltig("ereignisse/ereignis", ereignis("entscheidung_besonders", daten))
    daten["notiz"] += "x"
    assert not vertrag.ist_gueltig("ereignisse/ereignis", ereignis("entscheidung_besonders", daten))


# Verarbeitet, Stand, Warteschlange, offene Vormerkung


def test_verarbeitete_ereignisse_haben_eine_tabelle():
    definition = vertrag.tabelle("verarbeitet")
    assert definition["schicht"] == "technik" and definition["schluessel"] == ["ereignis"]


def test_leere_isbn_liste_entfaellt():
    daten = {"stand": None, "listen": [{"liste": 1, "weg": "verkaufen", "eintraege": []}]}
    assert not vertrag.ist_gueltig("api/IsbnListen", daten)


def test_stand_ist_leer_vor_dem_ersten_lauf():
    daten = {"datenbestand": UUID, "stand": None, "letzte_aenderung": 0, "letzte_rueckmeldung": 0}
    vertrag.pruefe("ablage/stand", daten)


def test_vorlaeufige_und_endgueltige_ablehnung():
    defs = datei("api/schema.json")["$defs"]
    spaeter = set(defs["EreignisGrundSpaeter"]["enum"])
    endgueltig = set(defs["EreignisGrundEndgueltig"]["enum"])
    assert spaeter == {"zeit_falsch", "geraet_falsch", "sammlung_falsch"}
    assert endgueltig == {"schema", "inhalt_abweichend", "zweck_falsch", "vorgemerkt", "isbn_ungueltig",
                          "plan_widerspruechlich", "kasten_vergeben"}
    for grund in spaeter | endgueltig:
        assert antwort(grund=grund)


def test_offene_vormerkung_kommt_in_results():
    daten = {"aufnahme": UUID, "bild": UUID, "punkt": None, "art_des_werts": "unbestimmt", "grund": None}

    def gueltig(inhalt):
        eintrag = {"nummer": 1, "zeitpunkt": ZEIT, "art": "vormerkung", "kennung": UUID, "geloescht": False}
        seite = {"eintraege": [eintrag | {"daten": inhalt}], "naechste": 1, "weitere": False}
        return vertrag.ist_gueltig("api/Rueckmeldungen", seite)

    assert gueltig(daten)
    assert not gueltig({k: v for k, v in daten.items() if k != "bild"})


# Pfade, Abfragen, Muster


@pytest.mark.parametrize("ab", ["a b", "'; --", "../x", ""])
def test_ab_nimmt_keinen_freien_text(ab):
    seite = {"stand": None, "eintraege": [], "weiter": ab}
    assert not vertrag.ist_gueltig("api/VerkaufsVorschlaege", seite)
    spec = yaml.safe_load((vertrag.WURZEL / "api/openapi.yaml").read_text(encoding="utf-8"))
    muster = spec["paths"]["/v1/verkauf/vorschlaege"]["get"]["parameters"][0]["schema"]["pattern"]
    assert muster == datei("api/schema.json")["$defs"]["VerkaufsVorschlaege"]["properties"]["weiter"]["pattern"]


@pytest.mark.parametrize("pfad", ["ereignisse/ereignis", "ablage/ereignis", "api/EreignisAntwort"])
def test_zeilenumbruch_faellt_auch_ueber_verweise_auf(pfad):
    def daten(kennung):
        eins = ereignis("standort_geaendert", {"exemplar": UUID, "standort": {"kasten": "K01"}}) | {"kennung": kennung}
        return {
            "ereignisse/ereignis": eins,
            "ablage/ereignis": {"empfangen": ZEIT, "ereignis": eins},
            "api/EreignisAntwort": {
                "ergebnisse": [{"stelle": 0, "kennung": kennung, "ergebnis": "angenommen", "grund": None, "meldung": None}]
            },
        }[pfad]

    assert vertrag.ist_gueltig(pfad, daten(UUID))
    assert not vertrag.ist_gueltig(pfad, daten(UUID + "\n"))


def test_aufnahmen_halten_den_ganzen_standort_fest():
    """Silber liest nur Bronze: Was die Abschlussdatei zum Platz sagt, steht in `aufnahmen`."""
    assert set(gemeinsam("Standort")["properties"]) <= set(spalten("aufnahmen"))
    for feld in ("reihe", "position"):
        assert (spalten("aufnahmen")[feld]["typ"], spalten("aufnahmen")[feld]["pflicht"]) == ("INT", False)


def test_gemerkte_pruefer_lesen_keine_datei(monkeypatch):
    """Die Pipeline prüft tausende Zeilen; jede Prüfung darf nicht neu lesen und durchsuchen."""
    ereignis_ = ereignis("freigegeben", {
        "kasten": "K01", "boden": None, "exemplare": [{"exemplar": UUID, "ausgabe": None}]})
    vertrag.pruefe("ereignisse/ereignis", ereignis_)
    assert vertrag.validator("ereignisse/ereignis") is vertrag.validator("ereignisse/ereignis")

    def keine_datei(*args, **kwargs):
        raise AssertionError("Datei gelesen")

    monkeypatch.setattr("pathlib.Path.read_text", keine_datei)
    vertrag.pruefe("ereignisse/ereignis", ereignis_)
    assert not vertrag.ist_gueltig("ereignisse/ereignis", ereignis_ | {"art": "unbekannt"})
