"""Vom Lesen bis zum Ereignis: Kasten wählen, Buch für Buch, am Schluss die Zweifel."""
import itertools
from datetime import UTC, datetime, timedelta

import pytest

import nachgestellt
from nachgestellt import ANDERE, DRITTE, ISBN, ausgabe, exemplar, kennung, meldung
from kolophon_serienscan import abgleich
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
    assert buch["gewaehlt"] == wahl and buch["bestaetigt"]  # gescannt ist es trotzdem nicht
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


# Merken und Vergessen (contracts/README.md, „Stand“)

SPAETER = "2027-01-01T10:01:00Z"  # ein Lauf, der nach der Annahme begonnen hat


def gesendet(welt):
    return Warteschlange(welt.ordner).gesendet()


def lauf(welt, stand=SPAETER):
    welt.fern.stand = stand
    assert welt.sitzung.verbinde()


def zaehler(welt):
    z = welt.sitzung.ansicht()["zaehler"]
    return z["gescannt"], z["buecher"]


def test_angenommenes_gilt_bis_der_stand_juenger_ist_als_die_annahme(welt):
    welt.lies(ISBN)
    welt.sende()
    welt.fern.exemplare[0]["isbn_gescannt"] = ISBN  # schon sichtbar, aber der Stand ist noch alt
    lauf(welt, nachgestellt.ZEIT)
    assert len(gesendet(welt)) == 1
    welt.fern.stand = None  # nie gelaufen
    welt.sitzung.verbinde()
    assert len(gesendet(welt)) == 1
    lauf(welt)
    assert gesendet(welt) == []


def test_am_handy_geleert_laesst_sich_das_buch_wieder_scannen(welt):
    welt.lies(ISBN)
    welt.sende()
    lauf(welt)  # verarbeitet und am Handy wieder geleert, bevor neu geladen wird
    assert gesendet(welt) == []
    assert welt.lies(ISBN)["ton"] == "ok"
    assert len(welt.sende()) == 2


def test_am_handy_geaendert_gilt_der_server(welt):
    welt.lies(ISBN)
    welt.sende()
    welt.fern.exemplare[0]["isbn_gescannt"] = DRITTE
    lauf(welt)
    assert gesendet(welt) == []
    assert welt.lies(ISBN)["ton"] == "zweifel"


def test_eine_gewaehlte_ausgabe_weicht_der_spaeteren_korrektur(welt):
    welt.sitzung.fertig()
    buch = next(b for b in welt.sitzung.ansicht()["ohne_scan"] if b["exemplar"] == kennung(2))
    welt.sitzung.waehle_ausgabe(kennung(2), buch["vorschlaege"][0]["ausgabe"])
    welt.sende()
    welt.fern.exemplare[1].update(ausgabe=kennung(1001), bestaetigt=True)  # anders korrigiert
    lauf(welt)
    assert gesendet(welt) == []
    buch = next(b for b in welt.sitzung.ansicht()["ohne_scan"] if b["exemplar"] == kennung(2))
    assert (buch["gewaehlt"], buch["bestaetigt"]) == (None, True)


def neues_buch(tmp_path):
    welt = Welt(tmp_path, kasten()).start()
    welt.lies(DRITTE)
    welt.sitzung.klaere(welt.zweifel[0]["kennung"], "neu")
    welt.sende()
    return welt


def test_ein_neues_buch_bleibt_gemerkt_solange_der_server_es_nicht_zeigt(tmp_path):
    welt = neues_buch(tmp_path)
    lauf(welt)  # der Lauf hat den Scan offen gelassen
    welt.sitzung.zur_wahl()
    welt.sitzung.waehle("K02", None)
    welt.sitzung.zur_wahl()
    welt.sitzung.waehle("K01", None)
    assert welt.lies(DRITTE)["ton"] == "schon"
    assert zaehler(welt) == (1, 3)

    neu = Welt(tmp_path, welt.fern).start()
    welt.fern.weg = True
    neu.sitzung.verbinde()
    welt.fern.weg = False
    assert neu.lies(DRITTE)["ton"] == "schon"
    assert zaehler(neu) == (1, 3)
    assert len(neu.sende()) == 1 and neu.zweifel == []
    neu.sitzung.fertig()
    assert [w["isbn"] for w in neu.sitzung.ansicht()["wartet_am_server"]] == [DRITTE]

    welt.fern.exemplare.append(exemplar(5, gescannt=DRITTE, position=9))
    lauf(neu)
    assert gesendet(neu) == [] and neu.sitzung.ansicht()["wartet_am_server"] == []
    assert zaehler(neu) == (1, 4)


def test_vor_dem_lauf_wartet_noch_nichts_am_server(tmp_path):
    welt = neues_buch(tmp_path)
    welt.sitzung.fertig()
    assert welt.sitzung.ansicht()["wartet_am_server"] == []


