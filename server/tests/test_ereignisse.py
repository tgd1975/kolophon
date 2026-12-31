"""Ereignisse: einmal zählen, Fehlerhaftes hält nichts auf, abgelehnt nur mit Grund."""
import json

import kolophon_contracts as vertrag
import pytest

import daten
from conftest import sende

E = daten.kennung("e")


def status(wert="spenden", **anders):
    return daten.ereignis("status_geaendert", exemplar=E, status=wert, **anders)


def dateien(welt, sammlung="probe-a"):
    return sorted((welt.ordner(sammlung) / "ereignisse").iterdir())


def test_angenommen_mit_datei(welt, api):
    ereignis = status()
    antwort = api.post("/v1/events", json={"ereignisse": [ereignis]})
    assert antwort.json() == {"ergebnisse": [{
        "stelle": 0, "kennung": ereignis["kennung"], "ergebnis": "angenommen",
        "grund": None, "meldung": None,
    }]}
    [datei] = dateien(welt)
    assert datei.name == ereignis["kennung"] + ".json"
    inhalt = json.loads(datei.read_text())
    vertrag.pruefe("ablage/ereignis", inhalt)
    assert inhalt == {"empfangen": "2030-01-01T12:00:00Z", "ereignis": ereignis}
    assert welt.pipeline.laeufe == ["probe-a"]


def test_zaehlt_einmal(welt, api):
    ereignis = status()
    assert sende(api, ereignis, ereignis) == [("angenommen", None), ("bekannt", None)]
    [datei] = dateien(welt)
    vorher = datei.read_bytes()
    welt.nun = welt.nun.replace(hour=13)
    umsortiert = dict(reversed(list(ereignis.items())))
    assert sende(api, umsortiert) == [("bekannt", None)]
    assert datei.read_bytes() == vorher
    assert len(welt.speicher.ereignisse("probe-a", ["status_geaendert"])) == 1


def test_gleiche_kennung_anderer_inhalt(welt, api):
    erstes = status(name="x")
    assert sende(api, erstes) == [("angenommen", None)]
    anderes = status("entnommen", name="x")
    assert sende(api, anderes) == [("abgelehnt", "inhalt_abweichend")]
    assert json.loads(dateien(welt)[0].read_text())["ereignis"] == erstes


def test_fehlerhaftes_haelt_die_anderen_nicht_auf(welt, api):
    gut = status()
    ohne_kennung = {k: v for k, v in gut.items() if k != "kennung"}
    korrektur = daten.ereignis("angabe_korrigiert", exemplar=E, feld="titel", wert="x")
    schlecht = [
        "kein Objekt", None, 7, [], ohne_kennung,
        status(name="a") | {"art": "erfunden"},
        status(name="b") | {"zeitpunkt": "2030-02-31T10:00:00Z"},
        status(name="c") | {"extra": 1},
        status(name="d") | {"daten": {"exemplar": E}},
        korrektur | {"daten": {"exemplar": E, "feld": "titel", "wert": "a\u0000b"}},
        korrektur | {"daten": {"exemplar": E, "feld": "titel", "wert": "\ud800"}},
        status(name="e") | {"kennung": "nicht-eine-kennung"},
    ]
    antwort = api.post("/v1/events", content=json.dumps({"ereignisse": [*schlecht, gut]}))
    assert antwort.status_code == 200, antwort.text
    ergebnisse = antwort.json()["ergebnisse"]
    assert [e["stelle"] for e in ergebnisse] == list(range(len(schlecht) + 1))
    assert {(e["ergebnis"], e["grund"]) for e in ergebnisse[:-1]} == {("abgelehnt", "schema")}
    assert [e["kennung"] for e in ergebnisse[:5]] == [None] * 5
    assert ergebnisse[5]["kennung"] == daten.kennung("a")
    assert ergebnisse[11]["kennung"] is None
    assert all(e["meldung"] for e in ergebnisse[:-1])
    assert ergebnisse[-1]["ergebnis"] == "angenommen"
    assert len(dateien(welt)) == 1


