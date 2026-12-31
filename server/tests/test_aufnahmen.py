"""Anlegen, hochladen, abschließen: jeder Schritt darf wiederholt werden."""
import json

import kolophon_contracts as vertrag
import pytest

import daten
from conftest import NUN, Welt, lege_bild_hoch, schliesse_ab

AUFNAHME = daten.kennung("aufnahme")


def eingang(welt):
    return sorted((welt.ordner() / "eingang").iterdir())


def angelegt(api, **anders):
    assert api.post("/v1/captures", json=daten.aufnahme(**anders)).status_code == 201


def test_anlegen_zaehlt_einmal(welt, api):
    erste = api.post("/v1/captures", json=daten.aufnahme())
    assert erste.status_code == 201
    assert erste.json() == {"aufnahme": AUFNAHME, "art": "kasten", "stand": "offen", "bilder": []}
    assert api.post("/v1/captures", json=daten.aufnahme()).status_code == 200
    # Fehlendes und null sind dasselbe
    koerper = daten.aufnahme(exemplar=None)
    del koerper["standort"]["boden"]
    assert api.post("/v1/captures", json=koerper).status_code == 200


def test_gleiche_kennung_anderer_inhalt(api):
    angelegt(api)
    antwort = api.post("/v1/captures", json=daten.aufnahme(art="regalfoto"))
    assert antwort.status_code == 409
    assert antwort.json()["fehler"]["code"] == "konflikt"


@pytest.mark.parametrize("zeit, status", [
    ("2030-01-01T12:05:00Z", 201), ("2030-01-01T12:05:01Z", 422), ("2031-01-01T00:00:00Z", 422),
])
def test_zeit_in_der_zukunft(welt, api, zeit, status):
    antwort = api.post("/v1/captures", json=daten.aufnahme(begonnen=zeit))
    assert antwort.status_code == status
    if status == 422:
        assert antwort.json()["fehler"]["code"] == "zeit_falsch"
        assert welt.speicher.aufnahme("probe-a", AUFNAHME) is None


@pytest.mark.parametrize("aendere, feld", [
    ({"begonnen": "2030-02-31T10:00:00Z"}, "begonnen"),
    ({"geraet": "kein-geraet"}, "geraet"),
    ({"standort": {"kasten": "K 1"}}, "kasten"),
    ({"standort": {}}, "kasten"),
    ({"art": "kasten", "exemplar": daten.kennung("e")}, "art"),
    ({"geheim": "Wert-der-nicht-zurueckkommt"}, None),
    ({"standort": {"kasten": "K01", "raum": "a\u0000b"}}, None),
])
def test_ungueltige_anfrage(api, aendere, feld):
    antwort = api.post("/v1/captures", json=daten.aufnahme() | aendere)
    assert antwort.status_code == 422
    fehler = antwort.json()["fehler"]
    assert fehler["code"] == "anfrage_ungueltig"
    assert "nicht-zurueckkommt" not in antwort.text and "geheim" not in antwort.text
    if feld:
        assert fehler["details"] == {"feld": feld}


def test_fehlendes_feld_wird_genannt(api):
    koerper = daten.aufnahme()
    del koerper["standort"]
    assert api.post("/v1/captures", json=koerper).json()["fehler"]["details"] == {"feld": "standort"}


@pytest.mark.parametrize("kennung", ["x", "..", AUFNAHME.upper(), AUFNAHME + "%0A", "0" * 36])
def test_missgebildete_kennung_ist_unbekannt(api, kennung):
    angelegt(api)
    assert api.get(f"/v1/captures/{kennung}").status_code == 404
    assert api.post(f"/v1/captures/{kennung}/abschluss", json=daten.abschluss()).status_code == 404
    antwort = api.put(f"/v1/captures/{kennung}/bilder/{daten.kennung('b')}", content=daten.bild(1),
                      headers={"X-Kolophon-SHA256": daten.pruefsumme(daten.bild(1))})
    assert antwort.status_code == 404


