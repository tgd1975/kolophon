"""Zwei getrennt gelesene Wörter auch als eines suchen (Issue 42). Alles ist erfunden."""
import json
from collections import Counter
from urllib.parse import parse_qs, urlsplit

import pytest

from hilfen import CONFIG, WURZEL, Speicher, Uhr, Welt
from kolophon_pipeline import ausgaben, konfiguration
from kolophon_pipeline.kataloge import KatalogDienst
from kolophon_pipeline.tabellen import Tabellen

GELESEN, EINES = "Papier Garten", "PapierGarten"
AUTOR = "Fantasius"
RICHTIG = ("Papiergarten", "Fantasius, Aurelia")
AEHNLICH = ("Der Garten aus Papier", "Fantasius, Aurelia")


def _sru(saetze):
    return f'<searchRetrieveResponse xmlns="http://www.loc.gov/zing/srw/">{saetze}</searchRetrieveResponse>'


class Dnb:
    """`buecher`: je gesuchtem Titel die Sätze (245 $a, 100 $a). Mit `per=` zählt auch der Autor."""

    def __init__(self, buecher=None):
        self.buecher = buecher or {}
        self.anfragen: list[tuple[str, str, str | None]] = []  # quelle, titel, autor
        self.gestoert = lambda quelle, titel: False

    def __call__(self, url):
        teile = urlsplit(url)
        werte = {n: w[0] for n, w in parse_qs(teile.query).items()}
        # Keinen der beiden Kataloge gibt es zur ISBN
        if "isbn" in werte or werte.get("query", "").startswith("num="):
            return 200, '{"docs": []}' if "isbn" in werte else _sru("")
        if teile.netloc == "openlibrary.org":
            quelle, titel, autor = "openlibrary", werte.get("title"), werte.get("author")
        else:
            worte = werte["query"].split('"')
            quelle, titel, autor = "dnb", worte[1], worte[3] if "per=" in werte["query"] else None
        self.anfragen.append((quelle, titel, autor))
        if self.gestoert(quelle, titel):
            return 503, ""
        if quelle == "openlibrary":
            return 200, '{"docs": []}'
        saetze = "".join(
            '<recordData><record xmlns="http://www.loc.gov/MARC21/slim">'
            f'<controlfield tag="001">{name}-{verfasser}</controlfield>'
            f'<datafield tag="100" ind1="1" ind2=" "><subfield code="a">{verfasser}</subfield></datafield>'
            f'<datafield tag="245" ind1="1" ind2="0"><subfield code="a">{name}</subfield></datafield>'
            "</record></recordData>"
            for name, verfasser in self.buecher.get(titel, ())
            if autor is None or autor.split()[-1] in verfasser)
        return 200, _sru(saetze)

    def titel(self):
        """Die gesuchten Titel und Autoren der DNB, in der Reihenfolge der Anfragen."""
        return [(t, a) for q, t, a in self.anfragen if q == "dnb"]


def _konfig():
    return konfiguration.laden(CONFIG, WURZEL / "prompts")


def _dienst(abruf, speicher=None, **anders):
    return KatalogDienst(Tabellen(speicher or Speicher(), "probe"), _konfig().kataloge | anders, abruf,
                         Uhr(), schlaf=lambda s: None)


class Wahl:
    """Statt des Modells: nimmt immer den Platz `index` und merkt sich Eingabe und Text."""

    def __init__(self, index=0):
        self.index, self.eingaben, self.texte = index, [], []

    def __call__(self, eingabe, text, anzahl):
        self.eingaben.append(eingabe)
        self.texte.append(text)
        return type("Antwort", (), {"daten": {"index": self.index, "begruendung": "erfunden"}})()


def _bestimmen(dienst, titel=GELESEN, autor=AUTOR, wahl=None, hole=None, sprache="de", isbn=None):
    return ausgaben.bestimmen(
        dienst, hole or dienst.frage, wahl or Wahl(), titel=titel, autor=autor, verlag=None,
        sprache=sprache, isbn=isbn, grenzen=_konfig().ki["aufgaben"]["ausgabe_waehlen"])


def _titel_der(ergebnis):
    return [k["titel"] for k in ergebnis.kandidaten]


