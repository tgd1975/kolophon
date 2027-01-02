"""Bücher ohne ISBN: Jahr oder Verlag engen die Suche ein, der Verlag entscheidet (Issue 71). Alles ist erfunden."""
import json
from dataclasses import replace
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import pytest

from hilfen import CONFIG, WURZEL, Speicher, Uhr, lege_buch_ab, seite, seitenbild
from kolophon_pipeline import auswerten, ausgaben, konfiguration
from kolophon_pipeline.exemplar import Exemplar
from kolophon_pipeline.kataloge import KatalogDienst, vorhandene
from kolophon_pipeline.kataloge.basis import Suche
from kolophon_pipeline.tabellen import Tabellen

TITEL, AUTOR = "Nebel", "Erfunden"
HOSTS = {"services.dnb.de": "dnb", "sru.k10plus.de": "k10plus", "openlibrary.org": "openlibrary",
         "catalogue.bnf.fr": "bnf", "api.fantlab.ru": "fantlab"}


def _konfig():
    return konfiguration.laden(CONFIG, WURZEL / "prompts")


def _werte(url):
    return {n: w[0] for n, w in parse_qs(urlsplit(url).query).items()}


def _art(url):
    """Welcher Katalog, und womit die Suche eingeengt ist: "jahr", "verlag", "alle" (der Verlag in
    allen Feldern) oder "weit"."""
    quelle, werte = HOSTS[urlsplit(url).netloc], _werte(url)
    abfrage = werte.get("query", "") + " " + werte.get("q", "")
    if any(x in abfrage for x in ("jhr=", "pica.jah=", "publish_year:")):
        return quelle, "jahr"
    if "woe=" in abfrage or "pica.all=" in abfrage:
        return quelle, "alle"
    if any(x in abfrage for x in ("vlg=", "bib.anywhere")) or "publisher" in werte:
        return quelle, "verlag"
    return quelle, "weit"


def _sru(saetze):
    return (f'<searchRetrieveResponse xmlns="http://www.loc.gov/zing/srw/"><numberOfRecords>{len(saetze)}'
            f'</numberOfRecords>{"".join(saetze)}</searchRetrieveResponse>')


def _marc(nummer, verlag=None, jahr=None, auflage=None, seiten=None, titel=TITEL, isbn=None):
    def feld(tag, ind2=" ", **unter):
        teile = "".join(f'<subfield code="{c}">{w}</subfield>' for c, w in unter.items() if w)
        return f'<datafield tag="{tag}" ind1=" " ind2="{ind2}">{teile}</datafield>'

    return ('<recordData><record xmlns="http://www.loc.gov/MARC21/slim">'
            f'<controlfield tag="001">{nummer}</controlfield>'
            f'<datafield tag="100" ind1="1" ind2=" "><subfield code="a">{AUTOR}, Erna</subfield></datafield>'
            + feld("020", a=isbn) + feld("245", a=titel) + feld("250", a=auflage) + feld("264", "1", b=verlag, c=jahr)
            + feld("300", a=seiten and f"{seiten} Seiten") + "</record></recordData>")


class Kataloge:
    """`da`: je (Katalog, Art der Suche) die Sätze. `aus`: was mit 503 antwortet."""

    def __init__(self, da=None, aus=()):
        self.da, self.aus, self.urls = da or {}, set(aus), []

    def __call__(self, url):
        self.urls.append(url)
        art = _art(url)
        if art in self.aus:
            return 503, ""
        saetze = self.da.get(art, [])
        if art[0] == "openlibrary":
            return 200, json.dumps({"docs": [
                {"title": name, "author_name": [AUTOR], "editions": {"docs": [{"key": f"/books/{name}", "title": name}]}}
                for name in saetze]})
        if art[0] == "fantlab":
            return 200, '{"matches": []}'
        return 200, _sru(saetze)

    @property
    def gefragt(self):
        return [_art(u) for u in self.urls]


class Wahl:
    def __init__(self, index=0):
        self.index, self.texte = index, []

    def __call__(self, eingabe, text, anzahl):
        self.texte.append(json.loads(text))
        return type("Antwort", (), {"daten": {"index": self.index, "begruendung": "erfunden"}})()