def test_bilder_zaehlen_einmal(welt, api):
    angelegt(api)
    assert lege_bild_hoch(api).status_code == 201
    zweite = lege_bild_hoch(api)
    assert zweite.status_code == 200
    assert zweite.json() == {
        "bild": daten.kennung("bild1"), "sha256": daten.pruefsumme(daten.bild(1))}
    # gleicher Inhalt unter zwei Kennungen ist erlaubt
    assert lege_bild_hoch(api, 1, "nochmal").status_code == 201
    assert len(list((welt.ordner() / "bilder").glob("*.jpg"))) == 1
    assert api.get(f"/v1/captures/{AUFNAHME}").json()["bilder"] == sorted(
        [daten.kennung("bild1"), daten.kennung("nochmal")])


def test_gleiches_bild_anderer_inhalt(api):
    angelegt(api)
    assert lege_bild_hoch(api).status_code == 201
    antwort = lege_bild_hoch(api, 2, "bild1")
    assert antwort.status_code == 409 and antwort.json()["fehler"]["code"] == "konflikt"
    angelegt(api, name="zweite")
    assert lege_bild_hoch(api, aufnahme="zweite").status_code == 409


def test_vor_dem_abschluss_wird_nichts_verarbeitet(welt, api):
    angelegt(api)
    lege_bild_hoch(api)
    assert eingang(welt) == [] and welt.pipeline.laeufe == []
    assert api.get(f"/v1/captures/{AUFNAHME}").json()["stand"] == "offen"


def test_abschluss(welt, api):
    angelegt(api, art="buch", exemplar=daten.kennung("e"))
    lege_bild_hoch(api, 1)
    lege_bild_hoch(api, 2)
    erste = daten.angabe("bild2", daten.bild(2), seite="ruecken", barcode="9783000000010")
    zweite = daten.angabe("bild1", daten.bild(1), bewegung={"x": 0.1, "y": 0}, seite=None)
    antwort = schliesse_ab(api, erste, zweite)
    assert antwort.status_code == 200 and antwort.json()["stand"] == "abgeschlossen"
    assert welt.pipeline.laeufe == ["probe-a"]

    [datei] = eingang(welt)
    assert datei.name == f"{AUFNAHME}.json"
    inhalt = json.loads(datei.read_text())
    vertrag.pruefe("ablage/abschluss", inhalt)
    assert inhalt["anzahl"] == 2 and inhalt["sammlung"] == "probe-a" and inhalt["art"] == "buch"
    assert inhalt["geraet"] == daten.GERAET and inhalt["exemplar"] == daten.kennung("e")
    assert [b["bild"] for b in inhalt["bilder"]] == [daten.kennung("bild2"), daten.kennung("bild1")]
    for b in inhalt["bilder"]:
        assert daten.pruefsumme((welt.ordner() / b["datei"]).read_bytes()) == b["sha256"]
    assert inhalt["bilder"][0]["barcode"] == "9783000000010"


def test_abschluss_zaehlt_einmal(welt, api):
    angelegt(api)
    lege_bild_hoch(api)
    assert schliesse_ab(api).status_code == 200
    [datei] = eingang(welt)
    vorher = datei.read_bytes(), datei.stat().st_mtime_ns
    assert schliesse_ab(api).status_code == 200
    assert (datei.read_bytes(), datei.stat().st_mtime_ns) == vorher
    antwort = schliesse_ab(api, abgeschlossen="2030-01-01T10:00:01Z")
    assert antwort.status_code == 409 and antwort.json()["fehler"]["code"] == "konflikt"
    assert datei.read_bytes() == vorher[0]
    assert api.post("/v1/captures", json=daten.aufnahme()).json()["stand"] == "abgeschlossen"
    # nach dem Abschluss kommt kein Bild mehr dazu, das schon gespeicherte bleibt unschädlich
    assert lege_bild_hoch(api, 2).status_code == 409
    assert lege_bild_hoch(api, 1).status_code == 200


