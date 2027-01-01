"""Lockerere Fassungen einer Katalogsuche: Aus dem Gelesenen wird nur weggelassen (Issue 35)."""
import re

import pytest
from hypothesis import given
from hypothesis import strategies as st

from kolophon_core.suchfassungen import (
    Fassung, derselbe_titel, fassungen, nachname, titel_bereinigt, zusammengeschrieben,
)

NICHTSSAGEND = ("der", "die", "das", "und", "gesammelte", "werke", "gedichte", "roman")


@pytest.mark.parametrize("gelesen, bereinigt", [
    ("Die Papierstadt 2. Band", "Die Papierstadt"),
    ("2. Bd. Die Papierstadt", "Die Papierstadt"),
    ("Die Papierstadt, Band 2", "Die Papierstadt"),
    ("Die Papierstadt Bd.2", "Die Papierstadt"),
    ("Die Papierstadt Band II", "Die Papierstadt"),
    ("Die Papierstadt Zweiter Teil", "Die Papierstadt"),
    ("Band 2: Die Papierstadt", "Die Papierstadt"),
    ("Die Papierstadt Teil 1 und 2", "Die Papierstadt"),
    ("Die Papierstadt Bd. 1-3", "Die Papierstadt"),
    ("Die Papierstadt Vol. 2", "Die Papierstadt"),
    ("Die Papierstadt (tome 2)", "Die Papierstadt"),
    ("Die Papierstadt [Roman]", "Die Papierstadt"),
    ("Area 51 Band 2", "Area 51"),
    ("Die Papierstadt Bd. 1 - 3", "Die Papierstadt"),
    ("Die Papierstadt / The Paper City", "Die Papierstadt"),
    ("Die Papierstadt = The Paper City", "Die Papierstadt"),
    ("Die Papierstadt – Eine Reise", "Die Papierstadt"),
    ("Die Papierstadt - Eine Reise", "Die Papierstadt"),
    ("Die Papierstadt: Eine Reise", "Die Papierstadt"),
    ("Die Papierstadt · Eine Reise", "Die Papierstadt"),
])
def test_bandangabe_und_untertitel_fallen_weg(gelesen, bereinigt):
    assert titel_bereinigt(gelesen) == bereinigt


@pytest.mark.parametrize("titel", [
    "1984", "Fahrenheit 451", "Catch-22", "Das blaue Band", "Die zweite Haut", "Richard III",
    "Der Teil und das Ganze", "Band of Brothers", "Die 13 Monate", "Er/Sie", "12:00 mittags",
])
def test_was_keine_bandangabe_ist_bleibt(titel):
    assert titel_bereinigt(titel) == titel


@pytest.mark.parametrize("titel", [None, "", "Band 2", "(Roman)", "– / –", "2. Bd."])
def test_bleibt_nichts_uebrig_gibt_es_keinen_titel(titel):
    assert titel_bereinigt(titel) is None


@pytest.mark.parametrize("gelesen, name", [
    ("Aurelia Fantasius (Hg.)", "Fantasius"),
    ("Aurelia Fantasius Hg.", "Fantasius"),
    ("Hrsg. von Aurelia Fantasius", "Fantasius"),
    ("Aurelia Fantasius, Hrsg.", "Fantasius"),
    ("Aurelia Fantasius [ed.]", "Fantasius"),
    ("Fantasius/Erfunden", "Fantasius"),
    ("Aurelia Fantasius · Bert Erfunden", "Fantasius"),
    ("Aurelia Fantasius & Bert Erfunden", "Fantasius"),
    ("Aurelia Fantasius und Bert Erfunden", "Fantasius"),
    ("Aurelia Fantasius - Bert Erfunden", "Fantasius"),
    ("Aurelia Fantasius, Bert Erfunden", "Fantasius"),
    ("Fantasius, Aurelia", "Fantasius"),
    ("Aurelia von Fantasius", "Fantasius"),
    ("A. B. Fantasius", "Fantasius"),
    ("Fantasius A. B.", "Fantasius"),
    ("Aurelia Fantasius u. a.", "Fantasius"),
    ("Aurelia Fantasius et al.", "Fantasius"),
    ("Aurelia Fantasius jun.", "Fantasius"),
    ("Ed Fantasius", "Fantasius"),
    ("Aurelia Fantasius-Erfunden", "Fantasius-Erfunden"),
])
def test_vom_autor_bleibt_der_nachname_des_ersten(gelesen, name):
    assert nachname(gelesen) == name