def _dienst(abruf, speicher=None, **anders):
    return KatalogDienst(Tabellen(speicher or Speicher(), "probe"), _konfig().kataloge | anders, abruf,
                         Uhr(), schlaf=lambda s: None)


def _bestimmen(abruf, wahl=None, titel=TITEL, autor=AUTOR, verlag=None, sprache="de", isbn=None, dienst=None,
               **gelesen):
    dienst = dienst or _dienst(abruf)
    return ausgaben.bestimmen(
        dienst, dienst.frage, wahl or Wahl(), titel=titel, autor=autor, verlag=verlag, sprache=sprache,
        isbn=isbn, grenzen=_konfig().ki["aufgaben"]["ausgabe_waehlen"], **gelesen)


# --- die Adressen ---

def _abfrage(name, **einengung):
    werte = _werte(vorhandene()[name].url(Suche(titel=TITEL, autor=AUTOR, **einengung), 5))
    return {n: w for n, w in werte.items() if n in ("query", "q", "publisher")}


BEIDES = {"jahr": 1958, "verlag": "Beispiel"}
GENAU = f'tit="{TITEL}" and per="{AUTOR}" and mat=books'


@pytest.mark.parametrize("name, einengung, abfrage", [
    ("dnb", {"jahr": 1958}, {"query": f"{GENAU} and jhr=1958"}),
    ("dnb", {"verlag": "Beispiel"}, {"query": f'{GENAU} and vlg="Beispiel"'}),
    # Je Wort einzeln: Als feste Folge fände die DNB „Hoffmann und Campe“ nicht
    ("dnb", {"verlag": "Hoffmann Campe"}, {"query": f'{GENAU} and vlg="Hoffmann" and vlg="Campe"'}),
    # Ein Kürzel steht oft nicht im Verlagsfeld, dort heißt es „Dt. Taschenbuch-Verl.“
    ("dnb", {"verlag": "dtv"}, {"query": f'{GENAU} and woe="dtv"'}),
    ("dnb", BEIDES, {"query": f"{GENAU} and jhr=1958"}),
    ("openlibrary", {"jahr": 1958}, {"q": "publish_year:1958"}),
    ("openlibrary", {"verlag": "Beispiel"}, {"publisher": "Beispiel"}),
    ("openlibrary", BEIDES, {"q": "publish_year:1958"}),
    # BnF und FantLab werden nur nach dem Verlag eingeengt, auch wenn ein Jahr gelesen ist
    ("bnf", BEIDES, {"query": f'bib.title all "{TITEL}" and bib.author all "{AUTOR}" and bib.anywhere all "Beispiel"'}),
    ("bnf", {"jahr": 1958}, {"query": f'bib.title all "{TITEL}" and bib.author all "{AUTOR}"'}),
    ("fantlab", BEIDES, {"q": f"{TITEL} {AUTOR} Beispiel"}),
    ("fantlab", {"jahr": 1958}, {"q": f"{TITEL} {AUTOR}"}),
])
def test_eingeengte_abfrage(name, einengung, abfrage):
    assert _abfrage(name, **einengung) == abfrage


# --- erst eingeengt, dann wie bisher ---

def test_mit_jahr_reicht_die_eingeengte_suche():
    abruf = Kataloge({("dnb", "jahr"): [_marc(1, "Beispiel Verlag", "1958")]})
    ergebnis = _bestimmen(abruf, jahr=1958, verlag="Beispiel Verlag")
    assert abruf.gefragt == [("dnb", "jahr")]
    assert [k["erscheinungsjahr"] for k in ergebnis.kandidaten] == [1958]
    assert (ergebnis.gewaehlt, ergebnis.locker, ergebnis.abfrage) == (0, False, "beantwortet")


def test_ohne_jahr_engt_der_verlag_ein():
    abruf = Kataloge({("k10plus", "verlag"): [_marc(1, "Beispiel", "1958")]})
    ergebnis = _bestimmen(abruf, verlag="Beispiel Taschenbuch Verlag")
    assert abruf.gefragt == [("dnb", "verlag"), ("k10plus", "verlag")]
    assert [k["quelle"] for k in ergebnis.kandidaten] == ["k10plus"]
    assert _werte(abruf.urls[0])["query"].endswith('vlg="Beispiel"')


