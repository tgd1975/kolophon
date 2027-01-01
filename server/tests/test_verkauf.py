"""Listen, Vorschläge, besondere Bücher und Kennzahlen; Gesperrtes bleibt draußen."""
import pytest

import daten
from conftest import lege_bild_hoch, schliesse_ab, sende
from tabellendaten import grund, listeneintrag, verkauf

B = daten.kennung("foto")
E1, E2 = daten.kennung("e1"), daten.kennung("e2")


def listen(api):
    return api.get("/v1/verkauf/listen").json()["listen"]


def in_listen(api):
    return [e["exemplar"] for liste in listen(api) for e in liste["eintraege"]]


def vorschlaege(api, weg=""):
    return api.get("/v1/verkauf/vorschlaege" + weg).json()


def vorgeschlagen(api):
    return [e["exemplar"] for e in vorschlaege(api)["eintraege"] if e["weg"]]


@pytest.fixture
def zwei(welt):
    """e1 und e2 sind frei; e1 ist auf dem Foto B zu sehen."""
    welt.tabellen.schreibe("probe-a", "verkauf", verkauf("e1", bilder=[B]),
                           verkauf("e2", position=2))
    welt.tabellen.schreibe("probe-a", "isbn_listen",
                           listeneintrag("e1"), listeneintrag("e2", platz=2))
    return welt.api()


def test_listen(welt, zwei):
    welt.tabellen.schreibe("probe-a", "isbn_listen",
                           listeneintrag("e2", liste=2, weg="antiquariat", paket="P1", boden=None))
    antwort = zwei.get("/v1/verkauf/listen").json()
    assert antwort["stand"] == "2030-01-01T11:00:00Z"
    assert [(x["liste"], x["weg"], len(x["eintraege"])) for x in antwort["listen"]] == [
        (1, "verkaufen", 2), (2, "antiquariat", 1)]
    assert antwort["listen"][1]["eintraege"][0] == {
        "isbn": "9783000000010", "exemplar": E2, "titel": "Erfundener Titel e2", "paket": "P1",
        "standort": {"raum": None, "kasten": "K01", "boden": None, "reihe": 1, "position": 1},
    }


@pytest.mark.parametrize("zeilen", [
    [verkauf("e1", zurueckgehalten=True, weg="verkaufen", paket="P1"), verkauf("e2")],
    [verkauf("e2")],  # nicht (mehr) in verkauf
], ids=["gesperrt", "fehlt"])
def test_gesperrtes_und_unbekanntes_fehlt_in_listen(welt, zwei, zeilen):
    welt.tabellen.ersetze("probe-a", "verkauf", *zeilen)
    assert in_listen(zwei) == [E2]
    assert vorgeschlagen(zwei) == [E2]


def test_leere_liste_entfaellt(welt, zwei):
    welt.tabellen.ersetze("probe-a", "verkauf", verkauf("e1", zurueckgehalten=True),
                          verkauf("e2", zurueckgehalten=True))
    assert listen(zwei) == []


def test_gesperrtes_hat_keinen_weg(welt, zwei):
    welt.tabellen.ersetze("probe-a", "verkauf",
                          verkauf("e1", zurueckgehalten=True, weg="spenden"))
    [eintrag] = vorschlaege(zwei)["eintraege"]
    assert eintrag["zurueckgehalten"] is True and eintrag["weg"] is None


def ereignis(art, **werte):
    return daten.ereignis(art, exemplar=E1, **werte)


HAELT_ZURUECK = [
    ereignis("vorgemerkt", art_des_werts="selten", grund=None),
    daten.ereignis("vorgemerkt", bild=B, art_des_werts="selten", grund=None),
    daten.ereignis("vorgemerkt", bild=B, punkt={"x": 0, "y": 0}, art_des_werts="selten",
                   grund="x"),
    ereignis("entscheidung_besonders", entscheidung="behalten"),
    ereignis("entscheidung_besonders", entscheidung="antiquariat"),
    ereignis("status_geaendert", status="spenden"),
    ereignis("status_geaendert", status="entnommen"),
    ereignis("ankauf_gemeldet", angenommen=False),
]
LAESST_DRIN = [
    ereignis("entscheidung_besonders", entscheidung="doch_verkaufen", arten=["selten"]),
    ereignis("status_geaendert", status="verkaufen"),
    ereignis("angabe_korrigiert", feld="titel", wert="x"),
    ereignis("standort_geaendert", standort={"kasten": "K02"}),
    ereignis("paket_zugeordnet", paket="P1"),
]


