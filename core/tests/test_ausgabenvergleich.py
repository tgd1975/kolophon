"""Welche von mehreren Ausgaben zum Gelesenen passen (Issue 71). Alles ist erfunden oder allgemein bekannt."""
import pytest

from kolophon_core.ausgabenvergleich import (
    auflagennummer, gleichwertige, passende, verlag_passt, verlag_suchworte,
    leerfelder, zusammengelegt,
)


def _a(verlag=None, auflage=None, reihe=None, seiten=None):
    return {"verlag": verlag, "auflage": auflage, "reihe": reihe, "seiten": seiten}


@pytest.mark.parametrize("gelesen, im_katalog", [
    ("Rowohlt Taschenbuch Verlag", "Rowohlt-Taschenbuch-Verl."),
    ("Rowohlt Taschenbuchverlag GmbH", "Rowohlt-Taschenbuch-Verl."),
    ("Rowohlt", "Rowohlt-Taschenbuch-Verl."),
    ("Rowohlt Verlag Reinbek", "Rowohlt"),
    ("Kiepenheuer & Witsch", "Kiepenheuer und Witsch"),
    ("S. Fischer", "S.-Fischer-Verlag"),
    ("Aufbau-Verlag", "Aufbau"),
    ("Éditions Erfunden", "Editions Erfunden"),
    ("Deutscher Taschenbuch Verlag", "Dt. Taschenbuch-Verl."),
    ("dtv", "Dt. Taschenbuch-Verl."),
    ("dva", "Deutsche Verlags-Anstalt"),
])
def test_andere_schreibweise_ist_derselbe_verlag(gelesen, im_katalog):
    ausgaben = [_a("Erfundener Verlag"), _a(im_katalog)]
    assert passende({"verlag": gelesen}, ausgaben) == (1,)


def test_die_reihe_oder_marke_vom_ruecken_zaehlt_wie_der_verlag():
    ausgaben = [_a("Rowohlt"), _a("Rowohlt", reihe="Rororo"), _a("Gallimard", reihe="Collection folio")]
    assert passende({"verlag": "rororo"}, ausgaben) == (1,)
    assert passende({"verlag": "folio"}, ausgaben) == (2,)


@pytest.mark.parametrize("gelesen", ["folio", "Nirgendwo Verlag", "Verlag", "", None])
def test_ein_verlag_ohne_passende_ausgabe_schliesst_keine_aus(gelesen):
    ausgaben = [_a("Suhrkamp"), _a("Gallimard"), _a(None)]
    assert passende({"verlag": gelesen}, ausgaben) == (0, 1, 2)


def test_alles_gelesene_geht_vor_einem_teil_davon():
    ausgaben = [_a("Rowohlt"), _a("Rowohlt-Taschenbuch-Verl.")]
    assert passende({"verlag": "Rowohlt Taschenbuch Verlag"}, ausgaben) == (1,)
    # Weniger gelesen als der Katalog nennt: Beide passen
    assert passende({"verlag": "Rowohlt"}, ausgaben) == (0, 1)


def test_verschiedene_taschenbuchverlage_sind_nicht_derselbe():
    ausgaben = [_a("Fischer-Taschenbuch-Verl."), _a("Dt. Taschenbuch-Verl.")]
    assert passende({"verlag": "Fischer Taschenbuch"}, ausgaben) == (0,)


def test_die_auflage_entscheidet_nach_dem_verlag():
    ausgaben = [_a("Suhrkamp", "1. Aufl."), _a("Suhrkamp", "[3. Aufl.], 14.-18. Tsd."), _a("Erfunden", "3. Aufl.")]
    assert passende({"verlag": "Suhrkamp", "auflage": "Dritte Auflage"}, ausgaben) == (1,)


def test_eine_auflage_ohne_passende_ausgabe_schliesst_keine_aus():
    ausgaben = [_a("Suhrkamp", "1. - 8. Tsd."), _a("Suhrkamp", None)]
    assert passende({"auflage": "5. Auflage"}, ausgaben) == (0, 1)


def test_ohne_gelesenes_bleiben_alle():
    assert passende({}, [_a("A"), _a("B")]) == (0, 1)
    assert passende({"verlag": "A"}, []) == ()