def test_eine_marke_steht_nicht_im_verlagsfeld_dann_alle_felder():
    abruf = Kataloge({("dnb", "alle"): [_marc(1, "Beispiel")]})
    ergebnis = _bestimmen(abruf, verlag="rororo")
    assert abruf.gefragt == [("dnb", "verlag"), ("k10plus", "verlag"), ("dnb", "alle")]
    assert len(ergebnis.kandidaten) == 1


def test_ein_unbekannter_verlag_kostet_je_katalog_hoechstens_zwei_abfragen_mehr():
    abruf = Kataloge()
    _bestimmen(abruf, verlag="Nirgendwo")
    assert abruf.gefragt == [
        ("dnb", "verlag"), ("k10plus", "verlag"), ("dnb", "alle"), ("k10plus", "alle"), ("dnb", "weit"),
        ("k10plus", "weit"), ("openlibrary", "verlag"), ("openlibrary", "weit")]


def test_findet_die_enge_suche_nichts_folgt_die_bisherige():
    abruf = Kataloge({("dnb", "weit"): [_marc(1, "Beispiel", "1985")]})
    ergebnis = _bestimmen(abruf, jahr=1958, verlag="Beispiel")
    assert abruf.gefragt == [("dnb", "jahr"), ("k10plus", "jahr"), ("dnb", "weit")]
    assert [k["erscheinungsjahr"] for k in ergebnis.kandidaten] == [1985] and not ergebnis.locker


def test_open_library_geht_den_katalogen_der_sprache_nie_vor():
    abruf = Kataloge({("openlibrary", "jahr"): [TITEL]})
    ergebnis = _bestimmen(abruf, jahr=1958)
    assert abruf.gefragt == [("dnb", "jahr"), ("k10plus", "jahr"), ("dnb", "weit"), ("k10plus", "weit"),
                             ("openlibrary", "jahr")]
    assert [k["quelle"] for k in ergebnis.kandidaten] == ["openlibrary"]


@pytest.mark.parametrize("sprache, jahr, erwartet", [
    ("fr", 1958, [("openlibrary", "weit")]),
    ("ru", 1958, [("openlibrary", "weit")]),
])
def test_wer_nicht_einengen_kann_wird_eingeengt_nicht_gefragt(sprache, jahr, erwartet):
    abruf = Kataloge()
    _bestimmen(abruf, jahr=jahr, sprache=sprache)
    erster = {"fr": "bnf", "ru": "fantlab"}[sprache]
    assert abruf.gefragt == [(erster, "weit"), ("openlibrary", "jahr"), ("openlibrary", "weit")]


@pytest.mark.parametrize("gelesen", [{}, {"verlag": "Verlag"}, {"verlag": "???"}],
                         ids=["nichts", "nur-verlag", "unlesbar"])
def test_ohne_jahr_und_brauchbaren_verlag_bleibt_es_beim_alten(gelesen):
    abruf = Kataloge()
    _bestimmen(abruf, **gelesen)
    assert abruf.gefragt == [("dnb", "weit"), ("k10plus", "weit"), ("openlibrary", "weit")]
    assert abruf.urls[0] == vorhandene()["dnb"].url(Suche(titel=TITEL, autor=AUTOR), 5)


def test_mit_isbn_bleibt_alles_wie_bisher():
    wahl = Wahl(0)
    abruf = Kataloge({("dnb", "weit"): [_marc(1, "Anderer", "1985", "2. Aufl.")]})
    _bestimmen(abruf, wahl, isbn="9783000000010", jahr=1958, verlag="Beispiel", auflage="3. Auflage")
    assert {art for _, art in abruf.gefragt} == {"weit"}
    assert set(wahl.texte[0]["buch"]) == {"titel", "autor", "verlag", "sprache", "isbn"}


def test_auch_die_lockereren_fassungen_suchen_zuerst_eingeengt():
    abruf = Kataloge()
    _bestimmen(abruf, titel=f"{TITEL}wald 2. Band", sprache="en", jahr=1958)
    titel = [(_werte(u)["title"], "q" in _werte(u)) for u in abruf.urls]
    assert titel == [(f"{TITEL}wald 2. Band", True), (f"{TITEL}wald 2. Band", False),
                     (f"{TITEL}wald", True), (f"{TITEL}wald", False)]


