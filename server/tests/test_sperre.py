"""Was der Server bei vorgemerkten Büchern abweist (Tabelle im Vertrag, Regel aus core/)."""
import pytest

import daten
from conftest import sende
from tabellendaten import grund, verkauf

E = daten.kennung("e1")
B = daten.kennung("foto")
FRUEHER, SPAETER, NOCH_SPAETER = (f"2030-01-01T10:0{i}:00Z" for i in (0, 1, 2))


def paket():
    return daten.ereignis("paket_zugeordnet", exemplar=E, paket="P1")


def status(wert):
    return daten.ereignis("status_geaendert", exemplar=E, status=wert)


def entscheidung(wert, zeitpunkt=SPAETER, **mehr):
    return daten.ereignis("entscheidung_besonders", zeitpunkt=zeitpunkt, exemplar=E,
                          entscheidung=wert, **mehr)


def vorgemerkt(zeitpunkt=FRUEHER, art="selten", **ziel):
    return daten.ereignis("vorgemerkt", zeitpunkt=zeitpunkt, art_des_werts=art, grund=None,
                          **(ziel or {"exemplar": E}))


VERKAUF = [paket(), status("verkaufen"),
           daten.ereignis("ankauf_gemeldet", exemplar=E, angenommen=True)]
WEGGABE = [status("spenden"), status("antiquariat"), status("abgegeben")]
IMMER = [status("entnommen"), status("zurueckgehalten"),
         daten.ereignis("paket_zugeordnet", exemplar=E, paket=None)]
NEIN, JA = ("abgelehnt", "vorgemerkt"), ("angenommen", None)


@pytest.fixture
def gesperrt(welt):
    """Ein Buch, das eine Regel vorgemerkt hat."""
    welt.tabellen.schreibe("probe-a", "verkauf", verkauf(zurueckgehalten=True, bilder=[B]))
    welt.tabellen.schreibe("probe-a", "besondere", grund())
    return welt.api()


@pytest.mark.parametrize("ereignis", VERKAUF + WEGGABE)
def test_unentschieden(gesperrt, ereignis):
    assert sende(gesperrt, ereignis) == [NEIN]


@pytest.mark.parametrize("ereignis", IMMER)
def test_immer_erlaubt(gesperrt, ereignis):
    assert sende(gesperrt, ereignis) == [JA]


@pytest.mark.parametrize("ereignis, ergebnis",
                         [(e, NEIN) for e in VERKAUF] + [(e, JA) for e in WEGGABE])
def test_entschieden_behalten(gesperrt, ereignis, ergebnis):
    assert sende(gesperrt, entscheidung("behalten")) == [JA]
    assert sende(gesperrt, ereignis) == [ergebnis]


@pytest.mark.parametrize("ereignis", VERKAUF + WEGGABE)
def test_doch_verkaufen_gilt_sofort(gesperrt, ereignis):
    assert sende(gesperrt, entscheidung("doch_verkaufen", arten=["selten"])) == [JA]
    assert sende(gesperrt, ereignis) == [JA]


def test_verarbeitete_entscheidung_zaehlt_weiter(welt, gesperrt):
    """`besondere` allein genügt nicht: Die Entscheidung kommt aus den angenommenen Ereignissen."""
    urteil = entscheidung("doch_verkaufen", arten=["selten"])
    assert sende(gesperrt, urteil) == [JA]
    # Verarbeitet heißt: `verkauf` berücksichtigt es schon
    welt.tabellen.ersetze("probe-a", "verkauf", verkauf(zurueckgehalten=False, bilder=[B]))
    welt.tabellen.schreibe("probe-a", "verarbeitet", {"ereignis": urteil["kennung"]})
    assert sende(gesperrt, paket()) == [JA]


def test_doch_verkaufen_im_selben_stapel(gesperrt):
    assert sende(gesperrt, entscheidung("doch_verkaufen", arten=["selten"]), paket()) == [JA, JA]


def test_doch_verkaufen_deckt_nur_die_genannten_arten(gesperrt):
    sende(gesperrt, entscheidung("doch_verkaufen", arten=["bibliophil"]))
    assert sende(gesperrt, paket()) == [NEIN]


