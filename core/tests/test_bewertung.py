from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from kolophon_core.besondere import Art, Grund
from kolophon_core.bewertung import bewerte_exemplar
from kolophon_core.ereignisse import barcode_ereignis
from kolophon_core.hinweise import TITEL_FEHLT, VON_HAND, Einordnung, Pruefung, alle_gruende
from kolophon_core.isbn_listen import Listenposten, isbn_listen
from kolophon_core.korrekturen import Ereignis, KiAngabe
from kolophon_core.sperre import PRUEFUNG_AUSSTEHT
from kolophon_core.status import Status
from kolophon_core.vertragsfelder import buch_aus_angaben

T = datetime(2030, 1, 1, tzinfo=timezone.utc)
ISBN = "9783000000010"
HINWEIS = Grund(Art.SELTEN, T, "regel", "selten/g")


def ki(feld, wert, minuten=0):
    return KiAngabe(f"ki-{minuten}", T + timedelta(minutes=minuten), feld, wert)


def von_hand(feld, wert, minuten=1):
    return Ereignis(f"m-{feld}-{minuten}", "g", T + timedelta(minutes=minuten), feld, wert)


def test_vertragsfelder_werden_zum_buch():
    buch = buch_aus_angaben("e1", [
        ki("titel", "Nebelsee"), ki("autoren", ("Erika Beispiel", "")), ki("sprache", "ger"),
        ki("erscheinungsjahr", 1950), ki("druckjahr", 1980), ki("gattung", "lexikon"),
        ki("merkmale", ("buchclub",)), ki("zustand", "beschaedigt"), ki("signiert", True),
        ki("widmung", "Für M."), ki("themen", ("Imkerei",)), ki("band", "2"),
        ki("reihe", "Lampen"), ki("reihe_baende", 3), ki("katalogtreffer", 0),
    ], [])
    assert (buch.exemplar, buch.titel, buch.autoren, buch.sprache) == ("e1", "Nebelsee", ("Erika Beispiel",), "de")
    assert (buch.jahr, buch.gattung) == (1980, "lexikon")
    assert buch.merkmale == {"buchclub", "beschaedigt", "signiert", "widmung"}
    assert (buch.themen, buch.reihe, buch.band, buch.reihe_baende, buch.katalogtreffer) == (
        ("Imkerei",), "Lampen", "2", 3, 0)


def test_leeres_bleibt_leer():
    buch = buch_aus_angaben("e1", [ki("titel", "???"), ki("autoren", ("—",)), ki("widmung", None),
                                   ki("signiert", None), ki("erscheinungsjahr", None)], [])
    assert (buch.titel, buch.autoren, buch.jahr, buch.merkmale, buch.ohne_isbn) == (
        None, (), None, frozenset(), False)


@pytest.mark.parametrize("feld, wert", [("widmung", True), ("widmung", "Für M."), ("signiert", True),
                                        ("merkmale", ("sammlung",))])
def test_eine_widmung_wird_nie_vergessen(feld, wert):
    spaeter_leer = [ki(feld, wert, 0), ki(feld, None, 5)]
    assert buch_aus_angaben("e1", spaeter_leer, []).merkmale


def test_nur_ein_mensch_streicht_die_widmung():
    buch = buch_aus_angaben("e1", [ki("widmung", "Für M.")], [von_hand("widmung", None)])
    assert buch.merkmale == frozenset()


def test_listen_aus_der_ki_gehen_nicht_verloren():
    """Auch wenn die Pipeline Listen statt Tupel übergibt."""
    buch = buch_aus_angaben("e1", [ki("merkmale", ["sammlung"]), ki("autoren", ["Erika Beispiel"]),
                                   ki("merkmale", [], 5)], [])
    assert buch.merkmale == {"sammlung"} and buch.autoren == ("Erika Beispiel",)


def test_isbn_vom_barcode_geht_vor():
    buch = buch_aus_angaben("e1", [ki("isbn", "9780000000064")], [von_hand("isbn_gescannt", ISBN)])
    assert buch.isbn == ISBN
    ohne = buch_aus_angaben("e1", [], [von_hand("isbn", None)])
    assert ohne.ohne_isbn and ohne.isbn is None