def test_ausfall_der_engen_suche_bleibt_offen():
    abruf = Kataloge({("dnb", "weit"): [_marc(1)]}, aus={("dnb", "jahr")})
    ergebnis = _bestimmen(abruf, jahr=1958)
    assert ergebnis.abfrage == "offen" and len(ergebnis.kandidaten) == 1


def test_ein_zweiter_lauf_fragt_nichts_neu():
    speicher = Speicher()
    abruf = Kataloge({("dnb", "weit"): [_marc(1, "Beispiel")]})
    erster = _dienst(abruf, speicher)
    _bestimmen(abruf, dienst=erster, jahr=1958)
    erster.spuelen()
    anzahl = len(abruf.urls)
    assert _bestimmen(abruf, dienst=_dienst(abruf, speicher), jahr=1958).abfrage == "beantwortet"
    assert len(abruf.urls) == anzahl


@pytest.mark.parametrize("da, gelesen, locker", [
    # Der Satz nennt, womit eingeengt wurde: Der eine Treffer darf die Lesung bestätigen
    (("jahr", _marc(1, "Anderer", "1958")), {"jahr": 1958}, False),
    (("verlag", _marc(1, "Beispiel", "1985")), {"verlag": "Beispiel Verlag"}, False),
    # Das Wort stand irgendwo im Satz, nicht beim Verlag: Andere Ausgaben sind nur ausgeblendet
    (("verlag", _marc(1, "Anderer", "1985")), {"verlag": "folio"}, True),
    # Ohne Einengung gefunden: wie bisher
    (("weit", _marc(1, "Anderer", "1985")), {"verlag": "folio"}, False),
], ids=["jahr", "verlag", "wort-irgendwo", "wie-bisher"])
def test_ein_eingeengter_treffer_bestaetigt_die_lesung_nur_mit_beleg(da, gelesen, locker):
    art, satz = da
    ergebnis = _bestimmen(Kataloge({("dnb", art): [satz]}), **gelesen)
    assert (len(ergebnis.kandidaten), ergebnis.locker) == (1, locker)


# --- das Jahr falsch gelesen ---

ANDERER, SPAETER = _marc(1, "Anderer", "1958"), _marc(2, "Beispiel", "1968")


@pytest.mark.parametrize("jahr, da", [(1958, "1968"), (1970, "1971")], ids=["falsch-gelesen", "nachbarjahr"])
def test_steht_der_verlag_nur_ausserhalb_des_jahres_wird_gefragt(jahr, da):
    anderer, beispiel = _marc(1, "Anderer", str(jahr)), _marc(2, "Beispiel", da)
    abruf = Kataloge({("dnb", "jahr"): [anderer], ("dnb", "weit"): [anderer, beispiel]})
    wahl = Wahl(0)
    ergebnis = _bestimmen(abruf, wahl, jahr=jahr, verlag="Beispiel")
    assert [k["verlag"] for k in ergebnis.kandidaten] == ["Beispiel", "Anderer"]
    assert (ergebnis.gewaehlt, ergebnis.zu_fragen, wahl.texte) == (None, True, [])
    assert abruf.gefragt[:3] == [("dnb", "jahr"), ("dnb", "verlag"), ("k10plus", "verlag")]


def test_beide_listen_stehen_zur_wahl_auch_wenn_eine_voll_ist():
    anderes_jahr = [_marc(n, "Anderer", "1958") for n in range(1, 6)]
    beispiel = [_marc(n, "Beispiel", "1968") for n in range(6, 12)]
    abruf = Kataloge({("dnb", "jahr"): anderes_jahr, ("dnb", "verlag"): beispiel[:5]})
    ergebnis = _bestimmen(abruf, jahr=1958, verlag="Beispiel")
    assert [k["verlag"] for k in ergebnis.kandidaten] == ["Beispiel"] * 4 + ["Anderer"]
    assert ergebnis.weitere and ergebnis.zu_fragen