def test_nicht_mehr_merken(tmp_path):
    welt = neues_buch(tmp_path)
    (eintrag,) = gesendet(welt)
    with pytest.raises(SitzungsFehler):
        welt.sitzung.vergiss(eintrag["kennung"])  # noch kein Lauf seit der Annahme
    welt.sitzung.fertig()
    lauf(welt)
    (wartet,) = welt.sitzung.ansicht()["wartet_am_server"]
    welt.sitzung.vergiss(wartet["kennung"])
    assert gesendet(welt) == [] and zaehler(welt) == (0, 3)


def test_zwei_neue_buecher_derselben_isbn_werden_einzeln_vergessen(tmp_path):
    zwei = [ausgabe(n, ISBN, "Zwei Auflagen") for n in (1, 2)]
    buecher = [exemplar(n, position=n) for n in (1, 2)]
    fern = nachgestellt.Server(buecher, [], [meldung(e, vorschlaege=zwei) for e in buecher])
    welt = Welt(tmp_path, fern).start()
    for grund in ("mehrere", "zweites"):
        welt.lies(ISBN)
        (zweifel,) = welt.zweifel
        assert (zweifel["grund"], zweifel["neu"]) == (grund, True)
        welt.sitzung.klaere(zweifel["kennung"], "neu")
    assert len(welt.sende()) == 2
    fern.exemplare.append(exemplar(5, gescannt=ISBN, position=8))
    lauf(welt)
    assert len(gesendet(welt)) == 1 and zaehler(welt) == (2, 3)
    fern.exemplare.append(exemplar(6, gescannt=ISBN, position=9))
    lauf(welt)
    assert gesendet(welt) == [] and zaehler(welt) == (2, 4)


def test_kein_neues_buch_wenn_ein_buch_ohne_scan_die_isbn_hat(tmp_path):
    a = ausgabe(1, ISBN, "Doppelt")
    fern = nachgestellt.Server([exemplar(1, ausgabe=a), exemplar(2, ausgabe=a, position=2)], [a])
    welt = Welt(tmp_path, fern).start()
    welt.lies(ISBN)
    (zweifel,) = welt.zweifel
    assert zweifel["neu"] is False
    with pytest.raises(SitzungsFehler, match="ordnet den Scan"):
        welt.sitzung.klaere(zweifel["kennung"], "neu")
    assert welt.sende() == []


# Nichts Wartendes ist unsichtbar


def test_ein_kasten_mit_wartendem_steht_immer_zur_wahl(tmp_path):
    welt = Welt(tmp_path, kasten()).start("K02")
    welt.lies(DRITTE)
    del welt.fern.exemplare[3]  # der Bestand nennt den Kasten nicht mehr
    welt.sitzung.zur_wahl()
    welt.sitzung.verbinde()
    assert [(k["kasten"], k["buecher"], k["zweifel"]) for k in welt.sitzung.ansicht()["kaesten"]] == [
        ("K01", 3, 0), ("K02", 0, 1)]
    welt.sitzung.waehle("K02", None)
    assert [z["isbn"] for z in welt.zweifel] == [DRITTE]


def test_eintraege_anderer_sammlungen_werden_gezaehlt(tmp_path):
    erster = Welt(tmp_path, kasten()).start()
    erster.lies(ISBN)
    erster.lies(DRITTE)
    erster.fern.weg = True
    ohne_server = Welt(tmp_path, erster.fern)
    ohne_server.sitzung.verbinde()
    assert ohne_server.sitzung.ansicht()["wartend"] == 1  # auch ohne Server sichtbar
    assert ohne_server.sitzung.rest() == {"wartend": 1, "zweifel": 1, "fremd": 0}

    anderer = kasten()
    anderer.datenbestand = kennung(501)
    zweiter = Welt(tmp_path, anderer).start()
    assert zweiter.sitzung.ansicht()["fremd"] == 2
    assert zweiter.sitzung.rest() == {"wartend": 0, "zweifel": 0, "fremd": 2}


def test_ein_fehlender_raum_passt(tmp_path):
    a = ausgabe(1, ISBN, "Ohne Raum")
    fern = nachgestellt.Server(
        [exemplar(1, raum="Keller", titel="Mit Raum"), exemplar(2, ausgabe=a, position=2)], [a])
    welt = Welt(tmp_path, fern)
    welt.sitzung.verbinde()
    assert [(k["kasten"], k["raum"], k["buecher"]) for k in welt.sitzung.ansicht()["kaesten"]] == [
        ("K01", "Keller", 2)]
    welt.sitzung.waehle("K01", "Keller")
    assert welt.lies(ISBN)["ton"] == "ok"
    welt.lies(DRITTE)
    welt.sitzung.klaere(welt.zweifel[0]["kennung"], "neu")
    assert welt.sende()[1]["daten"]["standort"] == {"kasten": "K01", "raum": "Keller"}


