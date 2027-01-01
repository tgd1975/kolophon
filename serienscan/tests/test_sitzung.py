"""Vom Lesen bis zum Ereignis: Kasten wählen, Buch für Buch, am Schluss die Zweifel."""
import itertools
from datetime import UTC, datetime, timedelta

import pytest

import nachgestellt
from nachgestellt import ANDERE, DRITTE, ISBN, ausgabe, exemplar, kennung, meldung
from kolophon_serienscan.server import Server
from kolophon_serienscan.sitzung import Sitzung, SitzungsFehler
from kolophon_serienscan.warteschlange import Warteschlange

GARTEN = {"titel": "Der Garten der Zahlen", "autoren": ["Vera Muster"], "sprache": "de"}


def kasten():
    """1: ISBN steht fest. 2: zwei mögliche Ausgaben. 3: nur gelesener Titel. 4: anderer Kasten."""
    a = ausgabe(1, ISBN, "Das erste Buch")
    b1, b2 = ausgabe(2, ANDERE, "Das zweite Buch"), ausgabe(3, None, "Das zweite Buch")
    e1 = exemplar(1, ausgabe=a, titel="Das erste Buch", autor="Otto Beispiel", position=1)
    e2 = exemplar(2, titel="Das zweite Buch", autor="Otto Beispiel", position=2)
    e3 = exemplar(3, titel="Garten der Zahlen", autor="Muster, Vera", position=3)
    e4 = exemplar(4, kasten="K02", titel="Fern", position=1)
    return nachgestellt.Server(
        [e1, e2, e3, e4], [a], [meldung(e2, vorschlaege=[b1, b2])])


class Welt:
    def __init__(self, ordner, fern, katalog=None):
        self.ordner, self.fern, self.spaeter = ordner, fern, []
        self.gefragt = []
        self.katalog = katalog or {}
        takt, nummern = itertools.count(), itertools.count(1)
        self.sitzung = Sitzung(
            Server("http://127.0.0.1:8000", nachgestellt.SCHLUESSEL, fern.sende),
            Warteschlange(ordner),
            nachschlagen=self._frage,
            hintergrund=self.spaeter.append,
            uhr=lambda: datetime(2027, 1, 1, 10, tzinfo=UTC) + timedelta(seconds=next(takt)),
            neue_kennung=lambda: kennung(7000 + next(nummern) + 100 * len(list(ordner.rglob("*.json")))),
        )

    def _frage(self, isbn):
        self.gefragt.append(isbn)
        return self.katalog.get(isbn, [])

    def start(self, code="K01"):
        self.sitzung.verbinde()
        self.sitzung.waehle(code, None)
        return self

    def lies(self, isbn):
        self.sitzung.lies(isbn)
        return self.sitzung.ansicht()["meldungen"][-1]

    def nachschlagen_fertig(self):
        while self.spaeter:
            self.spaeter.pop(0)()

    def sende(self):
        self.sitzung.sende()
        return list(self.fern.ereignisse.values())

    @property
    def zweifel(self):
        return self.sitzung.ansicht()["zweifel"]


@pytest.fixture
def welt(tmp_path):
    return Welt(tmp_path / "daten", kasten()).start()


def daten(ereignisse):
    return [(e["art"], e["daten"]) for e in ereignisse]


def test_die_kaesten_stehen_zur_wahl(tmp_path):
    welt = Welt(tmp_path, kasten())
    welt.sitzung.verbinde()
    ansicht = welt.sitzung.ansicht()
    assert [(k["kasten"], k["buecher"], k["ohne_scan"]) for k in ansicht["kaesten"]] == [
        ("K01", 3, 3), ("K02", 1, 1)]
    assert (ansicht["phase"], ansicht["sammlung"]["name"]) == ("wahl", "Probe")


def test_eindeutig_ergibt_sofort_ein_ereignis(welt):
    m = welt.lies(ISBN)
    assert (m["ton"], m["titel"], m["bild"]) == ("ok", "Das erste Buch", nachgestellt.BILD)
    assert daten(welt.sende()) == [("isbn_gescannt", {"isbn": ISBN, "exemplar": kennung(1)})]
    ereignis = welt.sende()[0]
    assert (ereignis["sammlung"], ereignis["zeitpunkt"][-1]) == ("probe", "Z")
    assert len(ereignis["geraet"]) == 36


def test_ueber_die_moeglichen_ausgaben(welt):
    assert welt.lies(ANDERE)["ton"] == "ok"
    assert welt.sende()[0]["daten"]["exemplar"] == kennung(2)
    assert welt.gefragt == []  # der Katalog wird nur gefragt, wenn keine ISBN passt