def test_passt_der_verlag_nirgends_gilt_das_jahr_aber_nicht_als_sicher():
    abruf = Kataloge({("dnb", "jahr"): [ANDERER], ("dnb", "weit"): [ANDERER]})
    ergebnis = _bestimmen(abruf, jahr=1958, verlag="folio")
    assert ("dnb", "weit") in abruf.gefragt
    assert (ergebnis.gewaehlt, ergebnis.locker, ergebnis.zu_fragen) == (0, True, False)


def test_solange_die_suche_ohne_jahr_aussteht_wird_nichts_bestimmt():
    abruf = Kataloge({("dnb", "jahr"): [ANDERER]}, aus={("dnb", "verlag")})
    wahl = Wahl(0)
    ergebnis = _bestimmen(abruf, wahl, jahr=1958, verlag="Beispiel")
    assert (ergebnis.abfrage, ergebnis.gewaehlt, ergebnis.zu_fragen, wahl.texte) == ("offen", None, False, [])


def test_eine_wahl_gegen_das_gelesene_jahr_gilt_nicht():
    abruf = Kataloge({("dnb", "weit"): [_marc(1, "Beispiel", "1958"), _marc(2, "Beispiel", "1985")]})
    ergebnis = _bestimmen(abruf, Wahl(1), jahr=1958, verlag="Beispiel")
    assert (ergebnis.gewaehlt, ergebnis.zu_fragen) == (None, True)


@pytest.mark.parametrize("isbn", [None, "9783000000010"], ids=["ohne-isbn", "mit-isbn"])
def test_sagt_das_modell_keine_wird_gefragt(isbn):
    abruf = Kataloge({("dnb", "weit"): [_marc(1, "Beispiel"), _marc(2, "Anderer")]})
    ergebnis = _bestimmen(abruf, Wahl(None), isbn=isbn)
    assert (len(ergebnis.kandidaten), ergebnis.gewaehlt, ergebnis.zu_fragen) == (2, None, True)
    assert ergebnis.begruendung == "erfunden"


def test_ohne_treffer_oder_ohne_antwort_wird_nicht_gefragt():
    assert not _bestimmen(Kataloge(), Wahl(None)).zu_fragen
    abruf = Kataloge({("dnb", "weit"): [_marc(1, "Beispiel"), _marc(2, "Anderer")]})
    assert not _bestimmen(abruf, lambda *a: None).zu_fragen


# --- dieselbe Ausgabe nur einmal ---

AUFLAGEN = [_marc(n, "Beispiel", str(1970 + n), f"{n}. Aufl.", isbn="9783000000010") for n in range(1, 6)]


def test_auflagen_mit_einer_isbn_sieht_das_modell_als_eine():
    wahl = Wahl(0)
    ergebnis = _bestimmen(Kataloge({("dnb", "weit"): AUFLAGEN}), wahl)
    assert len(wahl.texte[0]["ausgaben"]) == 1
    (k,) = ergebnis.kandidaten
    assert (ergebnis.gewaehlt, k["erscheinungsjahr"], k["auflage"], k["isbn"]) == (0, None, None, "9783000000010")
    assert wahl.texte[0]["ausgaben"][0]["erscheinungsjahr"] is None


def test_mit_gelesenem_jahr_gilt_dieser_satz():
    ergebnis = _bestimmen(Kataloge({("dnb", "weit"): AUFLAGEN}), Wahl(0), jahr=1973)
    (k,) = ergebnis.kandidaten
    assert (ergebnis.gewaehlt, k["erscheinungsjahr"], k["auflage"]) == (0, 1973, "3. Aufl.")
    # Der Satz ist der des Katalogs: dieselbe Kennung wie ohne Zusammenlegen
    allein = _bestimmen(Kataloge({("dnb", "weit"): [AUFLAGEN[2]]}), Wahl(0))
    assert k["ausgabe"] == allein.kandidaten[0]["ausgabe"]
    gekuerzt = _bestimmen(Kataloge({("dnb", "weit"): AUFLAGEN[2:]}), Wahl(0))
    assert gekuerzt.kandidaten[0]["ausgabe"] != k["ausgabe"], "leere Felder, also eine eigene Zeile"


def test_zur_isbn_mit_lauter_auflagen_braucht_es_kein_modell():
    wahl = Wahl(0)
    ergebnis = _bestimmen(Kataloge({("dnb", "weit"): AUFLAGEN}), wahl, isbn="9783000000010")
    assert (ergebnis.gewaehlt, len(ergebnis.kandidaten), wahl.texte) == (0, 1, [])
    assert ergebnis.kandidaten[0]["erscheinungsjahr"] is None