@pytest.mark.parametrize("e", HAELT_ZURUECK)
def test_noch_nicht_verarbeitet_haelt_zurueck(welt, zwei, e):
    assert sende(zwei, e) == [("angenommen", None)]
    assert in_listen(zwei) == [E2]
    assert [v["exemplar"] for v in vorschlaege(zwei)["eintraege"]] == [E2]
    welt.tabellen.schreibe("probe-a", "verarbeitet", {"ereignis": e["kennung"]})
    assert in_listen(zwei) == [E1, E2]  # danach gilt, was in den Tabellen steht


@pytest.mark.parametrize("e", LAESST_DRIN)
def test_andere_ereignisse_halten_nicht_zurueck(zwei, e):
    assert sende(zwei, e) == [("angenommen", None)]
    assert in_listen(zwei) == [E1, E2]
    assert vorgeschlagen(zwei) == [E1, E2]


@pytest.mark.parametrize("wert", ["9783000000027", None], ids=["neu", "geleert"])
def test_offene_isbn_korrektur_nimmt_nur_aus_den_isbn_listen(welt, zwei, wert):
    e = ereignis("angabe_korrigiert", feld="isbn", wert=wert)
    assert sende(zwei, e) == [("angenommen", None)]
    assert in_listen(zwei) == [E2]
    assert vorgeschlagen(zwei) == [E1, E2]
    welt.tabellen.schreibe("probe-a", "verarbeitet", {"ereignis": e["kennung"]})
    assert in_listen(zwei) == [E1, E2]


# --- während und nach einem abgebrochenen Lauf ---

def lauf(welt, ereignis):
    """Die Schreibschritte eines Laufs, der e1 sperrt, in der Reihenfolge des Vertrags."""
    t = welt.tabellen
    schritte = [
        lambda: t.ersetze("probe-a", "verkauf",
                          verkauf("e1", zurueckgehalten=True, weg=None,
                                  status="zurueckgehalten", bilder=[B]),
                          verkauf("e2", position=2)),
        lambda: t.ersetze("probe-a", "isbn_listen", listeneintrag("e2")),
        lambda: t.leere("probe-a", "pakete"),
        lambda: t.schreibe("probe-a", "besondere", grund("e1")),
    ]
    if ereignis:
        schritte.append(
            lambda: t.schreibe("probe-a", "verarbeitet", {"ereignis": ereignis["kennung"]}))
    return schritte


@pytest.mark.parametrize("e", [None, HAELT_ZURUECK[0]], ids=["Regel", "von Hand"])
@pytest.mark.parametrize("abbruch", range(1, 6))
def test_abgebrochener_lauf_zeigt_nie_das_gesperrte(welt, zwei, e, abbruch):
    if e:
        sende(zwei, e)
    for schritt in lauf(welt, e)[:abbruch]:
        schritt()
    assert E1 not in in_listen(zwei)
    assert E1 not in vorgeschlagen(zwei)


@pytest.mark.parametrize("e", [None, HAELT_ZURUECK[0]], ids=["Regel", "von Hand"])
# listen fragt dreimal, vorschlaege zweimal: je ein Fall vor jeder Abfrage
@pytest.mark.parametrize("weg, vor_abfrage", [
    ("listen", 0), ("listen", 1), ("listen", 2), ("vorschlaege", 0), ("vorschlaege", 1)])