@pytest.fixture
def bewerte(verkaufsregeln, schwellen):
    def bewerte(ki_angaben=(), ereignisse=(), gruende=(), geprueft=True, hindernis=None, aufgenommen=None):
        buch = buch_aus_angaben("e1", ki_angaben, ereignisse)
        return bewerte_exemplar(buch, ki_angaben, ereignisse, Pruefung(tuple(gruende), geprueft, hindernis),
                                verkaufsregeln, schwellen, aufgenommen=aufgenommen)

    return bewerte


def test_unauffaelliges_buch(bewerte):
    ergebnis = bewerte([ki("gattung", "sachbuch")], [von_hand("isbn_gescannt", ISBN)])
    assert (ergebnis.weg, ergebnis.status, ergebnis.freigabe.darf) == (
        Status.VERKAUFEN, Status.VERKAUFEN, True)
    assert ergebnis.angaben.status == Status.VERKAUFEN and ergebnis.isbn_gescannt == ISBN


def test_ohne_menschlichen_status_folgt_er_dem_weg(bewerte):
    """contracts/: Ein von Hand gesetzter Status geht vor, auch „offen“."""
    spenden = [ki("merkmale", ("buchclub",))]
    assert bewerte(spenden).status == Status.SPENDEN
    assert bewerte(spenden, [von_hand("status", "offen")]).status == Status.OFFEN
    assert bewerte().status == Status.OFFEN  # kein Weg, kein Status


def test_gesperrt_heisst_ohne_verkaufsweg(bewerte):
    angaben = [ki("merkmale", ("buchclub",))]
    assert bewerte(angaben, gruende=(HINWEIS,)).weg is None
    behalten = von_hand("entscheidung", ("behalten", None))
    assert bewerte(angaben, [behalten], (HINWEIS,)).weg is None
    doch = von_hand("entscheidung", ("doch_verkaufen", ("selten",)))
    assert bewerte(angaben, [doch], (HINWEIS,)).weg == Status.SPENDEN


def test_isbn_der_ki_gilt_nicht_als_gescannt(bewerte):
    assert bewerte([ki("isbn_gescannt", ISBN), ki("isbn", ISBN)]).isbn_gescannt is None


def test_vorgemerktes_buch_ist_zurueckgehalten(bewerte):
    ergebnis = bewerte([ki("entscheidung", "doch_verkaufen", 9)], gruende=(HINWEIS,))
    assert ergebnis.status == Status.ZURUECKGEHALTEN and not ergebnis.freigabe.darf


def test_jede_vormerkung_von_hand_ist_ein_hinweis(bewerte):
    marken = [von_hand("vorgemerkt", ("geld", "Liste über 90 Euro"), 1),
              von_hand("vorgemerkt", (None, None), 2)]
    ergebnis = bewerte(ereignisse=marken, gruende=(HINWEIS,))
    assert sorted(h.art for h in ergebnis.gruende) == ["geld", "selten", "unbestimmt"]
    teils = von_hand("entscheidung", ("doch_verkaufen", ("unbestimmt", "selten")), 3)
    assert not bewerte(ereignisse=marken + [teils], gruende=(HINWEIS,)).freigabe.darf
    ganz = von_hand("entscheidung", ("doch_verkaufen", ("geld", "unbestimmt", "selten")), 3)
    assert bewerte(ereignisse=marken + [ganz], gruende=(HINWEIS,)).freigabe.darf


def test_entscheidung_bestimmt_den_status(bewerte):
    urteil = von_hand("entscheidung", ("behalten", None))
    assert bewerte(ereignisse=[urteil], gruende=(HINWEIS,)).status == Status.ENTNOMMEN


def test_abgegeben_bleibt_bei_spaeterem_hinweis(bewerte):
    alle = [von_hand("status", "verkaufen", 1), von_hand("status", "abgegeben", 2)]
    ergebnis = bewerte(ereignisse=alle, gruende=(HINWEIS,))
    assert ergebnis.status == Status.ABGEGEBEN and ergebnis.verlauf.abgelehnt == ()
    assert not ergebnis.freigabe.darf