def test_findet_die_suche_nur_ein_aehnliches_buch_folgt_das_eine_wort():
    abruf, wahl = Dnb({GELESEN: [AEHNLICH], EINES: [RICHTIG]}), Wahl(0)
    ergebnis = _bestimmen(_dienst(abruf), wahl=wahl)
    assert abruf.titel() == [(GELESEN, AUTOR), (EINES, AUTOR)]
    # Beide stehen zur Wahl, das passende vorne; das Gelesene bleibt, wie es ist
    assert _titel_der(ergebnis) == [RICHTIG[0], AEHNLICH[0]]
    assert (ergebnis.gewaehlt, ergebnis.locker, ergebnis.abfrage) == (0, True, "beantwortet")
    assert json.loads(wahl.texte[0])["buch"]["titel"] == GELESEN
    # Jeder Vorschlag nennt die Antwort, aus der er stammt
    assert len(set(ergebnis.katalogantworten)) == 2 == len(ergebnis.katalogantworten)


def test_findet_die_suche_nichts_folgt_das_eine_wort():
    abruf = Dnb({EINES: [RICHTIG]})
    ergebnis = _bestimmen(_dienst(abruf))
    assert abruf.titel() == [(GELESEN, AUTOR), (GELESEN, None), (EINES, AUTOR)]
    assert _titel_der(ergebnis) == [RICHTIG[0]] and ergebnis.locker


FREMD = (GELESEN, "Erfunden, Bert")


@pytest.mark.parametrize("unter_getrennt, anderes, davor", [
    ([], [], [(GELESEN, AUTOR), (GELESEN, None)]),
    # „Mit Nachnamen“ findet nur ein anderes Buch: Dann folgt „ohne Autor“ nicht mehr
    ([AEHNLICH], [AEHNLICH[0]], [(GELESEN, AUTOR)]),
    ([FREMD], [FREMD[0]], [(GELESEN, AUTOR), (GELESEN, None)]),
], ids=["nichts", "anderes-mit-nachnamen", "anderes-ohne-autor"])
def test_mit_vornamen_am_ruecken_folgt_das_eine_wort(unter_getrennt, anderes, davor):
    """Mit der ausgelieferten Konfiguration, auch wenn schon beide lockereren Suchen liefen."""
    class NurNachname(Dnb):
        """Den Vornamen kennt der Katalog nicht: Die genaue Suche findet nichts."""

        def __call__(self, url):
            antwort = super().__call__(url)
            return (200, _sru("")) if "Aurelia" in url and "openlibrary" not in url else antwort

    abruf, wahl = NurNachname({GELESEN: unter_getrennt, EINES: [RICHTIG]}), Wahl(0)
    ergebnis = _bestimmen(_dienst(abruf), autor="Aurelia Fantasius", wahl=wahl)
    assert abruf.titel() == [(GELESEN, "Aurelia Fantasius"), *davor, (EINES, AUTOR)]
    assert _titel_der(ergebnis) == [RICHTIG[0], *anderes]
    assert len(wahl.texte) == 1 and ergebnis.gewaehlt == 0 and ergebnis.abfrage == "beantwortet"


@pytest.mark.parametrize("isbn", [None, "9783000000010"], ids=["ohne-isbn", "isbn-unbekannt"])
def test_auch_der_einzige_treffer_gilt_nie_ohne_wahl(isbn):
    wahl = Wahl(None)
    ergebnis = _bestimmen(_dienst(Dnb({EINES: [RICHTIG]})), wahl=wahl, isbn=isbn)
    assert len(wahl.texte) == 1 and len(ergebnis.kandidaten) == 1 and ergebnis.gewaehlt is None


@pytest.mark.parametrize("passend", [GELESEN, "Papiergarten", "Der Papier-Garten", "Papier Garten : Roman"])
def test_mit_passendem_treffer_bleibt_alles_wie_bisher(passend):
    abruf, wahl = Dnb({GELESEN: [(passend, RICHTIG[1])], EINES: [RICHTIG]}), Wahl(0)
    ergebnis = _bestimmen(_dienst(abruf), wahl=wahl)
    assert abruf.titel() == [(GELESEN, AUTOR)]
    assert (ergebnis.locker, ergebnis.gewaehlt) == (False, 0)
    # Zeichen für Zeichen: Die Prüfsumme des Texts ist die Eingabe der gespeicherten Wahl
    assert wahl.texte == [
        '{"ausgaben":[{"auflage":null,"autoren":["Fantasius, Aurelia"],"erscheinungsjahr":null,"isbn":null,'
        f'"sprache":null,"titel":"{passend}","verlag":null}}],"buch":{{"autor":"Fantasius","isbn":null,'
        '"sprache":"de","titel":"Papier Garten","verlag":null}}']


