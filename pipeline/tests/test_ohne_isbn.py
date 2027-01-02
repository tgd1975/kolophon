"""Bücher ohne ISBN: Jahr oder Verlag engen die Suche ein, der Verlag entscheidet (Issue 71). Alles ist erfunden."""
import json
from dataclasses import replace
from urllib.parse import parse_qs, urlsplit

import pytest

from hilfen import CONFIG, WURZEL, Speicher, Uhr, lege_buch_ab, seite, seitenbild
from kolophon_pipeline import ausgaben, konfiguration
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


def _marc(nummer, verlag=None, jahr=None, auflage=None, seiten=None, titel=TITEL):
    def feld(tag, ind2=" ", **unter):
        teile = "".join(f'<subfield code="{c}">{w}</subfield>' for c, w in unter.items() if w)
        return f'<datafield tag="{tag}" ind1=" " ind2="{ind2}">{teile}</datafield>'

    return ('<recordData><record xmlns="http://www.loc.gov/MARC21/slim">'
            f'<controlfield tag="001">{nummer}</controlfield>'
            f'<datafield tag="100" ind1="1" ind2=" "><subfield code="a">{AUTOR}, Erna</subfield></datafield>'
            + feld("245", a=titel) + feld("250", a=auflage) + feld("264", "1", b=verlag, c=jahr)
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
    _bestimmen(abruf, wahl, isbn="9783000000010", jahr=1958, verlag="Beispiel", auflage="3. Auflage", seiten=99)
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


# --- der Verlag entscheidet ---

DREI = [_marc(1, "Anderer Verlag", "1958"), _marc(2, "Beispiel-Taschenbuch-Verl.", "1958", "2. Aufl.", 200),
        _marc(3, "Beispiel-Taschenbuch-Verl.", "1958", "3. Aufl.", 300)]


def _drei(wahl, **gelesen):
    return _bestimmen(Kataloge({("dnb", "jahr"): DREI}), wahl, jahr=1958, **gelesen)


@pytest.mark.parametrize("gelesen, index, gewaehlt", [
    ({"verlag": "Beispiel Taschenbuch Verlag"}, 0, None),  # ein anderer Verlag als gelesen
    ({"verlag": "Beispiel Taschenbuch Verlag"}, 1, 1),
    ({"verlag": "Beispiel"}, 2, 2),
    ({"verlag": "Beispiel", "auflage": "3. Auflage"}, 1, None),
    ({"verlag": "Beispiel", "auflage": "3. Auflage"}, 2, 2),
    ({"verlag": "Beispiel", "seiten": 200}, 2, None),
    ({"verlag": "Beispiel", "seiten": 200}, 1, 1),
    # Eine Reihe am Rücken, die kein Satz kennt: Sie schließt nichts aus
    ({"verlag": "folio"}, 0, 0),
    ({}, 0, 0),
    # Das Modell zweifelt: Auch ein einziger passender Verlag wird dann nicht genommen
    ({"verlag": "Anderer"}, None, None),
])
def test_wahl_gegen_den_verlag_gilt_nicht(gelesen, index, gewaehlt):
    ergebnis = _drei(Wahl(index), **gelesen)
    assert (len(ergebnis.kandidaten), ergebnis.gewaehlt) == (3, gewaehlt)
    # Verworfen wird auch die Begründung; sagt das Modell selbst „keine“, bleibt seine stehen
    assert (ergebnis.begruendung is None) == (gewaehlt is None and index is not None)


def test_das_modell_sieht_was_gelesen_ist():
    wahl = Wahl(1)
    _drei(wahl, verlag="Beispiel", auflage="2. Auflage", seiten=200)
    buch, ausgaben_ = wahl.texte[0]["buch"], wahl.texte[0]["ausgaben"]
    assert (buch["erscheinungsjahr"], buch["auflage"], buch["seiten"]) == (1958, "2. Auflage", 200)
    assert [a.get("seiten") for a in ausgaben_] == [None, 200, 300]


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