@pytest.mark.parametrize("jahr", [1900, 2020])
def test_abgegeben_bleibt_bei_geaendertem_weg(bewerte, jahr):
    alle = [von_hand("entscheidung", ("doch_verkaufen", ("selten",)), 1),
            von_hand("status", "abgegeben", 2)]
    ergebnis = bewerte([ki("erscheinungsjahr", jahr)], alle, (HINWEIS,))
    assert ergebnis.status == Status.ABGEGEBEN and ergebnis.verlauf.abgelehnt == ()


def test_ankaufsergebnis(bewerte):
    assert bewerte(ereignisse=[von_hand("angenommen", False)]).angaben.ankauf_gemeldet


def test_bis_zur_pruefung_gibt_es_einen_hinweis_statt_eines_verkaufswegs(bewerte):
    spenden = [ki("merkmale", ("buchclub",))]
    ergebnis = bewerte(spenden, geprueft=False)
    assert (ergebnis.weg, ergebnis.hinweis) == (None, "Prüfung auf besondere Bücher steht aus")
    assert ergebnis.status == Status.OFFEN and not ergebnis.freigabe.darf
    assert not ergebnis.angaben.geprueft
    # Ein von Hand gesetzter Status bleibt, die Sperre auch
    assert bewerte(spenden, [von_hand("status", "spenden")], geprueft=False).status == Status.SPENDEN
    gesperrt = bewerte(spenden, gruende=(HINWEIS,), geprueft=False)
    assert gesperrt.weg is None and gesperrt.status == Status.ZURUECKGEHALTEN


@pytest.mark.parametrize("jahr", [999, 2101, 0, -5, 19500])
def test_unmoegliche_jahre_gelten_als_leer(jahr):
    assert buch_aus_angaben("e1", [ki("erscheinungsjahr", jahr)], []).jahr is None
    assert buch_aus_angaben("e1", [ki("druckjahr", jahr), ki("erscheinungsjahr", 1950)], []).jahr == 1950


@pytest.mark.parametrize("jahr", [1000, 2100])
def test_die_grenzjahre_gelten(jahr):
    assert buch_aus_angaben("e1", [ki("erscheinungsjahr", jahr)], []).jahr == jahr


@pytest.mark.parametrize("status", ["abgegeben", "entnommen", "zurueckgehalten"])
def test_wer_weg_ist_hat_keinen_verkaufsweg(bewerte, status):
    ergebnis = bewerte([ki("gattung", "sachbuch")],
                       [von_hand("isbn_gescannt", ISBN), von_hand("status", status, 2)])
    assert (ergebnis.weg, ergebnis.hinweis, ergebnis.begruendung) == (None, None, f"Status {status}")


def test_ohne_regel_ist_der_weg_leer_und_nie_offen(bewerte):
    ergebnis = bewerte()
    assert (ergebnis.weg, ergebnis.hinweis, ergebnis.status) == (None, "von Hand entscheiden", Status.OFFEN)
    assert ergebnis.begruendung


def test_gesperrt_nennt_den_grund_der_sperre(bewerte):
    ergebnis = bewerte(ereignisse=[von_hand("status", "zurueckgehalten")], gruende=(HINWEIS,))
    assert ergebnis.weg is None and ergebnis.begruendung == "Vorgemerkt (selten), noch nicht entschieden"


def test_das_paket_eines_gesperrten_buchs_ist_leer(bewerte):
    paket = von_hand("paket", "P1")
    assert bewerte(ereignisse=[paket]).stand["paket"].wert == "P1"
    # Die Zuordnung bleibt, solange nur die Prüfung aussteht
    assert bewerte(ereignisse=[paket], geprueft=False).stand["paket"].wert == "P1"
    assert "paket" not in bewerte(ereignisse=[paket], gruende=(HINWEIS,)).stand