def test_ein_passender_lockerer_treffer_braucht_das_eine_wort_nicht():
    abruf = Dnb({GELESEN: [(GELESEN, "Fantasius, Aurelia")]})
    ergebnis = _bestimmen(_dienst(abruf), autor="Aurelia Fantasius (Hg.)")
    assert (GELESEN, None) not in abruf.titel() and EINES not in {t for t, _ in abruf.titel()}
    assert ergebnis.locker and ergebnis.gewaehlt == 0


def test_derselbe_titel_von_einem_anderen_autor_genuegt_nicht():
    abruf = Dnb({GELESEN: [(GELESEN, "Erfunden, Bert")], EINES: [RICHTIG]})
    # Mit Autor findet die DNB nichts, ohne ihn nur das fremde Buch
    ergebnis = _bestimmen(_dienst(abruf))
    assert abruf.titel() == [(GELESEN, AUTOR), (GELESEN, None), (EINES, AUTOR)]
    assert _titel_der(ergebnis) == [RICHTIG[0], GELESEN]


def test_findet_das_eine_wort_nichts_bleiben_treffer_und_wahltext():
    vorher, nachher = Wahl(None), Wahl(None)
    abruf = Dnb({GELESEN: [AEHNLICH]})
    alt = _bestimmen(_dienst(Dnb({GELESEN: [AEHNLICH]}), fassungen_hoechstens=0), wahl=vorher)
    neu = _bestimmen(_dienst(abruf), wahl=nachher)
    assert abruf.titel() == [(GELESEN, AUTOR), (EINES, AUTOR)]
    assert (neu, nachher.eingaben, nachher.texte) == (alt, vorher.eingaben, vorher.texte)
    assert not neu.locker


@pytest.mark.parametrize("titel, sprache", [
    (GELESEN, "en"), (GELESEN, None), ("Garten aus Papier", "de"), ("Papiergarten", "de"),
])
def test_sonst_wird_nicht_zusammengeschrieben(titel, sprache):
    abruf = Dnb()
    _bestimmen(_dienst(abruf), titel, sprache=sprache, isbn=None)
    assert {t for _, t, _ in abruf.anfragen} == {titel}


def test_die_sprache_der_isbn_allein_genuegt_nicht():
    abruf = Dnb()
    _bestimmen(_dienst(abruf), sprache=None, isbn="9783000000010")
    assert EINES not in {t for _, t, _ in abruf.anfragen}


@pytest.mark.parametrize("hoechstens, erwartet", [
    (0, [(GELESEN, "Aurelia Fantasius")]),
    (1, [(GELESEN, "Aurelia Fantasius"), (GELESEN, AUTOR)]),
    (2, [(GELESEN, "Aurelia Fantasius"), (GELESEN, AUTOR), (GELESEN, None)]),
    (3, [(GELESEN, "Aurelia Fantasius"), (GELESEN, AUTOR), (GELESEN, None), (EINES, AUTOR)]),
])
def test_das_eine_wort_zaehlt_zu_den_erlaubten_fassungen(hoechstens, erwartet):
    abruf = Dnb()
    _bestimmen(_dienst(abruf, fassungen_hoechstens=hoechstens), autor="Aurelia Fantasius")
    assert abruf.titel() == erwartet


@pytest.mark.parametrize("hoechstens, gesucht", [(0, False), (1, True)])
def test_nach_einem_aehnlichen_treffer_ist_es_die_erste_fassung(hoechstens, gesucht):
    abruf = Dnb({GELESEN: [AEHNLICH]})
    _bestimmen(_dienst(abruf, fassungen_hoechstens=hoechstens), autor="Aurelia Fantasius")
    assert ((EINES, AUTOR) in abruf.titel()) == gesucht


def test_zweiter_lauf_fragt_keinen_katalog_und_stellt_dieselbe_frage():
    abruf, speicher = Dnb({GELESEN: [AEHNLICH], EINES: [RICHTIG]}), Speicher()
    erste, zweite = Wahl(), Wahl()
    dienst = _dienst(abruf, speicher)
    ergebnis = _bestimmen(dienst, wahl=erste)
    dienst.spuelen()
    anfragen = len(abruf.anfragen)
    for hole in ("frage", "gespeichert"):
        wieder = _dienst(abruf, speicher)
        assert _bestimmen(wieder, wahl=zweite, hole=getattr(wieder, hole)) == ergebnis
    assert len(abruf.anfragen) == anfragen
    assert zweite.eingaben == erste.eingaben * 2