@pytest.mark.parametrize("text, nummer", [
    ("3. Auflage", 3), ("[3. Aufl.], 14. - 18. Tsd.", 3), ("Dritte Auflage", 3), ("2nd edition", 2),
    ("1. Aufl. [dieser Ausg.]", 1), ("Erste Auflage", 1), ("87. Auflage", 87),
    ("1. - 8. Tsd.", None), ("Sonderausgabe", None), ("47., neu durchgesehene Auflage, 65. Auflage", None),
    (None, None),
    # Ohne Beachtung der Schreibweise passen auch „ı“ und „İ“ auf „i“: kein Ordnungswort, kein Absturz
    ("Drıtte Auflage", None), ("Vİerte Auflage", None), ("Drıtte Auflage, 4. Auflage", 4),
])
def test_auflagennummer(text, nummer):
    assert auflagennummer(text) == nummer


@pytest.mark.parametrize("verlag, worte", [
    ("Rowohlt Taschenbuch Verlag", "Rowohlt"),
    ("Rowohlt-Taschenbuch-Verl.", "Rowohlt"),
    ("Hoffmann und Campe", "Hoffmann Campe"),
    ("S. Fischer Verlag GmbH", "Fischer"),
    ("Deutscher Taschenbuch Verlag", "dtv"),
    ("dtv", "dtv"),
    ("Le Livre de Poche", "Livre Poche"),
    ("Издательство «Азбука»", "Азбука"),
    ("Verlag", None),
    ("???", None),
    (None, None),
])
def test_suchworte_fuer_den_katalog(verlag, worte):
    assert verlag_suchworte(verlag) == worte


@pytest.mark.parametrize("gelesen, ausgabe, passt", [
    ("Suhrkamp Verlag", _a("Suhrkamp"), True),
    ("rororo", _a("Rowohlt", reihe="Rororo"), True),
    ("folio", _a("Gallimard"), False),
    (None, _a("Gallimard"), False),
])
def test_nennt_die_ausgabe_den_gelesenen_verlag(gelesen, ausgabe, passt):
    assert verlag_passt(gelesen, ausgabe) is passt


# --- gleichwertig: dann wird gefragt ---

def _e(**anders):
    return {"titel": "Der Nebel", "autoren": ["Erfunden, Erna"], "verlag": "Beispiel", "reihe": None,
            "band": None, "auflage": None, "erscheinungsjahr": 1958, "isbn": None, "seiten": None} | anders


GELESEN = {"titel": "Der Nebel", "autor": "Erfunden", "verlag": "Beispiel Verlag"}
ZWEI = [_e(auflage="1. Aufl.", erscheinungsjahr=1958), _e(auflage="5. Aufl.", erscheinungsjahr=1972)]


def test_zwei_auflagen_ohne_gelesenes_jahr_sind_gleichwertig():
    assert gleichwertige(GELESEN, ZWEI, 1) == (0,)
    assert gleichwertige(GELESEN, ZWEI, 0) == (1,)


@pytest.mark.parametrize("mehr", [{"jahr": 1972}, {"auflage": "5. Auflage"}], ids=["jahr", "auflage"])
def test_das_gelesene_jahr_oder_die_auflage_unterscheidet(mehr):
    assert gleichwertige(GELESEN | mehr, ZWEI, 1) == ()


def test_auch_die_gelesenen_tausender_unterscheiden():
    ausgaben = [_e(auflage="1. - 5. Tsd."), _e(auflage="6.-8. Tsd.")]
    assert gleichwertige(GELESEN, ausgaben, 1) == (0,)
    assert gleichwertige(GELESEN | {"auflage": "6. - 8. Tsd."}, ausgaben, 1) == ()


@pytest.mark.parametrize("zweite", [
    _e(),
    # Zwei Kataloge schreiben dieselben Angaben verschieden
    _e(titel="Nebel", verlag="Beispiel-Verlag", auflage=None, reihe=None),
    _e(verlag="Anderer", erscheinungsjahr=1990, auflage="7. Aufl.", isbn="9783000000010"),
    _e(erscheinungsjahr=None),
    _e(auflage="[1. Aufl.]"),
], ids=["zweimal", "zwei-kataloge", "gleiche-isbn", "ohne-jahr", "erste-auflage"])
def test_dieselbe_ausgabe_zweimal_ist_kein_widerspruch(zweite):
    erste = _e(isbn="9783000000010") if zweite["isbn"] else _e()
    assert gleichwertige(GELESEN, [erste, zweite], 0) == ()


@pytest.mark.parametrize("zweite", [
    _e(auflage="5. Aufl."), _e(erscheinungsjahr=1972), _e(verlag=None), _e(reihe="Taschenbuch"),
    _e(seiten=300), _e(isbn="9783000000027"), _e(auflage="1. - 5. Tsd."),
], ids=["auflage", "anderes-jahr", "ohne-verlag", "reihe", "seiten", "andere-isbn", "tausender"])
def test_unterschiedliche_angaben_sind_eine_andere_ausgabe(zweite):
    erste = _e(reihe="Bibliothek", seiten=200, isbn="9783000000010")
    gelesen = {"titel": "Der Nebel"}
    assert gleichwertige(gelesen, [erste, erste | {"isbn": None} | zweite], 0) == (1,)