def test_ein_zweifel_ohne_raum_bleibt_sichtbar_wenn_der_raum_bekannt_wird(tmp_path):
    fern = nachgestellt.Server([exemplar(1)])
    welt = Welt(tmp_path, fern).start()
    welt.lies(DRITTE)
    fern.exemplare[0]["standort"]["raum"] = "Keller"
    welt.sitzung.zur_wahl()
    welt.sitzung.verbinde()
    welt.sitzung.waehle("K01", "Keller")
    assert [z["isbn"] for z in welt.zweifel] == [DRITTE]


def test_die_ausgabe_laesst_sich_aendern(welt):
    welt.sitzung.fertig()

    def buch():
        return next(b for b in welt.sitzung.ansicht()["ohne_scan"] if b["exemplar"] == kennung(2))

    erste, zweite = (v["ausgabe"] for v in buch()["vorschlaege"])
    for wahl in (erste, zweite, zweite):
        welt.sitzung.waehle_ausgabe(kennung(2), wahl)
    assert buch()["gewaehlt"] == zweite and len(buch()["vorschlaege"]) == 2
    assert [e["daten"]["ausgabe"] for e in welt.sende()] == [erste, zweite]


def test_ueber_den_titel_nicht_an_eine_bestaetigte_ausgabe(tmp_path):
    a = ausgabe(1, ANDERE)
    buch = exemplar(1, ausgabe=a, titel=GARTEN["titel"], autor="Vera Muster")
    buch["bestaetigt"] = True
    welt = Welt(tmp_path, nachgestellt.Server([buch], [a]), {DRITTE: [GARTEN]}).start()
    welt.lies(DRITTE)
    welt.nachschlagen_fertig()
    (zweifel,) = welt.zweifel
    assert [b["exemplar"] for b in zweifel["kandidaten"]] == [kennung(1)]
    assert welt.sende() == []


def test_der_titel_laut_katalog_steht_beim_spaeten_zweifel(welt):
    welt.katalog[DRITTE] = [{"titel": "Ein fremdes Werk", "autoren": ["Karl Fremd"], "sprache": "de"}]
    assert welt.lies(DRITTE)["katalog"] is None
    welt.nachschlagen_fertig()
    assert welt.sitzung.ansicht()["meldungen"][-1]["katalog"] == "Ein fremdes Werk – Karl Fremd"
    assert (welt.zweifel[0]["titel"], welt.zweifel[0]["autor"]) == ("Ein fremdes Werk", "Karl Fremd")


def test_ein_ereignis_gegen_den_vertrag_verraet_nichts(welt, capsys):
    welt.sitzung._neue_kennung = lambda: "keine-kennung"
    meldung_ = welt.lies(ISBN)
    assert meldung_["ton"] == "zweifel" and "Vertrag" in meldung_["kopf"]
    assert welt.sende() == [] and capsys.readouterr() == ("", "")

    welt.sitzung.fertig()
    buch = next(b for b in welt.sitzung.ansicht()["ohne_scan"] if b["exemplar"] == kennung(2))
    with pytest.raises(SitzungsFehler) as fehler:
        welt.sitzung.waehle_ausgabe(kennung(2), buch["vorschlaege"][0]["ausgabe"])
    assert fehler.value.__suppress_context__ and fehler.value.__cause__ is None
    assert "keine-kennung" not in str(fehler.value) and kennung(2) not in str(fehler.value)


def test_ohne_kopf_date_zaehlt_die_eigene_uhr(welt):
    welt.fern.uhr = None
    welt.lies(ISBN)
    welt.sende()
    (eintrag,) = gesendet(welt)
    assert eintrag["angenommen"].startswith("2027-01-01T10:00:")
    lauf(welt)
    assert gesendet(welt) == []


def test_ohne_server_sind_auch_die_zweifel_gezaehlt(tmp_path):
    fern = kasten()
    Welt(tmp_path, fern).start().lies(DRITTE)
    fern.weg = True
    welt = Welt(tmp_path, fern)
    welt.sitzung.verbinde()
    assert welt.sitzung.ansicht()["zweifel_offen"] == 1


@pytest.mark.parametrize(("stand", "gilt"), [
    ("2027-01-01T10:00:10.500Z", False), ("2027-01-01T10:00:11.000Z", True)])
def test_in_der_sekunde_der_annahme_ist_offen_was_der_lauf_gelesen_hat(stand, gilt):
    eintrag = {"angenommen": "2027-01-01T10:00:10+00:00",
               "ereignis": {"art": "isbn_gescannt", "daten": {"exemplar": "x", "isbn": ISBN}}}
    assert abgleich.angekommen(None, stand, eintrag) is gilt