def test_lauf_zwischen_zwei_abfragen(welt, zwei, e, weg, vor_abfrage):
    """Der ganze Lauf schiebt sich vor eine Abfrage des Servers, bis hin zur letzten."""
    if e:
        sende(zwei, e)
    abfragen = []

    def dazwischen(tabelle):
        if len(abfragen) == vor_abfrage:
            for schritt in lauf(welt, e):
                schritt()
        abfragen.append(tabelle)

    welt.tabellen.vor_jedem_lesen = dazwischen
    antwort = zwei.get(f"/v1/verkauf/{weg}").json()
    if weg == "listen":
        gezeigt = [x["exemplar"] for liste in antwort["listen"] for x in liste["eintraege"]]
    else:
        gezeigt = [x["exemplar"] for x in antwort["eintraege"] if x["weg"]]
    assert len(abfragen) > vor_abfrage, "der Lauf kam nicht dazwischen"
    # Er ist in `verkauf` zu sehen, denn das kommt zuletzt
    assert E1 not in gezeigt


def nachfoto(welt, exemplar, abschliessen=True):
    api = welt.api()
    angelegt = api.post("/v1/captures", json=daten.aufnahme("nachfoto", art="buch", exemplar=exemplar))
    assert angelegt.status_code == 201, angelegt.text
    assert lege_bild_hoch(api, aufnahme="nachfoto").status_code == 201
    if abschliessen:
        assert schliesse_ab(api, aufnahme="nachfoto").status_code == 200
    return daten.kennung("nachfoto")


def test_ein_unverarbeitetes_nachfoto_haelt_sein_buch_zurueck(welt, zwei):
    """G5: Auf ihm kann stehen, was das Buch besonders macht."""
    aufnahme = nachfoto(welt, E1)
    assert in_listen(zwei) == [E2] == [e["exemplar"] for e in vorschlaege(zwei)["eintraege"]]
    # Verarbeitet, auch wenn es endgültig gescheitert ist: Dann gilt, was in den Tabellen steht
    welt.tabellen.schreibe("probe-a", "verarbeitet", {"ereignis": aufnahme})
    assert in_listen(zwei) == [E1, E2] == vorgeschlagen(zwei)


def test_ein_nachfoto_ohne_abschluss_haelt_nichts_zurueck(welt, zwei):
    """Die App schließt es vielleicht nie ab; verarbeitet wird erst danach."""
    nachfoto(welt, E1, abschliessen=False)
    assert in_listen(zwei) == [E1, E2]


def test_ein_nachfoto_ohne_abschlussdatei_haelt_nichts_zurueck(welt, zwei, monkeypatch):
    """Die Pipeline sieht es nie: Kommt die App nicht wieder, bliebe das Buch für immer verschwunden."""
    def kein_platz(*a, **k):
        raise OSError("Platte voll")

    nachfoto(welt, E1, abschliessen=False)
    monkeypatch.setattr(welt.ablage, "schreibe_abschluss", kein_platz)
    assert schliesse_ab(welt.api(), aufnahme="nachfoto").status_code >= 500
    assert in_listen(zwei) == [E1, E2]


def test_lesereihenfolge(welt, zwei):
    listen(zwei)
    assert welt.tabellen.gelesen == ["verarbeitet", "isbn_listen", "verkauf"]
    welt.tabellen.gelesen.clear()
    vorschlaege(zwei)
    assert welt.tabellen.gelesen == ["verarbeitet", "verkauf"]


@pytest.mark.parametrize("weg", ["listen", "vorschlaege", "besondere", "kennzahlen"])
def test_stand_wird_vor_den_tabellen_gelesen(welt, zwei, weg):
    """Sonst stünde ein neuerer Stand über älteren Zeilen."""
    welt.tabellen.vor_jedem_lesen = lambda _: welt.stand(stand="2030-01-01T11:30:00Z")
    assert zwei.get(f"/v1/verkauf/{weg}").json()["stand"] == "2030-01-01T11:00:00Z"