def test_wie_frueher_wird_nichts_zusammengelegt():
    """Sonst gälte die gespeicherte Antwort nicht mehr."""
    wahl = Wahl(0)
    _bestimmen(Kataloge({("dnb", "weit"): AUFLAGEN}), wahl, wie_frueher=True)
    assert len(wahl.texte[0]["ausgaben"]) == 5


# --- was ein Mensch berichtigt hat ---

def test_bei_einem_berichtigten_buch_verwirft_kein_vergleich_die_wahl():
    abruf = Kataloge({("dnb", "weit"): [_marc(1, "Beispiel", "1958"), _marc(2, "Beispiel", "1972")]})
    ergebnis = _bestimmen(abruf, Wahl(1), verlag="Beispiel", berichtigt=True)
    assert (ergebnis.gewaehlt, ergebnis.zu_fragen) == (1, False)


def _berichtigtes(abruf, gespeichert, waehlt):
    """Die Ausgabe eines berichtigten Buchs, von dessen Seiten das Jahr 1958 gelesen ist."""
    dienst = _dienst(abruf)
    ki = SimpleNamespace(gespeichert=gespeichert, einmal_aufgegeben=lambda *a: False)
    e = Exemplar("x", seiten={"erscheinungsjahr": 1958},
                 gelesen={"titel": TITEL, "autor": AUTOR, "sprache": "de"})
    e.berichtigt = True
    auswerten.ausgabe_bestimmen(
        SimpleNamespace(kataloge=dienst, konfig=_konfig(), ki=ki), e, None, dienst.frage, waehlt)
    return e


def _antwort(index):
    return SimpleNamespace(daten={"index": index, "begruendung": "erfunden"})


BEIDE = {("dnb", "jahr"): [_marc(1, "Beispiel", "1958")],
         ("dnb", "weit"): [_marc(2, "Anderer", "1985"), _marc(1, "Beispiel", "1958")]}


def test_ein_berichtigtes_buch_behaelt_die_fruehere_wahl():
    """Die Antwort von damals passt zur Suche ohne Jahr: Es wird nicht neu gefragt."""
    def nie(*a):
        raise AssertionError("kein neuer Aufruf")

    e = _berichtigtes(Kataloge(BEIDE), lambda aufgabe, eingabe: _antwort(0), nie)
    assert [k["erscheinungsjahr"] for k in e.wahl.kandidaten] == [1985, 1958]
    assert (e.wahl.gewaehlt, e.wahl_offen) == (0, False)


def test_ein_berichtigtes_buch_ohne_fruehere_wahl_wird_wie_jedes_bestimmt():
    e = _berichtigtes(Kataloge(BEIDE), lambda aufgabe, eingabe: None, lambda *a: _antwort(0))
    assert [k["erscheinungsjahr"] for k in e.wahl.kandidaten] == [1958]
    assert e.wahl.gewaehlt == 0


# --- der Verlag entscheidet ---

DREI = [_marc(1, "Anderer Verlag", "1958"), _marc(2, "Beispiel-Taschenbuch-Verl.", "1958", "2. Aufl.", 200),
        _marc(3, "Beispiel-Taschenbuch-Verl.", "1958", "3. Aufl.", 300)]


def _drei(wahl, **gelesen):
    return _bestimmen(Kataloge({("dnb", "jahr"): DREI}), wahl, jahr=1958, **gelesen)