def test_ueber_titel_und_autor_aus_dem_katalog_im_hintergrund(tmp_path):
    welt = Welt(tmp_path, kasten(), {DRITTE: [GARTEN]}).start()
    m = welt.lies(DRITTE)
    assert m["ton"] is None and welt.gefragt == []  # hält den nächsten Scan nicht auf
    assert welt.lies(ISBN)["ton"] == "ok"
    welt.nachschlagen_fertig()
    assert welt.sitzung.ansicht()["meldungen"][-1]["ton"] == "ok"
    assert welt.zweifel == []
    assert {e["daten"]["exemplar"] for e in welt.sende()} == {kennung(1), kennung(3)}


def test_ohne_katalogantwort_bleibt_ein_zweifel(welt):
    welt.lies(DRITTE)
    welt.nachschlagen_fertig()
    assert welt.sitzung.ansicht()["meldungen"][-1]["ton"] == "zweifel"
    assert [z["isbn"] for z in welt.zweifel] == [DRITTE]
    assert welt.sende() == []


def test_zweimal_dasselbe_buch_aendert_nichts(welt):
    welt.lies(ISBN)
    assert welt.lies(ISBN)["ton"] == "schon"
    assert len(welt.sende()) == 1
    assert welt.lies(ISBN)["ton"] == "schon"  # auch wenn der Server es noch nicht verarbeitet hat
    assert len(welt.sende()) == 1 and welt.zweifel == []


def test_zweimal_derselbe_zweifel_steht_einmal_da(welt):
    welt.lies(DRITTE)
    assert welt.lies(DRITTE)["ton"] == "schon"
    assert len(welt.zweifel) == 1


def test_ein_zweites_passendes_buch_ist_eine_frage_am_schluss(tmp_path):
    a = ausgabe(1, ISBN, "Doppelt")
    fern = nachgestellt.Server(
        [exemplar(1, ausgabe=a, gescannt=ISBN), exemplar(2, ausgabe=a, position=2)], [a])
    welt = Welt(tmp_path, fern).start()
    assert welt.lies(ISBN)["ton"] == "schon"
    assert welt.lies(ISBN)["ton"] == "schon"
    assert welt.sende() == []
    (zweifel,) = welt.zweifel
    assert (zweifel["grund"], [b["exemplar"] for b in zweifel["kandidaten"]]) == ("zweites", [kennung(2)])


def test_klaeren_mit_dem_richtigen_ruecken(welt):
    welt.lies(DRITTE)
    (zweifel,) = welt.zweifel
    assert [b["exemplar"] for b in zweifel["weitere"]] == [kennung(1), kennung(2), kennung(3)]
    welt.sitzung.klaere(zweifel["kennung"], "exemplar", kennung(3))
    assert welt.zweifel == []
    assert daten(welt.sende()) == [("isbn_gescannt", {"isbn": DRITTE, "exemplar": kennung(3)})]


def test_klaeren_als_neues_buch_nennt_den_standort(welt):
    welt.lies(DRITTE)
    welt.sitzung.klaere(welt.zweifel[0]["kennung"], "neu")
    assert daten(welt.sende()) == [("isbn_gescannt", {"isbn": DRITTE, "standort": {"kasten": "K01"}})]
    assert welt.lies(DRITTE)["ton"] == "schon"  # kein zweites neues Buch


def test_verwerfen_sendet_nichts(welt):
    welt.lies(DRITTE)
    welt.sitzung.klaere(welt.zweifel[0]["kennung"], "verwerfen")
    assert welt.zweifel == [] and welt.sende() == []


def test_ein_schon_gescanntes_buch_laesst_sich_nicht_waehlen(welt):
    welt.lies(ISBN)
    welt.lies(DRITTE)
    with pytest.raises(SitzungsFehler):
        welt.sitzung.klaere(welt.zweifel[0]["kennung"], "exemplar", kennung(1))
    with pytest.raises(SitzungsFehler):
        welt.sitzung.klaere(welt.zweifel[0]["kennung"], "exemplar", kennung(4))  # anderer Kasten


def test_am_schluss_die_buecher_ohne_scan_mit_ruecken_und_platz(welt):
    welt.lies(ISBN)
    welt.sitzung.fertig()
    ansicht = welt.sitzung.ansicht()
    assert ansicht["phase"] == "abschluss"
    assert [(b["exemplar"], b["boden"], b["position"], b["bild"]) for b in ansicht["ohne_scan"]] == [
        (kennung(2), "B1", 2, nachgestellt.BILD), (kennung(3), "B1", 3, nachgestellt.BILD)]
    assert (ansicht["zaehler"]["gescannt"], ansicht["zaehler"]["buecher"]) == (1, 3)