def test_ein_grund_faellt_weg_und_das_buch_bleibt_gesperrt(besondere_regeln, verkaufsregeln, schwellen):
    """Vom Katalogtreffer bis zur Freigabe, über drei Läufe."""
    bisher, ergebnisse = (), []
    for lauf, treffer in enumerate((0, 5, 5)):
        angaben = [ki("katalogtreffer", treffer, lauf), ki("gattung", "sachbuch", lauf)]
        buch = buch_aus_angaben("e1", angaben, [])
        pruefung = alle_gruende(
            [buch], {"e1": [Einordnung(f"k{lauf}", T, [])]}, {}, besondere_regeln, schwellen,
            zeitpunkte={"e1": T + timedelta(minutes=lauf)}, bisher={"e1": bisher}, katalog_offen=(),
            nachfotos_offen=(), foto_gescheitert=(), ungueltig=(),
        )["e1"]
        ergebnis = bewerte_exemplar(buch, angaben, [], pruefung, verkaufsregeln, schwellen)
        assert not ergebnis.freigabe.darf and ergebnis.status == Status.ZURUECKGEHALTEN
        bisher = ergebnis.gruende
        ergebnisse.append(bisher)
    assert ergebnisse[0] == ergebnisse[1] == ergebnisse[2] != ()


@pytest.mark.parametrize("hindernis", [TITEL_FEHLT, VON_HAND])
def test_was_sich_nicht_pruefen_laesst_entscheidet_ein_mensch(bewerte, hindernis):
    """B1: Bis dahin in keiner Liste; `doch_verkaufen` ersetzt dann die Prüfung."""
    angaben = [ki("gattung", "sachbuch")]
    scan = von_hand("isbn_gescannt", ISBN, 1)
    offen = bewerte(angaben, [scan], geprueft=False, hindernis=hindernis)
    assert (offen.hinweis, offen.weg, offen.freigabe.darf) == (hindernis, None, False)
    assert liste(offen) == ()
    doch = von_hand("entscheidung", ("doch_verkaufen", ("selten",)), 2)
    frei = bewerte(angaben, [scan, doch], geprueft=False, hindernis=hindernis)
    assert frei.freigabe.darf and frei.weg == Status.VERKAUFEN and frei.hinweis != hindernis
    assert liste(frei)[0][0].isbn == ISBN
    behalten = von_hand("entscheidung", ("behalten", None), 2)
    assert not bewerte(angaben, [scan, behalten], geprueft=False, hindernis=hindernis).freigabe.darf
    # Ein Grund, den die Entscheidung nicht deckt, sperrt weiter
    gesperrt = bewerte(angaben, [scan, doch], (replace(HINWEIS, art="bibliophil"),),
                       geprueft=False, hindernis=hindernis)
    assert not gesperrt.freigabe.darf and liste(gesperrt) == ()


def _frei(bewerte, *ereignisse, ki_angaben=()):
    """Ob `doch_verkaufen` die Prüfung noch ersetzt."""
    angaben = [ki("gattung", "sachbuch"), *ki_angaben]
    return bewerte(angaben, list(ereignisse), geprueft=False, hindernis=VON_HAND).freigabe.darf


def _doch(minute):
    return von_hand("entscheidung", ("doch_verkaufen", ()), minute)


def _scan(minute, isbn=ISBN):
    return von_hand("isbn_gescannt", isbn, minute)


def _ausgabe(minute, ausgabe, **felder):
    """Eine bestätigte Ausgabe kommt als mehrere Angaben mit einer Kennung."""
    return [Ereignis(f"a-{minute}", "g", T + timedelta(minutes=minute), feld, wert)
            for feld, wert in {"ausgabe": ausgabe, **felder}.items()]


def test_der_erste_scan_hebt_keine_freigabe_auf(bewerte):
    """N5: „scannen“ steht erst nach der Freigabe da, und dabei hält man das Buch in der Hand."""
    assert _frei(bewerte, _doch(2), _scan(3))
    # Auch nicht, wenn die KI oder der Katalog eine andere ISBN nannten: Das zählt nicht als „davor“
    assert _frei(bewerte, _doch(2), _scan(3), ki_angaben=[ki("isbn", "9783000000027")])
    assert not _frei(bewerte, _doch(2), _scan(3), _scan(4, "9783000000027"))
    assert _frei(bewerte, _doch(2), _scan(3), _scan(4))