@pytest.mark.parametrize("gelesen, index, gewaehlt", [
    ({"verlag": "Beispiel Taschenbuch Verlag"}, 0, None),  # ein anderer Verlag als gelesen
    # Zwei Auflagen desselben Verlags, sonst nichts gelesen: Das Modell darf keine davon nehmen
    ({"verlag": "Beispiel Taschenbuch Verlag"}, 1, None),
    ({"verlag": "Beispiel"}, 2, None),
    ({"verlag": "Anderer"}, 0, 0),
    ({"verlag": "Beispiel", "auflage": "3. Auflage"}, 1, None),
    ({"verlag": "Beispiel", "auflage": "3. Auflage"}, 2, 2),
    # Eine Reihe am Rücken, die kein Satz kennt: Sie schließt nichts aus, unterscheidet aber auch nichts
    ({"verlag": "folio"}, 0, None),
    ({}, 0, None),
    # Das Modell zweifelt: Auch ein einziger passender Verlag wird dann nicht genommen
    ({"verlag": "Anderer"}, None, None),
])
def test_wahl_gegen_den_verlag_gilt_nicht(gelesen, index, gewaehlt):
    ergebnis = _drei(Wahl(index), **gelesen)
    assert (len(ergebnis.kandidaten), ergebnis.gewaehlt) == (3, gewaehlt)
    # Verworfen wird auch die Begründung; sagt das Modell selbst „keine“, bleibt seine stehen
    assert (ergebnis.begruendung is None) == (gewaehlt is None and index is not None)


@pytest.mark.parametrize("da, gelesen, gewaehlt", [
    (["1958", "1972"], {}, None),
    (["1958", "1972"], {"jahr": 1972}, 1),
], ids=["ohne-jahr", "mit-jahr"])
def test_zwei_auflagen_entscheidet_erst_das_jahr(da, gelesen, gewaehlt):
    saetze = [_marc(n, "Beispiel", jahr) for n, jahr in enumerate(da)]
    ergebnis = _bestimmen(Kataloge({("dnb", "weit"): saetze}), Wahl(1), verlag="Beispiel", **gelesen)
    assert (ergebnis.gewaehlt, ergebnis.zu_fragen) == (gewaehlt, gewaehlt is None)
    assert (ergebnis.begruendung is None) == (gewaehlt is None)


def test_dieselbe_ausgabe_zweimal_ist_gewaehlt():
    saetze = [_marc(1, "Beispiel", "1958"), _marc(2, "Beispiel", "1958")]
    ergebnis = _bestimmen(Kataloge({("dnb", "weit"): saetze}), Wahl(1), verlag="Beispiel")
    assert (ergebnis.gewaehlt, ergebnis.zu_fragen) == (1, False)


def test_mit_isbn_waehlt_das_modell_wie_bisher():
    saetze = [_marc(1, "Beispiel", "1958"), _marc(2, "Beispiel", "1972")]
    ergebnis = _bestimmen(Kataloge({("dnb", "weit"): saetze}), Wahl(1), isbn="9783000000010")
    assert (ergebnis.gewaehlt, ergebnis.zu_fragen) == (1, False)


def _sicheres_buch_mit_zwei_auflagen(welt, index, isbn=None, seiten=None):
    # Ein Rücken auf zwei Fotos: Zwei gleiche Lesungen machen ihn auch ohne eindeutigen Treffer sicher
    doppelt = [x for x in welt.modell.ruecken.values() if x["titel"] == "Paper Harbours"]
    assert len(doppelt) == 2
    for lesung in doppelt:
        lesung["sprache"] = "de"  # Die gestellte DNB antwortet hier für das Buch
    zwei = [_marc(n, "Beispiel", jahr, seiten=seiten, titel=lesung["titel"], isbn=isbn)
            for n, jahr in enumerate(["1958", "1972"])]
    anderes, antworte = welt.kataloge, welt.modell.antworte

    def abruf(url):
        if "services.dnb.de" in url and _werte(url)["query"].split('"')[1] == lesung["titel"]:
            anderes.abrufe.append(url)
            return 200, _sru(zwei)
        return anderes(url)

    def waehlt_den_ersten(anfrage):
        if anfrage.aufgabe == "ausgabe_waehlen" and lesung["titel"] in anfrage.text:
            return {"index": index, "begruendung": "die neueste"}
        return antworte(anfrage)

    welt.modell.antworte = waehlt_den_ersten
    welt.lege_ab()
    welt.lauf(abruf=abruf)

    def eigene():
        """Je Exemplar die jüngste Meldung zu diesem Titel."""
        je = {z["kennung"]: json.loads(z["daten"])
              for z in sorted(welt.zeilen("rueckmeldungen"), key=lambda z: z["nummer"]) if z["art"] == "buch"}
        return [m for m in je.values() if m["titel"] == lesung["titel"]]

    return abruf, eigene