def test_faellt_der_katalog_beim_einen_wort_aus_macht_der_naechste_lauf_dort_weiter():
    abruf, speicher = Dnb({GELESEN: [AEHNLICH], EINES: [RICHTIG]}), Speicher()
    abruf.gestoert = lambda quelle, titel: titel == EINES
    dienst = _dienst(abruf, speicher)
    ergebnis = _bestimmen(dienst)
    dienst.spuelen()
    assert (ergebnis.abfrage, _titel_der(ergebnis), ergebnis.locker) == ("offen", [AEHNLICH[0]], False)

    abruf.gestoert = lambda *a: False
    anfragen = len(abruf.anfragen)
    ergebnis = _bestimmen(_dienst(abruf, speicher))
    assert {t for _, t, _ in abruf.anfragen[anfragen:]} == {EINES}
    assert (ergebnis.abfrage, _titel_der(ergebnis)) == ("beantwortet", [RICHTIG[0], AEHNLICH[0]])


def test_faellt_schon_die_genaue_suche_aus_wird_nicht_zusammengeschrieben():
    abruf = Dnb({GELESEN: [AEHNLICH]})
    abruf.gestoert = lambda quelle, titel: quelle == "dnb"
    _bestimmen(_dienst(abruf))
    assert EINES not in {t for _, t, _ in abruf.anfragen}


def test_es_bleiben_hoechstens_so_viele_vorschlaege_wie_treffer():
    hoechstens = _konfig().kataloge["treffer_hoechstens"]
    aehnliche = [(f"Garten aus Papier {n}", RICHTIG[1]) for n in range(1, hoechstens + 1)]
    weitere = [(f"Papiergarten und Beete {n}", RICHTIG[1]) for n in range(1, hoechstens)]
    abruf = Dnb({GELESEN: aehnliche, EINES: [*weitere, RICHTIG]})
    ergebnis = _bestimmen(_dienst(abruf))
    # Zuerst die mit dem gelesenen Titel, dann die bisherigen, dann die übrigen
    assert _titel_der(ergebnis) == [RICHTIG[0], *(t for t, _ in aehnliche[:-1])]
    assert ergebnis.weitere


# --- im ganzen Lauf ---


def test_im_lauf_bleibt_der_gelesene_titel_und_der_zweite_lauf_fragt_nichts(welt: Welt):
    lesungen = [x for x in welt.modell.ruecken.values() if x["titel"] and x["sprache"] == "de"]
    je_titel = Counter(x["titel"] for x in lesungen)
    lesung = next(x for x in lesungen if je_titel[x["titel"]] == 1)
    lesung["titel"] = GELESEN
    welt.kataloge.buecher[EINES] = {"titel": EINES, "autor": lesung["autor"], "sprache": "de"}
    antworte = welt.modell.antworte

    def waehlt_den_ersten(anfrage):
        if anfrage.aufgabe == "ausgabe_waehlen" and GELESEN in anfrage.text:
            return {"index": 0, "begruendung": "erfunden"}
        return antworte(anfrage)

    welt.modell.antworte = waehlt_den_ersten
    welt.lege_ab()
    welt.lauf()
    (e,) = [e for e in welt.zeilen("exemplare") if e["gelesen_titel"] == GELESEN]
    (v,) = [v for v in welt.zeilen("vorschlaege") if v["exemplar"] == e["exemplar"]]
    assert v["gewaehlt"] and e["ausgabe"] == v["ausgabe"] and e["erkennung"] == "unsicher"
    (antwort,) = [a for a in welt.zeilen("katalogantworten")
                  if a["katalogantwort"] == v["katalogantwort"]]
    assert EINES in antwort["anfrage"]
    abrufe, aufrufe, abzug = len(welt.kataloge.abrufe), len(welt.modell.aufrufe), welt.abzug()

    welt.lauf()
    assert (len(welt.kataloge.abrufe), len(welt.modell.aufrufe)) == (abrufe, aufrufe)
    assert welt.abzug() == abzug