def test_die_erste_bestaetigte_ausgabe_hebt_keine_freigabe_auf(bewerte):
    """N5"""
    erste = _ausgabe(3, "a1", titel="Nebelsee", verlag="Kellerpresse")
    assert _frei(bewerte, _doch(2), *erste)
    assert _frei(bewerte, _doch(2), *erste, *_ausgabe(4, "a1", titel="Nebelsee", verlag="Kellerpresse"))
    assert not _frei(bewerte, _doch(2), *erste, *_ausgabe(4, "a2", titel="Nebelsee"))
    assert not _frei(bewerte, *_ausgabe(1, "a1"), _doch(2), *_ausgabe(3, "a2"))
    # Was sie nennt, kennt man: Dieselbe Angabe als Korrektur ist nichts Neues, eine andere schon
    assert _frei(bewerte, _doch(2), *erste, von_hand("verlag", "Kellerpresse", 4))
    assert not _frei(bewerte, _doch(2), *erste, von_hand("verlag", "Ein anderer Verlag", 4))


def test_es_zaehlt_der_zeitpunkt_nicht_das_eintreffen(bewerte):
    """T3"""
    andere = _scan(1, "9783000000027")
    for folge in ([_scan(3), _doch(2), andere], [andere, _doch(2), _scan(3)]):
        assert not _frei(bewerte, *folge)
    spaet = replace(von_hand("verlag", "Neu", 1), empfangen=T + timedelta(minutes=9))
    assert _frei(bewerte, _doch(2), spaet)


def test_zurueck_zum_alten_wert_ist_auch_eine_aenderung(bewerte):
    verlag = [von_hand("verlag", "A", 1), von_hand("verlag", "B", 2), von_hand("verlag", "A", 4)]
    assert not _frei(bewerte, *verlag, _doch(3))


@pytest.mark.parametrize("urteil", ["behalten", "familie", "antiquariat", "archiv_bibliothek"])
def test_zu_entschiedenen_buechern_steht_kein_hinweis(bewerte, urteil):
    """P3: Sonst böte die App zu ihnen die Freigabe an."""
    entschieden = von_hand("entscheidung", (urteil, None), 2)
    for anders in ({"hindernis": VON_HAND}, {}):
        assert bewerte(ereignisse=[entschieden], geprueft=False, **anders).hinweis is None
    # Eine jüngere Vormerkung macht das Buch wieder unentschieden
    wieder = bewerte(ereignisse=[entschieden, von_hand("vorgemerkt", ("geld", None), 3)],
                     geprueft=False, hindernis=VON_HAND)
    assert wieder.hinweis == VON_HAND


def test_eine_entscheidung_ersetzt_keine_pruefung_die_noch_kommt(bewerte):
    doch = von_hand("entscheidung", ("doch_verkaufen", ("selten",)))
    assert not bewerte(ereignisse=[doch], geprueft=False).freigabe.darf


def test_nach_einer_aenderung_der_angaben_braucht_es_eine_neue_entscheidung(bewerte):
    """G1: Die Entscheidung galt dem, was damals über das Buch bekannt war."""
    def frei(*ereignisse, **anders):
        return bewerte([ki("gattung", "sachbuch")], list(ereignisse), geprueft=False,
                       hindernis=VON_HAND, **anders).freigabe.darf

    def doch(minute):
        return von_hand("entscheidung", ("doch_verkaufen", ()), minute)

    scan = von_hand("isbn_gescannt", ISBN, 1)
    assert frei(scan, doch(2))
    verlag = von_hand("verlag", "Ein anderer Verlag", 3)
    assert not frei(scan, doch(2), verlag)
    assert not frei(scan, doch(3), verlag)  # gleich alt ist nicht jünger
    assert frei(scan, doch(2), verlag, doch(4))
    # Dasselbe noch einmal zu nennen ändert nichts
    assert frei(scan, doch(2), von_hand("isbn_gescannt", ISBN, 3))
    assert not frei(scan, doch(2), von_hand("isbn_gescannt", "9783000000027", 3))
    # Was am Buch nichts ändert, auch nicht
    assert frei(doch(2), von_hand("status", "verkaufen", 3), von_hand("paket", "P1", 4),
                von_hand("standort", (("kasten", "K02"),), 5))
    # Eine neue Aufnahme ist eine Änderung
    assert not frei(doch(2), aufgenommen=T + timedelta(minutes=3))
    assert frei(doch(2), aufgenommen=T + timedelta(minutes=1))