@pytest.mark.parametrize("index", [0, None], ids=["gleichwertig", "modell-sagt-keine"])
def test_auch_ein_sicher_gelesenes_buch_bekommt_dann_die_vorschlaege(welt, index):
    """Sonst stünde keine Ausgabe da und auch keine zur Wahl."""
    _, eigene = _sicheres_buch_mit_zwei_auflagen(welt, index)
    assert [(m["erkennung"], m["ausgabe"], len(m["vorschlaege"])) for m in eigene()] == [("sicher", None, 2)]


def test_eine_berichtigung_ohne_bestaetigte_ausgabe_laesst_die_wahl(welt):
    """Sonst verlöre das Buch seine Katalogangaben, und gefragt würde auch nicht."""
    abruf, eigene = _sicheres_buch_mit_zwei_auflagen(welt, 0)
    (vorher,) = eigene()
    welt.ereignis("angabe_korrigiert", {"exemplar": vorher["exemplar"], "feld": "verlag", "wert": "Berichtigt"})
    welt.lauf(abruf=abruf)
    (nachher,) = eigene()
    assert nachher["bestaetigt"] and nachher["vorschlaege"] == []
    assert (nachher["ausgabe"]["verlag"], nachher["ausgabe"]["erscheinungsjahr"]) == ("Berichtigt", 1958)


def test_das_modell_sieht_was_gelesen_ist():
    wahl = Wahl(1)
    _drei(wahl, verlag="Beispiel", auflage="2. Auflage")
    buch = wahl.texte[0]["buch"]
    assert (buch["erscheinungsjahr"], buch["auflage"]) == (1958, "2. Auflage")
    assert all("seiten" not in x for x in (buch, *wahl.texte[0]["ausgaben"]))


def test_ohne_gelesene_merkmale_bleibt_der_text_an_das_modell():
    wahl = Wahl(0)
    _bestimmen(Kataloge({("dnb", "weit"): DREI}), wahl)
    assert set(wahl.texte[0]["buch"]) == {"titel", "autor", "verlag", "sprache", "isbn"}
    assert all("seiten" not in a for a in wahl.texte[0]["ausgaben"])


# --- im Lauf ---

def test_im_lauf_zaehlen_jahr_und_verlag_von_den_seiten(welt):
    titel = "Die Schule der Nebel"
    welt.kataloge.buecher[titel] = {"titel": titel, "autor": "Erna Erfunden", "sprache": "de"}
    lege_buch_ab(welt, [
        ("vorderseite", seitenbild("vorne"), seite(titel=titel, sprache="de")),
        ("impressum", seitenbild("impressum"), seite(
            titel=titel, autoren=["Erna Erfunden"], verlag="Erfundener Verlag", erscheinungsjahr=1958,
            sprache="de")),
    ])
    welt.lauf()
    assert ("dnb", "jahr") in [_art(u) for u in welt.kataloge.abrufe]
    (e,) = welt.zeilen("exemplare")
    # Ohne Barcode bleibt es unsicher, und die App fragt
    assert e["erkennung"] == "unsicher" and e["ausgabe"]
    abrufe, aufrufe, abzug = len(welt.kataloge.abrufe), len(welt.modell.aufrufe), welt.abzug()
    welt.lauf()
    assert (len(welt.kataloge.abrufe), len(welt.modell.aufrufe)) == (abrufe, aufrufe)
    assert welt.abzug() == abzug


def test_im_lauf_steht_der_zusammengelegte_eintrag_in_den_tabellen(welt):
    abruf, eigene = _sicheres_buch_mit_zwei_auflagen(welt, 0, isbn="9783000000010", seiten=200)
    (meldung,) = eigene()
    ausgabe = meldung["ausgabe"]
    assert (ausgabe["isbn"], ausgabe["erscheinungsjahr"], ausgabe["auflage"]) == ("9783000000010", None, None)
    assert ausgabe["seiten"] == 200  # Leer bleibt nur, worin sich die Sätze widersprechen
    assert [z["erscheinungsjahr"] for z in welt.zeilen("ausgaben") if z["ausgabe"] == ausgabe["ausgabe"]] == [None]
    abzug = welt.abzug()
    welt.lauf(abruf=abruf)
    assert welt.abzug() == abzug