@pytest.mark.parametrize("erste, zweite", [
    ({"titel": "Der Nebel. Band 1"}, {"titel": "Der Nebel. Band 2"}),
    ({"bandzaehlung": ["1"]}, {"bandzaehlung": ["2"]}),
    ({"bandzaehlung": ["1"]}, {"titel": "Der Nebel. Band 2"}),
    ({"titel": "Der Nebel. Band 1"}, {"bandzaehlung": ["2"]}),
], ids=["titel", "angabe", "angabe-titel", "titel-angabe"])
def test_zwei_baende_mit_einer_isbn_sind_nicht_dieselbe_ausgabe(erste, zweite):
    baende = [_e(isbn="9783000000010", **erste), _e(isbn="9783000000010", **zweite)]
    assert gleichwertige({"titel": "Der Nebel"}, baende, 0) == (1,)
    assert len(zusammengelegt({"titel": "Der Nebel"}, baende)) == 2


@pytest.mark.parametrize("zweite, gelesen", [
    (_e(titel="Nebel über dem See"), GELESEN),
    (_e(autoren=["Anders, Anton"], erscheinungsjahr=1990), GELESEN),
    (_e(verlag="Anderer", erscheinungsjahr=1990), GELESEN),
    (_e(bandzaehlung=["2"], erscheinungsjahr=1990), GELESEN | {"titel": "Der Nebel Band 1"}),
], ids=["titel", "autor", "verlag", "band"])
def test_was_gelesen_ist_unterscheidet(zweite, gelesen):
    erste = _e(bandzaehlung=["1"]) if "bandzaehlung" in zweite else _e()
    assert gleichwertige(gelesen, [erste, zweite], 0) == ()


def test_ohne_gelesenen_verlag_sind_zwei_verlage_gleichwertig():
    ausgaben = [_e(), _e(verlag="Anderer", erscheinungsjahr=1990)]
    assert gleichwertige({"titel": "Der Nebel", "autor": "Erfunden"}, ausgaben, 0) == (1,)


@pytest.mark.parametrize("kurz, lang", [("dtv", "Dt. Taschenbuch-Verl."), ("Dt. Taschenbuch-Verl.", "dtv")])
def test_ein_kuerzel_ist_derselbe_verlag(kurz, lang):
    assert gleichwertige({"titel": "Der Nebel"}, [_e(verlag=kurz), _e(verlag=lang)], 0) == ()


def test_ohne_jahr_passt_zu_zwei_jahren_macht_sie_aber_nicht_gleich():
    ausgaben = [_e(erscheinungsjahr=None), _e(erscheinungsjahr=1958), _e(erscheinungsjahr=1972)]
    assert gleichwertige({"titel": "Der Nebel"}, ausgaben, 0) == (1, 2)


# Punkt E
def test_reihe_band_und_untertitel_zaehlen_ohne_beachtung_der_schreibweise():
    erste = _e(reihe="Die Bibliothek", band="Bd. 7", untertitel=["Ein Roman"])
    zweite = _e(reihe="die BIBLIOTHEK.", band="bd 7", untertitel=["ein Roman :"])
    assert gleichwertige({"titel": "Der Nebel"}, [erste, zweite], 0) == ()


# Punkt B: eine Liste, höher passt besser
@pytest.mark.parametrize("gelesen, ausgaben", [
    ({"jahr": 1958}, [_e(erscheinungsjahr=1985), _e()]),
    ({"autor": "Erfunden"}, [_e(autoren=["Anders, Anton"]), _e()]),
    ({"sprache": "de"}, [_e(sprache="en"), _e(sprache="de")]),
    ({"sprache": "de"}, [_e(sprache="en"), _e()]),
    ({"titel": "Der Nebel Band 1"}, [_e(bandzaehlung=["2"]), _e(bandzaehlung=["1"])]),
], ids=["jahr", "autor", "sprache", "sprache-fehlt", "band"])
def test_jedes_gelesene_merkmal_filtert(gelesen, ausgaben):
    assert passende(gelesen, ausgaben) == (1,)


@pytest.mark.parametrize("gelesen", [{"jahr": 1900}, {"sprache": "fr"}, {"autor": "Niemand"}],
                         ids=["jahr", "sprache", "autor"])
def test_ein_merkmal_das_auf_keine_passt_schliesst_keine_aus(gelesen):
    assert passende(gelesen, [_e(sprache="en"), _e(sprache="de")]) == (0, 1)