def test_ohne_hindernis_ersetzt_keine_entscheidung_die_pruefung(bewerte):
    """G1: Solange etwas aussteht, auch die Antwort der KI, kann noch ein Grund dazukommen."""
    doch = von_hand("entscheidung", ("doch_verkaufen", ()))
    ergebnis = bewerte(ereignisse=[doch], geprueft=False)
    assert (ergebnis.freigabe.darf, ergebnis.hinweis) == (False, PRUEFUNG_AUSSTEHT)


def liste(ergebnis):
    return isbn_listen([Listenposten("e1", ergebnis.isbn_gescannt, ergebnis.angaben)], 100)


def test_der_barcode_einer_buchaufnahme_gilt_als_gescannt(bewerte):
    scan = barcode_ereignis("bild-1", "g", T, "978-3-00-000001-0")
    ergebnis = bewerte([ki("gattung", "sachbuch")], [scan])
    assert ergebnis.isbn_gescannt == ISBN and liste(ergebnis)[0][0].isbn == ISBN
    for unbrauchbar in (None, "", "4006381333931", "978"):
        assert barcode_ereignis("bild-1", "g", T, unbrauchbar) is None


def test_nach_einem_falschen_scan_nimmt_leer_die_isbn_aus_der_liste(bewerte):
    scan, leer = von_hand("isbn_gescannt", ISBN, 1), von_hand("isbn", None, 2)
    ergebnis = bewerte([ki("gattung", "sachbuch")], [scan, leer, von_hand("status", "verkaufen", 3)])
    assert ergebnis.isbn_gescannt is None and liste(ergebnis) == ()
    neu = bewerte([ki("gattung", "sachbuch")], [scan, leer, von_hand("isbn_gescannt", ISBN, 3)])
    assert neu.isbn_gescannt == ISBN


def test_eine_andere_isbn_von_hand_verwirft_den_scan_eine_bestaetigte_ausgabe_nicht(bewerte):
    andere, sachbuch = "9783000000027", [ki("gattung", "sachbuch")]
    scan = von_hand("isbn_gescannt", ISBN, 1)
    assert bewerte(sachbuch, [scan, von_hand("isbn", andere, 2)]).isbn_gescannt is None
    assert bewerte(sachbuch, [scan, von_hand("isbn", ISBN, 2)]).isbn_gescannt == ISBN
    assert bewerte(sachbuch, [scan, von_hand("isbn", andere, 0)]).isbn_gescannt == ISBN
    ausgabe = [Ereignis("m-ausgabe", "g", T + timedelta(minutes=2), feld, wert)
               for feld, wert in (("ausgabe", "a1"), ("isbn", andere))]
    assert bewerte(sachbuch, [scan, *ausgabe]).isbn_gescannt == ISBN
    danach = von_hand("isbn", None, 3)
    assert bewerte(sachbuch, [scan, *ausgabe, danach]).isbn_gescannt is None


@pytest.mark.parametrize("korrigiert", [None, "9783000000034"])
def test_eine_spaetere_ausgabe_holt_den_verworfenen_scan_nicht_zurueck(bewerte, korrigiert):
    ausgabe = [Ereignis("m-ausgabe", "g", T + timedelta(minutes=3), feld, wert)
               for feld, wert in (("ausgabe", "a1"), ("isbn", "9783000000027"))]
    ergebnis = bewerte([ki("gattung", "sachbuch")],
                       [von_hand("isbn_gescannt", ISBN, 1), von_hand("isbn", korrigiert, 2), *ausgabe])
    assert ergebnis.isbn_gescannt is None and liste(ergebnis) == ()


def test_unhashbare_merkmale_brechen_nichts_ab():
    buch = buch_aus_angaben("e1", [ki("merkmale", [["x"], {"a": 1}, "sammlung"]), ki("merkmale", [], 5)], [])
    assert buch.merkmale == {"sammlung"}


def test_ereignisse_duerfen_ein_generator_sein():
    scan = von_hand("isbn_gescannt", ISBN)
    assert buch_aus_angaben("e1", iter([ki("titel", "Nebelsee")]), iter([scan])).isbn == ISBN


def test_freigegeben_ohne_ausgabe_hebt_nichts_auf(bewerte):
    assert _frei(bewerte, _doch(2), von_hand("freigegeben", True, 3))