def test_juengere_vormerkung_sperrt_wieder(gesperrt):
    sende(gesperrt, entscheidung("doch_verkaufen", arten=["selten"]))
    assert sende(gesperrt, vorgemerkt(NOCH_SPAETER)) == [JA]
    assert sende(gesperrt, paket()) == [NEIN]


@pytest.mark.parametrize("ziel", [
    {"exemplar": E}, {"bild": B}, {"bild": B, "punkt": {"x": 0.5, "y": 0.5}},
], ids=["exemplar", "bild", "punkt"])
def test_noch_nicht_verarbeitete_vormerkung_sperrt(welt, ziel):
    welt.tabellen.schreibe("probe-a", "verkauf", verkauf(bilder=[B]))
    api = welt.api()
    assert sende(api, vorgemerkt(**ziel)) == [JA]
    assert sende(api, paket()) == [NEIN]


def test_vormerkung_auch_ohne_stand_der_pipeline(welt):
    (welt.ordner() / "stand.json").unlink()
    api = welt.api()
    assert sende(api, vorgemerkt(), paket()) == [JA, NEIN]
    assert welt.tabellen.gelesen == []


def test_freies_buch(welt):
    welt.tabellen.schreibe("probe-a", "verkauf", verkauf())
    for ereignis in VERKAUF:
        assert sende(welt.api(), ereignis) == [JA]


def test_unbekanntes_exemplar(api):
    assert sende(api, paket()) == [JA]


def test_tabellen_nicht_erreichbar_heisst_spaeter(welt, gesperrt, monkeypatch):
    def weg(*a, **k):
        raise ConnectionError("Spark ist weg")

    monkeypatch.setattr(welt.tabellen, "lies", weg)
    antwort = gesperrt.post("/v1/events", json={"ereignisse": [paket()]})
    assert antwort.status_code == 503
    assert welt.speicher.ereignisse("probe-a", ["paket_zugeordnet"]) == []


def test_lesereihenfolge(welt, gesperrt):
    sende(gesperrt, paket())
    gelesen = welt.tabellen.gelesen
    assert gelesen.index("verarbeitet") < gelesen.index("besondere") < gelesen.index("verkauf")


def test_je_stapel_wird_nur_einmal_gelesen(welt, gesperrt):
    """Ein nachgereichter Stapel darf nicht je Ereignis die Tabellen abfragen."""
    andere = daten.ereignis("paket_zugeordnet", exemplar=daten.kennung("e2"), paket="P1")
    assert sende(gesperrt, paket(), status("spenden"), andere) == [NEIN, NEIN, JA]
    assert welt.tabellen.gelesen == ["verarbeitet", "besondere", "verkauf"]


@pytest.fixture
def frei(welt):
    """Ein Buch, zu dem noch nichts in `besondere` steht."""
    welt.tabellen.schreibe("probe-a", "verkauf", verkauf(bilder=[B]))
    return welt.api()


def test_offene_vormerkung_dann_juengeres_doch_verkaufen(frei):
    assert sende(frei, vorgemerkt(FRUEHER)) == [JA]
    assert sende(frei, paket()) == [NEIN]
    assert sende(frei, entscheidung("doch_verkaufen", SPAETER, arten=["selten"])) == [JA]
    assert sende(frei, paket()) == [JA]


def test_aelteres_doch_verkaufen_deckt_die_juengere_vormerkung_nicht(frei):
    assert sende(frei, entscheidung("doch_verkaufen", SPAETER, arten=["selten"])) == [JA]
    assert sende(frei, vorgemerkt(NOCH_SPAETER)) == [JA]
    assert sende(frei, paket()) == [NEIN]


def test_was_verkauf_ohne_grund_zurueckhaelt_wird_abgelehnt(welt):
    """Gesperrt nur laut Pipeline („Umgestellt oder doppelt“, Regeln 8 und 9)."""
    welt.tabellen.schreibe("probe-a", "verkauf", verkauf(zurueckgehalten=True, bilder=[B]))
    api = welt.api()
    for ereignis in VERKAUF + WEGGABE:
        assert sende(api, ereignis) == [NEIN], ereignis["art"]
    assert sende(api, status("entnommen")) == [JA]
