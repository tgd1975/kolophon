import dataclasses
import time

import pytest

from conftest import lade
from kolophon_core.besondere import (
    Art, EigeneListenFehler, Hinweis, besondere_hinweise, besondere_regeln_lesen, reihen_hinweise,
)
from kolophon_core.buch import Buch
from kolophon_core.hinweise import ki_hinweis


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


@pytest.mark.parametrize("eigene, genannt", [
    ({"themen": ["Musterwert"]}, "listen"),  # „[listen]“ vergessen
    ({"merkmale": {"a": "Musterwert"}}, "listen"),
    ({"Musterwert": {}}, "listen"),  # auch ein unbekannter Name kann privat sein
    ({"listen": {"Musterwert": ["x"]}}, "themen"),
    ({"listen": ["Musterwert"]}, "listen"),
    ({"listen": {"themen": "Musterwert"}}, "themen"),
    ({"listen": {"themen": {"Musterwert": 1}}}, "themen"),
    ({"listen": {"themen": ["Musterwert", ""]}}, "themen"),
    ({"listen": {"orte": ["  "]}}, "orte"),
    ({"listen": {"namen": ["Musterwert", 7]}}, "namen"),
])
def test_eigene_listen_nur_mit_listen_nicht_leerer_texte(eigene, genannt):
    """G2: Die Meldung nennt bekannte Namen und nie, was in der Datei steht, auch keinen unbekannten Namen."""
    with pytest.raises(EigeneListenFehler) as fehler:
        besondere_regeln_lesen(lade("besondere.toml"), eigene)
    assert genannt in str(fehler.value) and "Musterwert" not in str(fehler.value)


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


@pytest.mark.parametrize(
    "betrag",
    ["120 €", "€ 120", "EUR 80,50", "90 Euro", "Euro 90", "DM 80", "80 DM", "ATS 500", "öS 500",
     "500 öS", "1,2 Mio. Euro", "20 Franken", "CHF 20", "30 Mark", "5 bis 10 Dollar", "80,- €"],
)
def test_ki_hinweis_nennt_nie_einen_geldwert(betrag):
    text = f"Angebot über {betrag} gesehen"
    hinweis = ki_hinweis({"art": "selten", "grund": text, "beleg": text, "sicherheit": 0.5})
    for feld in (hinweis.grund, hinweis.beleg):
        assert feld == "Angebot über [Betrag entfernt] gesehen"


@pytest.mark.parametrize(
    "text",
    ["Chronik der Steiermark 1920", "Krieg in Dänemark 1864", "Sagen aus Franken", "Mark Twain",
     "1848 in der Ostmark", "Band 3 über den Europarat", "Druck von 1931, Impressum Seite 4",
     "Die 3 Eurofighter", "Band 3 Mark Twain", "Bd. 2 Mark Brandenburg",
     "Teil 1 Mark und Bein"],
)
def test_diese_texte_bleiben(text):
    hinweis = ki_hinweis({"art": "historisch", "grund": text, "beleg": text, "sicherheit": 0.5})
    assert hinweis.grund == text


def test_hinweise_der_regeln_werden_nicht_veraendert(schwellen):
    regeln = besondere_regeln_lesen(lade("besondere.toml"), {"listen": {"themen": ["Mark"]}})
    (hinweis,) = besondere_hinweise(Buch("e", titel="30 Mark"), regeln, schwellen)
    assert hinweis.beleg == "Titel: 30 Mark"


def test_geldfilter_bleibt_auch_bei_langem_text_schnell():
    beginn = time.perf_counter()
    for text in ("1" * 200_000, "1." * 100_000, "EUR" + " " * 200_000, " " * 200_000 + "x"):
        ki_hinweis({"art": "selten", "grund": text, "beleg": "b", "sicherheit": 0.5})
    assert time.perf_counter() - beginn < 1


def test_sammlung_zu_einem_thema_ist_ein_zusammenhang(besondere_regeln, schwellen):
    buch = Buch("e", merkmale=frozenset({"sammlung"}))
    assert arten(buch, besondere_regeln, schwellen) == {Art.ZUSAMMENHANG}


def test_riesige_reihe_haelt_nichts_auf(besondere_regeln):
    baende = [Buch("a", reihe="Lampen", band="1", reihe_baende=10**12),
              Buch("b", reihe="Kerzen", band="9" * 5000, reihe_baende=2),
              Buch("c", reihe="Kerzen", band="1", reihe_baende=2)]
    beginn = time.perf_counter()
    assert reihen_hinweise(baende, besondere_regeln) == {}
    assert time.perf_counter() - beginn < 1


@pytest.mark.parametrize(
    "aendern",
    [lambda d: d["merkmalregel"][0]["merkmale"].append("widmnug"),
     lambda d: d["alter"].update(jahr_vor="gibt_es_nicht"),
     lambda d: d["selten"].update(hoechstens_treffer="gibt_es_nicht")],
)
def test_namen_werden_beim_lesen_geprueft(aendern):
    daten = lade("besondere.toml")
    aendern(daten)
    with pytest.raises(ValueError):
        besondere_regeln_lesen(daten, None)


@pytest.mark.parametrize(
    "angaben, art",
    [(dict(jahr=1945), {Art.HISTORISCH}), (dict(jahr=1946), set()),
     (dict(katalogtreffer=1), {Art.SELTEN}), (dict(katalogtreffer=2), set())],
)
def test_grenzwerte_von_alter_und_seltenheit(besondere_regeln, schwellen, angaben, art):
    assert arten(Buch("e", **angaben), besondere_regeln, schwellen) == art


def test_eigene_listen_finden_auch_ueber_die_schriften(schwellen):
    eigene = {"listen": {"namen": ["Wymyschlenski"], "orte": ["Клайск"]}}
    regeln = besondere_regeln_lesen(lade("besondere.toml"), eigene)
    # Liste „namen“ sucht in Titel, Themen und Autoren, lateinisch gesucht, kyrillisch gefunden
    for angaben in (dict(autoren=("Вымышленский",)), dict(titel="Вымышленский"),
                    dict(themen=("Вымышленский",))):
        assert arten(Buch("e", sprache="ru", **angaben), regeln, schwellen) == {Art.REGIONAL}
    assert arten(Buch("e", illustratoren=("Вымышленский",)), regeln, schwellen) == set()
    # Liste „orte“ sucht auch im Feld „orte“, kyrillisch gesucht, lateinisch gefunden
    assert arten(Buch("e", orte=("Klaisk",)), regeln, schwellen) == {Art.REGIONAL}


@pytest.mark.parametrize("feld, wert", [("grund", " "), ("beleg", ""), ("sicherheit", 1.2)])
def test_hinweis_braucht_grund_und_beleg(feld, wert):
    gut = Hinweis(Art.SELTEN, "g", "b", 0.5)
    with pytest.raises(ValueError):
        dataclasses.replace(gut, **{feld: wert})