@pytest.mark.parametrize("ereignis, grund", [
    (status(zeitpunkt="2030-01-01T12:05:01Z"), "zeit_falsch"),
    (status(sammlung="probe-b"), "sammlung_falsch"),
    (status("vorhanden"), "zweck_falsch"),
], ids=["zeit", "sammlung", "zweck"])
def test_abgelehnt_und_nicht_gespeichert(welt, api, ereignis, grund):
    assert sende(api, ereignis) == [("abgelehnt", grund)]
    assert dateien(welt) == [] and welt.pipeline.laeufe == []
    assert welt.speicher.ereignis("probe-a", ereignis["kennung"]) is None


def test_nach_zeit_falsch_darf_die_app_den_zeitpunkt_berichtigen(api):
    assert sende(api, status(name="x", zeitpunkt="2031-01-01T00:00:00Z")) == [
        ("abgelehnt", "zeit_falsch")]
    assert sende(api, status(name="x")) == [("angenommen", None)]


@pytest.mark.parametrize("wert, ergebnis", [
    ("vorhanden", ("angenommen", None)), ("abgegeben", ("angenommen", None)),
    ("verkaufen", ("abgelehnt", "zweck_falsch")), ("offen", ("abgelehnt", "zweck_falsch")),
])
def test_status_passt_zum_zweck(welt, wert, ergebnis):
    assert sende(welt.api("regal"), status(wert, sammlung="regal")) == [ergebnis]


@pytest.mark.parametrize("art, werte", [
    ("paket_zugeordnet", {"paket": "P1"}), ("ankauf_gemeldet", {"angenommen": True}),
])
def test_bibliothek_verkauft_nicht(welt, art, werte):
    ereignis = daten.ereignis(art, sammlung="regal", exemplar=E, **werte)
    assert sende(welt.api("regal"), ereignis) == [("abgelehnt", "zweck_falsch")]
    assert welt.tabellen.gelesen == []


@pytest.mark.parametrize("art, werte", [
    ("isbn_gescannt", {"isbn": "9783000000017", "exemplar": E}),
    ("angabe_korrigiert", {"exemplar": E, "feld": "isbn", "wert": "9783000000017"}),
])
def test_isbn_mit_falscher_pruefziffer(api, art, werte):
    assert sende(api, daten.ereignis(art, **werte)) == [("abgelehnt", "isbn_ungueltig")]


def test_gueltige_und_geleerte_isbn(api):
    assert sende(
        api,
        daten.ereignis("isbn_gescannt", isbn="9783000000010", standort={"kasten": "K01"}),
        daten.ereignis("angabe_korrigiert", exemplar=E, feld="isbn", wert=None),
    ) == [("angenommen", None), ("angenommen", None)]


def test_jede_art_wird_auch_mit_offenem_ziel_angenommen(api):
    anderes = daten.kennung("f")
    alle = [
        daten.ereignis("ausgabe_bestaetigt", exemplar=E, ausgabe=daten.kennung("a")),
        daten.ereignis("angabe_korrigiert", exemplar=E, feld="titel", wert="Erfunden"),
        daten.ereignis("isbn_gescannt", isbn="9783000000010", exemplar=E),
        daten.ereignis("freigegeben", kasten="K01", boden=None, exemplare=[]),
        daten.ereignis("vorgemerkt", bild=daten.kennung("b"), art_des_werts="selten", grund=None),
        daten.ereignis("entscheidung_besonders", exemplar=E, entscheidung="behalten"),
        status(),
        daten.ereignis("standort_geaendert", exemplar=E, standort={"kasten": "K02"}),
        daten.ereignis("ankauf_gemeldet", exemplar=anderes, angenommen=False),
        daten.ereignis("paket_zugeordnet", exemplar=anderes, paket="P1"),
    ]
    assert sende(api, *alle) == [("angenommen", None)] * len(alle)