# --- dieselbe Ausgabe nur einmal ---

ISBN, ANDERE = "9783000000010", "9783000000027"
AUFLAGEN = [_e(isbn=ISBN, erscheinungsjahr=1970 + n, auflage=f"{n}. Aufl.") for n in range(1, 6)]


def test_auflagen_mit_einer_isbn_sind_ein_eintrag_ohne_das_worin_sie_sich_widersprechen():
    assert zusammengelegt({"titel": "Der Nebel"}, AUFLAGEN) == ((0, ("auflage", "erscheinungsjahr")),)


@pytest.mark.parametrize("gelesen", [{"jahr": 1973}, {"auflage": "3. Auflage"}], ids=["jahr", "auflage"])
def test_entscheidet_das_gelesene_gilt_dieser_satz_ganz(gelesen):
    assert zusammengelegt({"titel": "Der Nebel"} | gelesen, AUFLAGEN) == ((2, ()),)


def test_es_bleibt_nur_leer_worin_sich_die_passenden_saetze_widersprechen():
    ausgaben = [_e(isbn=ISBN, auflage="1. Aufl."), _e(isbn=ISBN, auflage="2. Aufl."),
                _e(isbn=ISBN, auflage="3. Aufl.", erscheinungsjahr=1990)]
    assert zusammengelegt({"jahr": 1958}, ausgaben) == ((0, ("auflage",)),)


@pytest.mark.parametrize("zweite", [
    _e(isbn=ANDERE), _e(isbn=ISBN, titel="Nebel über dem See"), _e(isbn=ISBN, bandzaehlung=["2"]),
    _e(), _e(titel="Nebel über dem See"),
], ids=["andere-isbn", "anderer-titel", "anderer-band", "eine-ohne-isbn", "anderer-titel-ohne-isbn"])
def test_was_nicht_dieselbe_ausgabe_ist_bleibt_getrennt(zweite):
    erste = _e(isbn=ISBN) | ({"bandzaehlung": ["1"]} if "bandzaehlung" in zweite else {})
    assert zusammengelegt({}, [erste, zweite]) == ((0, ()), (1, ()))


def test_zwei_baende_mit_einer_isbn_bleiben_getrennt_auch_wenn_nur_der_titel_den_band_nennt():
    erste, zweite = _e(isbn=ISBN, titel="Der Nebel. Band 1"), _e(isbn=ISBN, titel="Der Nebel. Band 2")
    assert zusammengelegt({"titel": "Der Nebel"}, [erste, zweite]) == ((0, ()), (1, ()))
    # Nennt eine Seite keinen Band, ist es kein Widerspruch
    assert zusammengelegt({}, [erste, _e(isbn=ISBN)]) == ((0, ()),)


@pytest.mark.parametrize("ausgaben, leer", [
    # Das Jahr ist strittig, und eine Auflage nennt nur ein Teil: Sie gehört vielleicht zu einem Jahr
    ([dict(erscheinungsjahr=1958, auflage="2. Aufl."), dict(erscheinungsjahr=1972)],
     ("auflage", "erscheinungsjahr")),
    ([dict(auflage="2. Aufl.", erscheinungsjahr=1958), dict(auflage="3. Aufl.", erscheinungsjahr=None)],
     ("auflage", "erscheinungsjahr")),
    # Ohne Widerspruch bleibt, was nur einer nennt
    ([dict(erscheinungsjahr=1958, auflage="2. Aufl."), dict(erscheinungsjahr=1958)], ()),
    ([dict(erscheinungsjahr=1958, auflage="2. Aufl."), dict(erscheinungsjahr=None, auflage="2. Aufl.")], ()),
], ids=["jahr-strittig", "auflage-strittig", "auflage-fehlt", "jahr-fehlt"])
def test_neben_einem_strittigen_feld_bleibt_nur_was_alle_nennen(ausgaben, leer):
    ((_, ergebnis),) = zusammengelegt({}, [_e(isbn=ISBN, **a) for a in ausgaben])
    assert ergebnis == leer


def test_vom_doppelten_gilt_der_vollstaendigere_satz():
    ausgaben = [_e(isbn=ISBN, erscheinungsjahr=None), _e(isbn=ISBN)]
    assert zusammengelegt({}, ausgaben) == ((1, ()),)


def test_saetze_ohne_isbn_werden_nicht_zusammengelegt():
    assert zusammengelegt({}, [_e(), _e()]) == ((0, ()), (1, ()))


def test_leerfelder_sind_jede_auswahl_der_strittigen():
    assert leerfelder() == (("auflage",), ("erscheinungsjahr",), ("auflage", "erscheinungsjahr"))
