import dataclasses

import pytest

from conftest import lade
from kolophon_core.besondere import (
    Art, Hinweis, besondere_hinweise, besondere_regeln_lesen, reihen_hinweise,
)
from kolophon_core.buch import Buch


def arten(buch, regeln, schwellen):
    return {h.art for h in besondere_hinweise(buch, regeln, schwellen)}


@pytest.mark.parametrize(
    "angaben, art",
    [
        (dict(merkmale=frozenset({"widmung"})), Art.PERSOENLICH),
        (dict(merkmale=frozenset({"signiert"})), Art.BIBLIOPHIL),
        (dict(merkmale=frozenset({"exildruck"})), Art.HISTORISCH),
        (dict(jahr=1931), Art.HISTORISCH),
        (dict(katalogtreffer=0), Art.SELTEN),
        (dict(merkmale=frozenset({"werkausgabe"})), Art.ZUSAMMENHANG),
        (dict(merkmale=frozenset({"antiquariat_zahlt_mehr"})), Art.GELD),
    ],
)
def test_hinweise_nach_der_tabelle(besondere_regeln, schwellen, angaben, art):
    hinweise = besondere_hinweise(Buch("e1", **angaben), besondere_regeln, schwellen)
    assert [h.art for h in hinweise] == [art]
    hinweis = hinweise[0]
    assert hinweis.grund and hinweis.beleg and 0 < hinweis.sicherheit <= 1


def test_gewoehnliches_buch_hat_keinen_hinweis(besondere_regeln, schwellen):
    buch = Buch("e1", titel="Nebelsee", jahr=1998, katalogtreffer=12)
    assert besondere_hinweise(buch, besondere_regeln, schwellen) == ()
    # Ohne Katalogabfrage ist nichts „selten“.
    assert besondere_hinweise(Buch("e2"), besondere_regeln, schwellen) == ()


def test_repository_enthaelt_keine_eigenen_eintraege():
    assert all(liste == [] for liste in lade("besondere.toml")["listen"].values())


def test_eigene_listen_werden_dazugeladen(schwellen):
    eigene = {"listen": {"orte": ["Musterdorf"], "autoren": ["Erika Beispiel"],
                         "illustratoren": ["Otto Muster"], "verlage": ["Kellerpresse"],
                         "themen": ["Imkerei"]}}
    regeln = besondere_regeln_lesen(lade("besondere.toml"), eigene)
    assert arten(Buch("e", titel="Chronik von Musterdorf"), regeln, schwellen) == {Art.REGIONAL}
    assert arten(Buch("e", autoren=("Erika Beispiel",)), regeln, schwellen) == {Art.REGIONAL}
    assert arten(Buch("e", themen=("Imkerei",)), regeln, schwellen) == {Art.REGIONAL}
    assert arten(Buch("e", illustratoren=("Otto Muster",)), regeln, schwellen) == {Art.BIBLIOPHIL}
    assert arten(Buch("e", verlag="Kellerpresse"), regeln, schwellen) == {Art.HISTORISCH}
    # Nur ganze Wörter zählen.
    assert arten(Buch("e", titel="Musterdorfer Allerlei"), regeln, schwellen) == set()


def test_unbekannte_liste_wird_abgewiesen():
    with pytest.raises(ValueError):
        besondere_regeln_lesen(lade("besondere.toml"), {"listen": {"ort": ["x"]}})


def test_vollstaendige_reihe(besondere_regeln):
    baende = [Buch(f"e{n}", reihe="Die Lampen", band=str(n), reihe_baende=3, sprache="de") for n in (1, 2, 3)]
    hinweise = reihen_hinweise(baende, besondere_regeln)
    assert set(hinweise) == {"e1", "e2", "e3"}
    assert hinweise["e1"].art == Art.ZUSAMMENHANG
    assert reihen_hinweise(list(reversed(baende)) * 2, besondere_regeln) == hinweise


def test_unvollstaendige_oder_unbekannte_reihe_ist_kein_zusammenhang(besondere_regeln):
    zwei = [Buch(f"e{n}", reihe="Lampen", band=str(n), reihe_baende=3) for n in (1, 2)]
    ohne_zahl = [Buch(f"v{n}", reihe="Taschenbuch", band=str(n)) for n in (1, 2, 3)]
    unlesbar = [Buch(f"w{n}", reihe="Kerzen", band=b, reihe_baende=2) for n, b in enumerate(["1", "II"])]
    assert reihen_hinweise(zwei + ohne_zahl + unlesbar, besondere_regeln) == {}


def test_hinweis_nennt_nie_einen_geldwert():
    hinweis = Hinweis(Art.GELD, "Bringt etwa 120 € beim Antiquariat",
                      "Angebot über EUR 80,50 gesehen, auch 90 Euro", 0.5)
    for text in (hinweis.grund, hinweis.beleg):
        assert not any(zeichen.isdigit() for zeichen in text)
        assert "€" not in text and "EUR" not in text
    jahr = Hinweis(Art.HISTORISCH, "Druck von 1931", "Impressum, Seite 4", 0.5)
    assert (jahr.grund, jahr.beleg) == ("Druck von 1931", "Impressum, Seite 4")


@pytest.mark.parametrize("feld, wert", [("grund", " "), ("beleg", ""), ("sicherheit", 1.2)])
def test_hinweis_braucht_grund_und_beleg(feld, wert):
    gut = Hinweis(Art.SELTEN, "g", "b", 0.5)
    with pytest.raises(ValueError):
        dataclasses.replace(gut, **{feld: wert})