@pytest.mark.parametrize("koerper", [
    {}, {"ereignisse": []}, {"ereignisse": [1] * 501}, {"ereignisse": {}},
    {"ereignisse": [1], "mehr": 1},
], ids=["leer", "ohne", "zu-viele", "objekt", "mehr"])
def test_stapel_ungueltig(api, koerper):
    antwort = api.post("/v1/events", json=koerper)
    assert antwort.status_code == 422 and antwort.json()["fehler"]["code"] == "anfrage_ungueltig"


def test_stapel_zu_gross(api):
    antwort = api.post("/v1/events", json={"ereignisse": ["x" * 30_000]})
    assert antwort.status_code == 413


@pytest.mark.parametrize("teil, methode", [
    ("speicher", "ereignis_anlegen"), ("ablage", "schreibe_ereignis"), ("pipeline", "anstossen"),
])
@pytest.mark.parametrize("danach", [False, True], ids=["davor", "danach"])
def test_nach_abbruch_fortsetzbar(welt, api, monkeypatch, teil, methode, danach):
    ziel = getattr(welt, teil)
    echt = getattr(ziel, methode)

    def abbrechen(*a, **k):
        if danach:
            echt(*a, **k)
        raise RuntimeError("abgebrochen")

    monkeypatch.setattr(ziel, methode, abbrechen)
    ereignis = status()
    assert api.post("/v1/events", json={"ereignisse": [ereignis]}).status_code == 500
    monkeypatch.undo()
    [(ergebnis, _)] = sende(api, ereignis)
    assert ergebnis in ("angenommen", "bekannt")
    assert [p.name for p in dateien(welt)] == [ereignis["kennung"] + ".json"]
    assert welt.pipeline.laeufe


def test_abbruch_mitten_im_stapel_stoesst_trotzdem_an(welt, api, monkeypatch):
    echt = welt.ablage.schreibe_ereignis
    erste, zweite = status(name="a"), status(name="b")

    def beim_zweiten(sammlung, kennung, inhalt):
        if kennung == zweite["kennung"]:
            raise RuntimeError("abgebrochen")
        echt(sammlung, kennung, inhalt)

    monkeypatch.setattr(welt.ablage, "schreibe_ereignis", beim_zweiten)
    assert api.post("/v1/events", json={"ereignisse": [erste, zweite]}).status_code == 500
    assert welt.pipeline.laeufe == ["probe-a"]


def test_angestossen_wird_erst_wenn_die_ereignisse_da_sind(welt, api):
    gesehen = []
    welt.pipeline.beim_anstossen = lambda _: gesehen.append(
        sorted(p.name for p in (welt.ordner() / "ereignisse").iterdir()))
    stapel = [daten.ereignis("isbn_gescannt", name=n, isbn="9783000000010",
                             standort={"kasten": "K01"}) for n in ("eins", "zwei")]
    sende(api, *stapel)
    assert gesehen == [sorted(f"{e['kennung']}.json" for e in stapel)]


def test_ein_stapel_eine_verbindung_und_das_geraet_einmal(welt, api, monkeypatch):
    aufrufe = []
    for name in ("geraet_binden", "ereignis", "ereignis_anlegen"):
        echt = getattr(welt.speicher, name)

        def merke(*argumente, name=name, echt=echt):
            aufrufe.append((name, welt.speicher.gebuendelt))
            return echt(*argumente)

        monkeypatch.setattr(welt.speicher, name, merke)
    stapel = [daten.ereignis("isbn_gescannt", name=n, isbn="9783000000010",
                             standort={"kasten": "K01"}) for n in ("a", "b", "c")]
    assert sende(api, *stapel) == [("angenommen", None)] * 3
    assert [a for a in aufrufe if a[0] == "geraet_binden"] == [("geraet_binden", True)]
    assert all(gebuendelt for _, gebuendelt in aufrufe)