def test_nie_gelaufen(welt, zwei):
    welt.stand(stand=None)
    welt.tabellen.gelesen.clear()
    assert zwei.get("/v1/verkauf/listen").json() == {"stand": None, "listen": []}
    assert vorschlaege(zwei) == {"stand": None, "eintraege": [], "weiter": None}
    assert zwei.get("/v1/verkauf/besondere").json() == {"stand": None, "buecher": []}
    kennzahlen = zwei.get("/v1/verkauf/kennzahlen").json()
    assert kennzahlen["offene_pruefungen"] == 0 and kennzahlen["je_schritt"] == []
    assert welt.tabellen.gelesen == []


def test_vorschlaege_sortiert_und_seitenweise(welt):
    orte = [("a", "K02", "B1", 1, 1), ("b", "K01", "B2", 1, 1), ("c", "K01", None, None, None),
            ("d", "K01", "B1", 2, 1), ("e", "K01", "B1", 1, 2), ("f", "K01", "B1", 1, 1),
            ("g", "K01", "B1", 1, None), ("h", "K01", "B1", 1, 1)]
    welt.tabellen.schreibe("probe-a", "verkauf", *[
        verkauf(n, kasten=k, boden=b, reihe=r, position=p) for n, k, b, r, p in orte])
    api = welt.api()
    namen = ["c", "g", *sorted("fh", key=daten.kennung), "e", "d", "b", "a"]
    erwartet = [daten.kennung(n) for n in namen]
    assert [v["exemplar"] for v in vorschlaege(api)["eintraege"]] == erwartet

    gesehen, weg = [], "?limit=3"
    for _ in range(5):
        seite = vorschlaege(api, weg)
        gesehen += [v["exemplar"] for v in seite["eintraege"]]
        if seite["weiter"] is None:
            break
        weg = f"?limit=3&ab={seite['weiter']}"
    assert gesehen == erwartet
    assert vorschlaege(api, "?limit=8")["weiter"] is None


def test_vorschlag_vollstaendig(zwei):
    erster = vorschlaege(zwei)["eintraege"][0]
    assert erster == {
        "exemplar": E1, "titel": "Erfundener Titel e1", "autoren": ["Autorin Erfunden"],
        "standort": {"raum": None, "kasten": "K01", "boden": "B1", "reihe": 1, "position": 1},
        "ruecken_bild": None, "weg": "verkaufen", "hinweis": None, "begruendung": "Regel 1",
        "zurueckgehalten": False, "isbn": "9783000000010", "isbn_aus_scan": True,
        "status": "verkaufen",
    }


@pytest.mark.parametrize("weg", [
    "?ab=", "?ab=%21", "?ab=abc", "?ab=" + "A" * 201, "?ab=bnVsbA", "?ab=W10", "?limit=0",
    "?limit=501", "?limit=x", "?limit=-1", "?limit=1.5",
])
def test_ungueltige_abfragewerte(zwei, weg):
    antwort = zwei.get("/v1/verkauf/vorschlaege" + weg)
    assert antwort.status_code == 422 and antwort.json()["fehler"]["code"] == "anfrage_ungueltig"


def test_besondere(welt):
    welt.tabellen.schreibe(
        "probe-a", "besondere",
        grund("zwei", kasten="K02"),
        grund("zwei", quelle="hand", art="persoenlich", kasten="K02", grund=None, beleg=None,
              sicherheit=None, entscheidung="behalten", entschieden="2030-01-01T10:00:00Z",
              notiz="bleibt"),
        grund("eins", entscheidung="doch_verkaufen", entschieden="2030-01-01T10:00:00Z"),
        grund("eins", art="geld", entscheidung="doch_verkaufen",
              entschieden="2030-01-01T10:00:00Z"),
    )
    buecher = welt.api().get("/v1/verkauf/besondere").json()["buecher"]
    assert [b["exemplar"] for b in buecher] == [daten.kennung("eins"), daten.kennung("zwei")]
    eins, zwei = buecher
    assert eins["entscheidung"] == "doch_verkaufen" and len(eins["gruende"]) == 2
    assert eins["entschieden"] == "2030-01-01T10:00:00Z"
    # solange ein Grund unentschieden ist, ist es das Buch
    assert (zwei["entscheidung"], zwei["entschieden"], zwei["notiz"]) == (None, None, None)
    assert {g["quelle"] for g in zwei["gruende"]} == {"regel", "hand"}