def test_abschluss_mit_fehlendem_bild(welt, api):
    angelegt(api)
    lege_bild_hoch(api)
    antwort = schliesse_ab(api, daten.angabe(), daten.angabe("bild2", daten.bild(2)))
    assert antwort.status_code == 409
    fehler = antwort.json()["fehler"]
    assert fehler["code"] == "unvollstaendig"
    assert fehler["details"] == {"fehlende": [daten.kennung("bild2")]}
    assert eingang(welt) == [] and welt.pipeline.laeufe == []
    # ein nicht genanntes Bild stört nicht, das fehlende lässt sich nachholen
    lege_bild_hoch(api, 2)
    assert schliesse_ab(api, daten.angabe("bild2", daten.bild(2))).status_code == 200
    assert len(json.loads(eingang(welt)[0].read_text())["bilder"]) == 1


def test_verschwundene_bilddatei_gilt_als_fehlend(welt, api):
    angelegt(api)
    lege_bild_hoch(api)
    next((welt.ordner() / "bilder").glob("*.jpg")).unlink()
    assert schliesse_ab(api).json()["fehler"]["code"] == "unvollstaendig"
    assert lege_bild_hoch(api).status_code == 200  # nachgeliefert
    assert schliesse_ab(api).status_code == 200


@pytest.mark.parametrize("koerper, status, code", [
    (daten.abschluss() | {"anzahl": 2}, 422, "anfrage_ungueltig"),
    (daten.abschluss(daten.angabe(), daten.angabe()), 422, "anfrage_ungueltig"),
    (daten.abschluss() | {"abgeschlossen": "2030-01-01T13:00:00Z"}, 422, "zeit_falsch"),
    (daten.abschluss(daten.angabe(aufgenommen="2030-01-01T13:00:00Z")), 422, "zeit_falsch"),
    (daten.abschluss() | {"abgeschlossen": "2030-13-01T10:00:00Z"}, 422, "anfrage_ungueltig"),
    (daten.abschluss(daten.angabe(aufgenommen="2030-02-31T10:00:00Z")), 422, "anfrage_ungueltig"),
    (daten.abschluss(daten.angabe(daten=daten.bild(2))), 409, "konflikt"),
    (daten.abschluss(*[daten.angabe(f"b{i}") for i in range(6)]), 413, "zu_gross"),
], ids=["anzahl", "doppelt", "spaet", "bild-spaet", "monat", "tag", "summe", "zu-viele"])
def test_abschluss_abgelehnt(welt, api, koerper, status, code):
    angelegt(api)
    lege_bild_hoch(api)
    antwort = api.post(f"/v1/captures/{AUFNAHME}/abschluss", json=koerper)
    assert antwort.status_code == status, antwort.text
    assert antwort.json()["fehler"]["code"] == code
    assert eingang(welt) == []
    assert schliesse_ab(api).status_code == 200


# --- Abbruch an jeder Stelle ---

STELLEN = [
    ("speicher", "geraet_binden"), ("speicher", "aufnahme_anlegen"), ("ablage", "schreibe_bild"),
    ("speicher", "bild_anlegen"), ("speicher", "abschluss_vormerken"),
    ("ablage", "schreibe_abschluss"), ("speicher", "abschluss_fertig"), ("pipeline", "anstossen"),
]


def kompletter_ablauf(api):
    """Wie die App: Jeder Schritt wird wiederholt, bis er angekommen ist."""
    def bis_es_klappt(schritt):
        for _ in range(3):
            antwort = schritt()
            if antwort.status_code < 500:
                assert antwort.status_code in (200, 201), antwort.text
                return
        raise AssertionError("kommt nicht durch")

    bis_es_klappt(lambda: api.post("/v1/captures", json=daten.aufnahme()))
    bis_es_klappt(lambda: lege_bild_hoch(api, 1))
    bis_es_klappt(lambda: lege_bild_hoch(api, 2))
    bis_es_klappt(lambda: schliesse_ab(api, daten.angabe(), daten.angabe("bild2", daten.bild(2))))


def endzustand(welt):
    dateien = {
        str(p.relative_to(welt.ordner())): p.read_bytes()
        for p in sorted(welt.ordner().rglob("*")) if p.is_file() and p.name != "stand.json"
    }
    aufnahme = welt.speicher.aufnahme("probe-a", AUFNAHME)
    return dateien, aufnahme, welt.speicher.bilder("probe-a", AUFNAHME)