@pytest.mark.parametrize("autor", [None, "", "(Hg.)", "A. B.", "Hrsg."])
def test_ohne_namen_kein_nachname(autor):
    assert nachname(autor) is None


def _fassungen(titel, autor):
    return fassungen(titel, autor, nichtssagend=NICHTSSAGEND, zeichen_mindestens=3,
                     woerter_mit_autor=1, woerter_ohne_autor=2)


def test_erst_mit_nachname_dann_ohne_autor():
    assert _fassungen("Die Gezeiten der Papierstadt 2. Band", "Aurelia Fantasius (Hg.)") == (
        Fassung("Die Gezeiten der Papierstadt", "Fantasius"),
        Fassung("Die Gezeiten der Papierstadt", None),
    )


@pytest.mark.parametrize("titel", ["Die Papierstadt", "Rom Rom", "Papierstadt am", "Die Gesammelte Flut"])
def test_ohne_autor_nur_wenn_der_titel_genug_sagt(titel):
    assert _fassungen(titel, "Aurelia Fantasius") == (Fassung(titel, "Fantasius"),)


@pytest.mark.parametrize("titel", ["Gesammelte Werke", "Die Gedichte", "Der Roman und die Gedichte", "1984 2000"])
def test_auch_mit_autor_muss_ein_wort_etwas_sagen(titel):
    assert _fassungen(titel, "Aurelia Fantasius") == ()


@pytest.mark.parametrize("autor", ["*", "?", "^", "12", "Aurelia *"])
def test_ein_nachname_braucht_einen_buchstaben(autor):
    assert nachname(autor) in (None, "Aurelia")
    assert all(f.autor in (None, "Aurelia") for f in _fassungen("Gezeiten der Papierstadt", autor))


def test_platzhalter_fallen_in_den_lockeren_fassungen_weg():
    assert _fassungen("Gezeiten? der Papier* Stadt^", "Fanta?sius") == (
        Fassung("Gezeiten der Papier Stadt", "Fantasius"), Fassung("Gezeiten der Papier Stadt", None))


def test_nie_dieselbe_suche_wie_die_genaue():
    assert _fassungen("Gezeiten Papierstadt", "Fantasius") == (Fassung("Gezeiten Papierstadt", None),)
    assert _fassungen("Gezeiten Papierstadt", None) == ()
    assert _fassungen("Gezeiten  Papierstadt", " Fantasius ") == (Fassung("Gezeiten Papierstadt", None),)


def test_ohne_titel_keine_fassung():
    assert _fassungen(None, "Aurelia Fantasius") == ()
    assert _fassungen("Band 2", "Aurelia Fantasius") == ()


def _woerter(text):
    return re.findall(r"\w+", text or "")


_STUECKE = st.lists(st.sampled_from([
    "Papierstadt", "Gezeiten", "Band", "Teil", "2.", "II", "(", ")", "[", "]", "/", "-", "–", ":",
    "Hg.", "und", "&", "·", ",", "von", "u. a.", "A.", "Fantasius", "",
]) | st.text(max_size=8), max_size=10).map(" ".join)


@given(_STUECKE)
def test_es_wird_nur_weggelassen(text):
    """Kein Wort kommt dazu, keines wird geändert, und ein zweites Bereinigen ergibt nichts Neues."""
    for ergebnis in (titel_bereinigt(text), nachname(text)):
        rest = iter(_woerter(text))
        assert all(wort in rest for wort in _woerter(ergebnis)), (text, ergebnis)
    einmal = titel_bereinigt(text)
    assert titel_bereinigt(einmal) == einmal


# --- zwei Wörter, die eines sein können (Issue 42) ---


def _zusammen(titel, autor="Aurelia Fantasius", sprache="de"):
    return zusammengeschrieben(titel, autor, sprache, nichtssagend=NICHTSSAGEND, zeichen_mindestens=3,
                               woerter_mit_autor=1, woerter_ohne_autor=2)