def test_besondere_zweitexemplar_eines_ohne_angabe_vorgemerkten(welt):
    """Seine Zeile stammt aus einer Regel und nennt keine Art."""
    welt.tabellen.schreibe("probe-a", "besondere", grund("zwei", art="unbestimmt", sicherheit=1.0))
    [buch] = welt.api().get("/v1/verkauf/besondere").json()["buecher"]
    assert [(g["quelle"], g["art_des_werts"]) for g in buch["gruende"]] == [("regel", "unbestimmt")]


@pytest.mark.parametrize("zuerst, zuletzt", [
    ("behalten", "doch_verkaufen"), ("doch_verkaufen", "behalten")])
def test_besondere_zeigt_die_juengste_entscheidung(welt, zuerst, zuletzt):
    welt.tabellen.schreibe(
        "probe-a", "besondere",
        grund("eins", entscheidung=zuletzt, entschieden="2030-01-01T11:00:00Z"),
        grund("eins", art="geld", entscheidung=zuerst, entschieden="2030-01-01T10:00:00Z"),
    )
    [buch] = welt.api().get("/v1/verkauf/besondere").json()["buecher"]
    assert (buch["entscheidung"], buch["entschieden"]) == (zuletzt, "2030-01-01T11:00:00Z")


def test_kennzahlen(welt):
    def zahl(kennzahl, gruppe, wert):
        return {"kennzahl": kennzahl, "gruppe": gruppe, "wert": wert}

    welt.tabellen.schreibe(
        "probe-a", "kennzahlen",
        zahl("uebrig_je_kasten", "K02", 3.0), zahl("uebrig_je_kasten", "K01", 5.0),
        zahl("je_schritt", "abgegeben", 1.0), zahl("je_schritt", "erfasst", 9.0),
        zahl("ankauf_gescannt", "Roman", 4.0), zahl("ankauf_angenommen", "Roman", 1.0),
        zahl("ankauf_gescannt", "Lyrik", 0.0),
        zahl("besondere", "selten", 2.0), zahl("besondere_offen", "selten", 1.0),
        zahl("offene_pruefungen", "gesamt", 7.0), zahl("ki_kosten_usd", "gesamt", 0.25),
        zahl("trefferquote", "de", 0.9), zahl("trefferquote", "ru", None),
    )
    antwort = welt.api().get("/v1/verkauf/kennzahlen").json()
    assert antwort == {
        "stand": "2030-01-01T11:00:00Z",
        "uebrig_je_kasten": [{"kasten": "K01", "anzahl": 5}, {"kasten": "K02", "anzahl": 3}],
        "je_schritt": [{"schritt": "erfasst", "anzahl": 9}, {"schritt": "abgegeben", "anzahl": 1}],
        "ankaufsquote": [
            {"gruppe": "Lyrik", "gescannt": 0, "angenommen": 0, "quote": None},
            {"gruppe": "Roman", "gescannt": 4, "angenommen": 1, "quote": 0.25},
        ],
        "besondere": [{"art_des_werts": "selten", "anzahl": 2, "offen": 1}],
        "offene_pruefungen": 7,
        "ki_kosten_usd": 0.25,
        "trefferquote": [{"sprache": "de", "quote": 0.9}, {"sprache": "ru", "quote": None}],
    }


def test_mit_zwei_nachfotos_zaehlt_erst_das_letzte_verarbeitete(welt, zwei, monkeypatch):
    monkeypatch.setattr(welt.speicher, "nachfotos", lambda s: [("n1", E1), ("n2", E1)])
    for fertig in ("n1", "n2"):
        welt.tabellen.ersetze("probe-a", "verarbeitet", {"ereignis": fertig})
        assert in_listen(zwei) == [E2], fertig