@pytest.mark.parametrize("danach", [False, True], ids=["davor", "danach"])
@pytest.mark.parametrize("teil, methode", STELLEN)
def test_nach_jedem_abbruch_fortsetzbar(tmp_path, monkeypatch, teil, methode, danach):
    ohne = Welt(tmp_path / "ohne")
    kompletter_ablauf(ohne.api())

    welt = Welt(tmp_path / "mit")
    ziel = getattr(welt, teil)
    echt, abgebrochen = getattr(ziel, methode), []

    def einmal_abbrechen(*a, **k):
        if abgebrochen:
            return echt(*a, **k)
        abgebrochen.append(True)
        if danach:
            echt(*a, **k)
        raise OSError("abgebrochen")

    monkeypatch.setattr(ziel, methode, einmal_abbrechen)
    kompletter_ablauf(welt.api())
    assert abgebrochen
    assert endzustand(welt) == endzustand(ohne)
    assert welt.pipeline.laeufe


def test_abbruch_zeigt_offen_bis_die_abschlussdatei_liegt(welt, api, monkeypatch):
    angelegt(api)
    lege_bild_hoch(api)

    def kein_platz(*a, **k):
        raise OSError("Platte voll")

    monkeypatch.setattr(welt.ablage, "schreibe_abschluss", kein_platz)
    assert schliesse_ab(api).status_code == 503
    assert api.get(f"/v1/captures/{AUFNAHME}").json()["stand"] == "offen"
    monkeypatch.undo()
    # ein anderer Abschluss als der schon gesendete bleibt ein Widerspruch
    assert schliesse_ab(api, abgeschlossen="2030-01-01T10:00:01Z").status_code == 409
    assert schliesse_ab(api).status_code == 200


def test_wiederholung_auch_wenn_die_uhr_zurueckgestellt_wurde(welt, api):
    angelegt(api)
    lege_bild_hoch(api)
    assert schliesse_ab(api).status_code == 200
    welt.nun = NUN.replace(year=2029)
    assert api.post("/v1/captures", json=daten.aufnahme()).status_code == 200
    assert schliesse_ab(api).status_code == 200


def test_angestossen_wird_erst_wenn_die_datei_da_ist(welt, api):
    gesehen = []
    welt.pipeline.beim_anstossen = lambda _: gesehen.append(
        sorted(p.name for p in (welt.ordner() / "eingang").iterdir()))
    assert api.post("/v1/captures", json=daten.aufnahme()).status_code == 201
    lege_bild_hoch(api)
    assert schliesse_ab(api).status_code == 200
    assert gesehen == [[f"{daten.kennung('aufnahme')}.json"]]


@pytest.mark.parametrize("zahl", ["1e999", "-1e999"])
def test_unendliche_zahl(api, zahl):
    koerper = json.dumps(daten.aufnahme())[:-1] + f', "x": {zahl}}}'
    antwort = api.post("/v1/captures", content=koerper,
                       headers={"Content-Type": "application/json"})
    assert antwort.status_code == 422
    assert antwort.json()["fehler"]["details"] is None  # schon beim Lesen, nicht erst am Feld


def test_abschluss_reicht_naechster_boden_weiter(welt, api):
    angelegt(api)
    lege_bild_hoch(api, 1)
    lege_bild_hoch(api, 2)
    erste = daten.angabe("bild1", daten.bild(1), naechster_boden=False)
    zweite = daten.angabe("bild2", daten.bild(2), naechster_boden=True)
    assert schliesse_ab(api, erste, zweite).status_code == 200
    [datei] = eingang(welt)
    inhalt = json.loads(datei.read_text())
    vertrag.pruefe("ablage/abschluss", inhalt)
    assert [b.get("naechster_boden", False) for b in inhalt["bilder"]] == [False, True]
    # Weglassen heißt false: Die Wiederholung ohne das Feld ist derselbe Abschluss
    del erste["naechster_boden"]
    assert schliesse_ab(api, erste, zweite).status_code == 200