def test_ohne_lesbare_isbn_die_ausgabe_waehlen(welt):
    welt.sitzung.fertig()
    buch = next(b for b in welt.sitzung.ansicht()["ohne_scan"] if b["exemplar"] == kennung(2))
    wahl = buch["vorschlaege"][1]["ausgabe"]
    welt.sitzung.waehle_ausgabe(kennung(2), wahl)
    assert daten(welt.sende()) == [("ausgabe_bestaetigt", {"exemplar": kennung(2), "ausgabe": wahl})]
    buch = next(b for b in welt.sitzung.ansicht()["ohne_scan"] if b["exemplar"] == kennung(2))
    assert buch["gewaehlt"] == wahl and buch["vorschlaege"] == []  # gescannt ist es trotzdem nicht
    with pytest.raises(SitzungsFehler):
        welt.sitzung.waehle_ausgabe(kennung(3), wahl)


def test_ein_neustart_verliert_nichts_und_macht_dort_weiter(tmp_path):
    fern = kasten()
    erster = Welt(tmp_path, fern).start()
    erster.lies(ISBN)
    erster.lies(DRITTE)
    fern.weg = True
    erster.sende()
    assert erster.sitzung.ansicht()["zaehler"]["wartend"] == 1
    assert "nicht erreichbar" in erster.sitzung.ansicht()["server_hinweis"]

    fern.weg = False
    zweiter = Welt(tmp_path, fern).start()
    assert zweiter.lies(ISBN)["ton"] == "schon"
    assert [z["isbn"] for z in zweiter.zweifel] == [DRITTE]
    assert daten(zweiter.sende()) == [("isbn_gescannt", {"isbn": ISBN, "exemplar": kennung(1)})]
    assert zweiter.sitzung.ansicht()["zaehler"]["wartend"] == 0
    assert zweiter.sitzung.ansicht()["server_hinweis"] is None

    # Auch nach dem Senden, bevor die Pipeline gelaufen ist, weiß ein neuer Lauf davon
    dritter = Welt(tmp_path, fern).start()
    assert dritter.lies(ISBN)["ton"] == "schon"


def test_was_der_server_schon_zeigt_wird_vergessen(tmp_path):
    fern = kasten()
    welt = Welt(tmp_path, fern).start()
    welt.lies(ISBN)
    welt.sende()
    fern.exemplare[0]["isbn_gescannt"] = ISBN
    welt.sitzung.verbinde()
    assert Warteschlange(tmp_path).gesendet() == []


@pytest.mark.parametrize("grund,bleibt", [
    ("schema", False), ("vorgemerkt", False), ("zweck_falsch", False), ("isbn_ungueltig", False),
    ("inhalt_abweichend", False), ("zeit_falsch", True), ("geraet_falsch", True),
    ("sammlung_falsch", True)])
def test_ablehnung_wie_im_vertrag(welt, grund, bleibt):
    welt.lies(ISBN)
    welt.fern.ablehnen = grund
    welt.sende()
    ansicht = welt.sitzung.ansicht()
    assert ansicht["zaehler"]["wartend"] == int(bleibt)
    assert len(ansicht["abgelehnt"]) == int(not bleibt)
    if bleibt:
        assert ansicht["server_hinweis"]
        welt.fern.ablehnen = None
        assert len(welt.sende()) == 1


def test_eine_andere_sammlung_bekommt_nichts(tmp_path):
    fern = kasten()
    welt = Welt(tmp_path, fern).start()
    welt.lies(ISBN)
    fern.weg = True
    welt.sende()
    anderer = kasten()
    anderer.sammlung = "andere"
    zweiter = Welt(tmp_path, anderer).start()
    assert zweiter.sende() == []
    assert zweiter.lies(ISBN)["ton"] == "ok"


def test_ohne_server_steht_die_ursache_da(tmp_path):
    fern = kasten()
    fern.weg = True
    welt = Welt(tmp_path, fern)
    welt.sitzung.verbinde()
    ansicht = welt.sitzung.ansicht()
    assert ansicht["kaesten"] == [] and "nicht erreichbar" in ansicht["server_hinweis"]


def test_abgegebene_buecher_zaehlen_nicht(tmp_path):
    fern = nachgestellt.Server([exemplar(1), exemplar(2, status="abgegeben")])
    welt = Welt(tmp_path, fern).start()
    assert welt.sitzung.ansicht()["zaehler"]["buecher"] == 1