@pytest.mark.parametrize("gelesen, ein_wort", [
    ("Papier Stadt", "PapierStadt"),
    ("PAPIER STADT", "PAPIERSTADT"),
    ("papier  stadt", "papierstadt"),
    ("Der Papier Garten", "PapierGarten"),
    ("DAS Papier Ufer", "PapierUfer"),
    ("Papier-Stadt", "PapierStadt"),
    ("Papier- Stadt", "PapierStadt"),
    ("Die Papier-Stadt", "PapierStadt"),
    ("Papier\u2010Stadt", "PapierStadt"),
    ("Papier\u2011Stadt", "PapierStadt"),
    ("Papier Stadt!", "PapierStadt"),
    ("Papier Stadt 2. Band", "PapierStadt"),
    ("Papier Stadt: Eine Reise", "PapierStadt"),
    ("Papier Stadt (Roman)", "PapierStadt"),
    ("Flut Mu\u0308hle", "FlutM\u00fchle"),
])
def test_zwei_woerter_werden_eines(gelesen, ein_wort):
    assert _zusammen(gelesen) == Fassung(ein_wort, "Fantasius")


def test_platzhalter_fallen_auch_beim_zusammenschreiben_weg():
    assert _zusammen("Papier* Stadt^?", "Fanta?sius^*") == Fassung("PapierStadt", "Fantasius")


@pytest.mark.parametrize("titel", [
    None, "", "Papierstadt", "Die Papierstadt", "Die Gezeiten der Papierstadt", "Alte Papier Stadt",
    "Papier und Stadt", "Papier - Stadt", "Papier Stadt Fluss", "Die Nord-Süd Bahn", "Area 51",
    "Papierstadt 1984", "Gesammelte Werke", "Band 2",
])
def test_sonst_wird_nichts_zusammengeschrieben(titel):
    assert _zusammen(titel) is None


@pytest.mark.parametrize("sprache", [None, "", "en", "fr", "ru"])
def test_nur_wenn_die_sprache_bekannt_deutsch_ist(sprache):
    assert _zusammen("Papier Stadt", sprache=sprache) is None


@pytest.mark.parametrize("sprache", ["de", "de-AT", "ger", "deu"])
def test_jede_schreibweise_von_deutsch_zaehlt(sprache):
    assert _zusammen("Papier Stadt", sprache=sprache) is not None


def test_ohne_autor_nur_wenn_beide_woerter_etwas_sagen():
    assert _zusammen("Papier Stadt", None) == Fassung("PapierStadt", None)
    assert _zusammen("Neue Gedichte", None) is None
    assert _zusammen("Am Fluss", None) is None
    assert _zusammen("Am Fluss") == Fassung("AmFluss", "Fantasius")


@pytest.mark.parametrize("katalog", [
    "Papier Stadt", "Papierstadt", "PAPIER-STADT", "Die Papierstadt", "Papier Stadt : Roman",
    "Papierstadt (Roman)",
])
def test_derselbe_titel_trotz_schreibweise(katalog):
    assert derselbe_titel("Papier Stadt", "Aurelia Fantasius", katalog, ["Fantasius, Aurelia"])


@pytest.mark.parametrize("katalog", [
    None, "", "Stadt aus Papier", "Die Papierstädte", "Papier Stadt Fluss", "Papier",
])
def test_ein_aehnlicher_titel_ist_nicht_derselbe(katalog):
    assert not derselbe_titel("Papier Stadt", "Aurelia Fantasius", katalog, ["Fantasius, Aurelia"])


def test_umlaute_zerlegt_wie_bei_der_dnb():
    assert derselbe_titel("Flut M\u00fchle", None, "Flutmu\u0308hle", [])


@pytest.mark.parametrize("autoren, passt", [
    (["Fantasius, Aurelia"], True), (["Aurelia Fantasius"], True),
    (["Erfunden, Bert", "Fantasius, Aurelia"], True),
    (["Erfunden, Bert"], False), ([], False),
])
def test_mit_gelesenem_autor_muss_auch_der_passen(autoren, passt):
    assert derselbe_titel("Papier Stadt", "Aurelia Fantasius", "Papier Stadt", autoren) == passt


@pytest.mark.parametrize("katalogautor, passt", [
    ("Fantasius-Erfunden, Aurelia", True), ("Aurelia Fantasius Erfunden", True),
    ("Fantasius, Aurelia", False), ("Erfunden, Bert", False),
])
def test_von_einem_doppelnamen_genuegt_ein_teil_nicht(katalogautor, passt):
    autor = "Aurelia Fantasius-Erfunden"
    assert derselbe_titel("Papier Stadt", autor, "Papier Stadt", [katalogautor]) == passt


@pytest.mark.parametrize("autor", [None, "", "(Hg.)"])
def test_ohne_gelesenen_autor_zaehlt_der_titel(autor):
    assert derselbe_titel("Papier Stadt", autor, "Papier Stadt", [])
