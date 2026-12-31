"""Was nach einer lockeren Suche als dasselbe Buch zählt (Issue 35). Alles ist erfunden."""
import pytest

from kolophon_core.suchtreffer import gleiche_ausgaben


def _ausgabe(titel="Die Flut", autoren=("Fantasius, Aurelia",), **mehr):
    return {"titel": titel, "autoren": list(autoren), "reihe": None, "band": None} | mehr


@pytest.mark.parametrize("andere, zaehlt", [
    (_ausgabe(), True),
    (_ausgabe("Die  Flut!"), True),
    (_ausgabe(autoren=["Aurelia Fantasius"]), True),
    (_ausgabe(autoren=[]), True),  # nicht genannt widerspricht nicht
    (_ausgabe(autoren=["Erfunden, Bert"]), False),
    (_ausgabe(autoren=["Fantasius, Aurelia", "Erfunden, Bert"]), False),
    (_ausgabe(autoren=["Fantasius, A."]), False),  # lieber zu wenig
    (_ausgabe("Die Flut und die Ebbe"), False),
    (_ausgabe(teiltitel=["Die Ebbe"]), False),
    (_ausgabe(untertitel=["Ein Seestück"]), False),  # nur eine Seite nennt einen
    (_ausgabe(bandzaehlung=["Band 1"]), False),
    (_ausgabe(reihe="Erfundene Reihe", band="17"), True),  # die Nummer einer Verlagsreihe
])
def test_dasselbe_buch_wie_das_gewaehlte(andere, zaehlt):
    assert gleiche_ausgaben("Die Flut", [_ausgabe(), andere], 0) == 1 + zaehlt


def test_das_gewaehlte_zaehlt_immer():
    assert gleiche_ausgaben("Die Flut", [_ausgabe(titel=None)], 0) == 1
    assert gleiche_ausgaben("Die Flut", [_ausgabe(), _ausgabe("Anders"), _ausgabe("Anders")], 1) == 2


def test_ohne_autor_beim_gewaehlten_zaehlt_kein_genannter():
    # Gleichnamige Bücher verschiedener Autoren wären sonst alle dasselbe
    ausgaben = [_ausgabe(autoren=[]), _ausgabe(), _ausgabe(autoren=["Erfunden, Bert"]), _ausgabe(autoren=[])]
    assert gleiche_ausgaben("Die Flut", ausgaben, 0) == 2


def test_nur_derselbe_band_wie_beim_gewaehlten():
    baende = [_ausgabe(bandzaehlung=[n]) for n in ("Band 2", "Band 1", "2", "Band 3")]
    baende.append(_ausgabe())  # ohne Nummer: vielleicht ein anderer Band
    assert gleiche_ausgaben("Die Flut 2. Band", baende, 0) == 2


def test_kein_anderer_band_als_gelesen():
    # Die gewählte nennt keinen Band; was einen anderen als den gelesenen nennt, zählt nie
    assert gleiche_ausgaben("Die Flut 2. Band", [_ausgabe(), _ausgabe("Die Flut (1)"), _ausgabe()], 0) == 2


@pytest.mark.parametrize("andere, zaehlt", [
    (["Ein  Seestück."], True), (["Ein Kammerspiel"], False), ([], False),
])
def test_gleiche_titel_mit_anderem_untertitel_sind_zwei_werke(andere, zaehlt):
    ausgaben = [_ausgabe(untertitel=["Ein Seestück"]), _ausgabe(untertitel=andere)]
    assert gleiche_ausgaben("Die Flut", ausgaben, 0) == 1 + zaehlt
