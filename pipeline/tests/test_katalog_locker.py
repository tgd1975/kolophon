"""Findet die genaue Suche nichts, folgen lockerere Fassungen (Issue 35). Alles ist erfunden."""
import json
from collections import Counter
from urllib.parse import parse_qs, urlsplit

import pytest

from hilfen import CONFIG, WURZEL, Speicher, Uhr, Welt, lege_buch_ab, seite, seitenbild
from kolophon_pipeline import ausgaben, konfiguration
from kolophon_pipeline.kataloge import KatalogDienst, vorhandene
from kolophon_pipeline.kataloge.basis import Suche
from kolophon_pipeline.modell import ModellNichtErreichbar
from kolophon_pipeline.tabellen import Tabellen

LEERES_SRU = '<searchRetrieveResponse xmlns="http://www.loc.gov/zing/srw/"/>'
TITEL, AUTOR = "Die Gezeiten der Papierstadt", "Fantasius"


class Katalog:
    """Kennt ein Buch in Open Library und findet es nur, wenn Titel und Autor genau passen."""

    def __init__(self, titel=TITEL, autor=AUTOR, anzahl=1):
        self.titel, self.autor, self.anzahl = titel, autor, anzahl
        self.anfragen: list[tuple[str, str | None, str | None]] = []  # quelle, titel, autor
        self.urls: list[str] = []
        self.gestoert = lambda quelle, titel, autor: False

    def __call__(self, url):
        teile = urlsplit(url)
        werte = {n: w[0] for n, w in parse_qs(teile.query).items()}
        self.urls.append(url)
        if teile.netloc != "openlibrary.org":
            quelle = "dnb"
            titel = werte["query"].split('"')[1]
            autor = werte["query"].split('"')[3] if "per=" in werte["query"] else None
        else:
            quelle, titel, autor = "openlibrary", werte.get("title"), werte.get("author")
        self.anfragen.append((quelle, titel, autor))
        if self.gestoert(quelle, titel, autor):
            return 503, ""
        if quelle == "dnb":
            return 200, LEERES_SRU
        if titel != self.titel or (autor is not None and autor != self.autor):
            return 200, '{"docs": []}'
        return 200, json.dumps({"docs": [
            {"title": titel, "editions": {"docs": [{"key": f"/books/OL{n}M", "title": titel}]}}
            for n in range(1, self.anzahl + 1)]})


def _konfig():
    return konfiguration.laden(CONFIG, WURZEL / "prompts")


def _dienst(abruf, speicher=None, **anders):
    konfig = _konfig()
    return KatalogDienst(Tabellen(speicher or Speicher(), "probe"), konfig.kataloge | anders, abruf,
                         Uhr(), schlaf=lambda s: None)


class Wahl:
    """Statt des Modells: nimmt immer den Platz `index` und merkt sich, was es gesehen hat."""

    def __init__(self, index=0, antwortet=True):
        self.index, self.antwortet, self.texte = index, antwortet, []

    def __call__(self, eingabe, text, anzahl):
        self.texte.append(json.loads(text))
        if not self.antwortet:
            return None
        return type("Antwort", (), {"daten": {"index": self.index, "begruendung": "erfunden"}})()


def _bestimmen(dienst, titel=TITEL, autor=AUTOR, wahl=None, hole=None, sprache="en", isbn=None):
    return ausgaben.bestimmen(
        dienst, hole or dienst.frage, wahl or Wahl(), titel=titel, autor=autor, verlag=None,
        sprache=sprache, isbn=isbn, grenzen=_konfig().ki["aufgaben"]["ausgabe_waehlen"])


@pytest.mark.parametrize("titel, autor", [
    (f"{TITEL} 2. Band", "Aurelia Fantasius"),
    (f"2. Bd. {TITEL}", AUTOR),
    (TITEL, "Aurelia Fantasius (Hg.)"),
    (TITEL, "Fantasius/Erfunden"),
    (TITEL, "Aurelia Fantasius · Bert Erfunden"),
    (f"{TITEL} / The Tides of the Paper City", "Aurelia Fantasius"),
    (f"{TITEL} – Eine Reise", AUTOR),
    (TITEL, "Erfundener Verlag"),
], ids=["band-hinten", "band-vorne", "herausgeber", "zwei-mit-strich", "zwei-mit-punkt",
        "zweisprachig", "untertitel", "autor-ist-keiner"])
def test_die_faelle_aus_dem_pilot_finden_jetzt_etwas(titel, autor):
    abruf = Katalog()
    ergebnis = _bestimmen(_dienst(abruf), titel, autor)
    assert [k["titel"] for k in ergebnis.kandidaten] == [TITEL]
    assert ergebnis.abfrage == "beantwortet" and ergebnis.locker
    assert abruf.anfragen[0] == ("openlibrary", titel, autor), "die genaue Suche kommt zuerst"


def test_eine_suche_mit_treffer_bleibt_wie_bisher():
    abruf = Katalog(autor="Aurelia Fantasius")
    ergebnis = _bestimmen(_dienst(abruf), autor="Aurelia Fantasius")
    # Unveränderte Adresse: Schon gespeicherte Antworten gelten weiter
    assert abruf.urls == [
        "https://openlibrary.org/search.json?title=Die+Gezeiten+der+Papierstadt&author=Aurelia+Fantasius"
        "&limit=5&fields=key%2Ctitle%2Cauthor_name%2Ceditions%2Ceditions.key%2Ceditions.title"
        "%2Ceditions.publisher%2Ceditions.publish_date%2Ceditions.isbn%2Ceditions.language"]
    assert (ergebnis.locker, ergebnis.treffer, ergebnis.gewaehlt) == (False, 1, 0)


@pytest.mark.parametrize("hoechstens, je_katalog", [(0, 1), (1, 2), (2, 3), (9, 3)])
def test_die_zahl_der_abfragen_steht_in_config(hoechstens, je_katalog):
    abruf = Katalog(titel="nichts")
    ergebnis = _bestimmen(_dienst(abruf, fassungen_hoechstens=hoechstens),
                          f"{TITEL} 2. Band", "Aurelia Fantasius", sprache="de")
    assert len(abruf.anfragen) == 2 * je_katalog
    assert (ergebnis.abfrage, ergebnis.kandidaten, ergebnis.treffer) == ("beantwortet", (), 0)
    assert _konfig().kataloge["fassungen_hoechstens"] == 2


def test_vom_genauen_zum_lockeren_jede_durch_alle_kataloge():
    abruf = Katalog(titel="nichts")
    _bestimmen(_dienst(abruf), f"{TITEL} 2. Band", "Aurelia Fantasius", sprache="de")
    stufen = [(f"{TITEL} 2. Band", "Aurelia Fantasius"), (TITEL, AUTOR), (TITEL, None)]
    assert abruf.anfragen == [(q, t, a) for t, a in stufen for q in ("dnb", "openlibrary")]


def test_tagesgrenze_gilt_auch_fuer_fassungen():
    abruf, speicher = Katalog(), Speicher()
    abruf.gestoert = lambda quelle, titel, autor: autor == AUTOR
    for _ in range(5):
        dienst = _dienst(abruf, speicher)
        _bestimmen(dienst, autor="Aurelia Fantasius (Hg.)")
        dienst.spuelen()
    assert [a for *_, a in abruf.anfragen] == ["Aurelia Fantasius (Hg.)"] + [AUTOR] * 3


def test_ausfall_mitten_in_den_fassungen_bleibt_offen_und_geht_spaeter_weiter():
    abruf, speicher = Katalog(autor="keiner"), Speicher()
    abruf.gestoert = lambda quelle, titel, autor: autor == AUTOR
    dienst = _dienst(abruf, speicher)
    ergebnis = _bestimmen(dienst, autor="Aurelia Fantasius (Hg.)")
    dienst.spuelen()
    assert (ergebnis.abfrage, ergebnis.kandidaten, ergebnis.treffer) == ("offen", (), None)
    # Die Fassung mit Nachnamen samt Wiederholung, danach keine lockerere mehr
    assert [a for *_, a in abruf.anfragen] == ["Aurelia Fantasius (Hg.)", AUTOR, AUTOR]

    abruf.gestoert = lambda *a: False
    dienst = _dienst(abruf, speicher)
    ergebnis = _bestimmen(dienst, autor="Aurelia Fantasius (Hg.)")
    dienst.spuelen()
    # Die genaue Suche ist gespeichert; neu sind nur die beiden Fassungen
    assert [a for *_, a in abruf.anfragen[3:]] == [AUTOR, None]
    assert ergebnis.abfrage == "beantwortet" and ergebnis.kandidaten

    wieder = _dienst(None, speicher)
    assert _bestimmen(wieder, autor="Aurelia Fantasius (Hg.)", hole=wieder.gespeichert) == ergebnis


def test_faellt_die_genaue_suche_teilweise_aus_wird_nicht_gelockert():
    abruf = Katalog()
    abruf.gestoert = lambda quelle, titel, autor: quelle == "dnb"
    ergebnis = _bestimmen(_dienst(abruf), autor="Aurelia Fantasius (Hg.)", sprache="de")
    assert ergebnis.abfrage == "offen"
    assert {a for *_, a in abruf.anfragen} == {"Aurelia Fantasius (Hg.)"}


def test_ein_lockerer_treffer_gilt_nie_ohne_wahl():
    """Auch nicht der einzige, und auch nicht, wenn zuvor nach der ISBN gesucht wurde."""
    wahl = Wahl(index=None)
    ergebnis = _bestimmen(_dienst(Katalog()), autor="Aurelia Fantasius (Hg.)", wahl=wahl,
                          isbn="9783000000010")
    assert len(wahl.texte) == 1 and len(ergebnis.kandidaten) == 1 and ergebnis.gewaehlt is None


def test_die_wahl_sieht_das_ganze_gelesene():
    wahl = Wahl()
    _bestimmen(_dienst(Katalog()), f"{TITEL} 2. Band", "Aurelia Fantasius (Hg.)", wahl=wahl)
    buch = wahl.texte[0]["buch"]
    assert (buch["titel"], buch["autor"]) == (f"{TITEL} 2. Band", "Aurelia Fantasius (Hg.)")


@pytest.mark.parametrize("anzahl, autor, index, treffer", [
    # Mit Autor gefunden und gewählt: so viele Ausgaben dieses Buchs
    (1, "Aurelia Fantasius (Hg.)", 0, 1),
    (3, "Aurelia Fantasius (Hg.)", 0, 3),
    # Ohne Autor gefunden: dieselbe Regel wie mit
    (1, "Erfundener Verlag", 0, 1),
    (3, "Erfundener Verlag", 0, 3),
    # Nichts davon ist dieses Buch: wie bisher nicht gefunden
    (3, "Aurelia Fantasius (Hg.)", None, 0),
    (3, "Erfundener Verlag", None, 0),
])
def test_treffer_nach_lockerer_suche(anzahl, autor, index, treffer):
    ergebnis = _bestimmen(_dienst(Katalog(anzahl=anzahl)), autor=autor, wahl=Wahl(index))
    assert len(ergebnis.kandidaten) == anzahl and ergebnis.treffer == treffer


def test_nach_lockerer_suche_zaehlt_nur_dasselbe_buch():
    """Sonst machte ein fremdes Buch mit demselben Titel das gewählte „häufig“."""
    autoren = iter([["Aurelia Fantasius"], ["Fantasius, Aurelia"], ["Bert Erfunden"]])
    katalog = Katalog(anzahl=3)

    def mit_autoren(url):
        status, roh = katalog(url)
        daten = json.loads(roh) if roh else {"docs": []}
        for werk in daten["docs"]:
            werk["author_name"] = next(autoren)
        return status, json.dumps(daten)

    ergebnis = _bestimmen(_dienst(mit_autoren), autor="Erfundener Verlag")
    assert len(ergebnis.kandidaten) == 3 and ergebnis.treffer == 2


def test_faellt_in_der_lockeren_suche_ein_katalog_aus_bleiben_die_treffer_leer():
    abruf = Katalog()
    abruf.gestoert = lambda quelle, titel, autor: quelle == "dnb" and autor == AUTOR
    ergebnis = _bestimmen(_dienst(abruf), autor="Aurelia Fantasius (Hg.)", sprache="de")
    assert (ergebnis.abfrage, ergebnis.treffer, ergebnis.gewaehlt, ergebnis.locker) == (
        "offen", None, 0, True)


_FELDER = ("&limit=5&fields=key%2Ctitle%2Cauthor_name%2Ceditions%2Ceditions.key%2Ceditions.title"
           "%2Ceditions.publisher%2Ceditions.publish_date%2Ceditions.isbn%2Ceditions.language")
_DNB = "https://services.dnb.de/sru/dnb?version=1.1&operation=searchRetrieve&query="
_DNB_ENDE = "&recordSchema=MARC21-xml&maximumRecords=5"
_BNF = "https://catalogue.bnf.fr/api/SRU?version=1.2&operation=searchRetrieve&query="
_BNF_ENDE = "&recordSchema=dublincore&maximumRecords=5"
_OL = "https://openlibrary.org/search.json?"


@pytest.mark.parametrize("suche, dnb, bnf, ol", [
    (Suche(titel="Die Flut: wohin? *", autor="Aurelia Fantasius (Hg.)"),
     "tit%3D%22Die+Flut%3A+wohin%3F+%2A%22+and+per%3D%22Aurelia+Fantasius+%28Hg.%29%22+and+mat%3Dbooks",
     "bib.title+all+%22Die+Flut%3A+wohin%3F+%2A%22+and+bib.author+all+%22Aurelia+Fantasius+%28Hg.%29%22",
     "title=Die+Flut%3A+wohin%3F+%2A&author=Aurelia+Fantasius+%28Hg.%29"),
    (Suche(titel="Die Flut 2. Band"),
     "tit%3D%22Die+Flut+2.+Band%22+and+mat%3Dbooks", "bib.title+all+%22Die+Flut+2.+Band%22",
     "title=Die+Flut+2.+Band"),
    (Suche(isbn="9783000000010"),
     "num%3D9783000000010", "bib.isbn+all+%229783000000010%22", "isbn=9783000000010"),
], ids=["titel-und-autor", "nur-titel", "isbn"])
def test_die_adressen_der_genauen_suche_bleiben(suche, dnb, bnf, ol):
    """Die Adresse ist der Schlüssel der gespeicherten Antworten."""
    kataloge = vorhandene()
    assert kataloge["dnb"].url(suche, 5) == _DNB + dnb + _DNB_ENDE
    assert kataloge["bnf"].url(suche, 5) == _BNF + bnf + _BNF_ENDE
    assert kataloge["openlibrary"].url(suche, 5) == _OL + ol + _FELDER


def test_solange_die_wahl_aussteht_bleiben_die_treffer_leer():
    """Sonst entstünde ein Grund „selten“, der nie mehr verschwindet."""
    ergebnis = _bestimmen(_dienst(Katalog()), autor="Aurelia Fantasius (Hg.)",
                          wahl=Wahl(antwortet=False))
    assert ergebnis.kandidaten and ergebnis.treffer is None


# --- mehrere Bände ---


class Dnb:
    """Die DNB findet die Bände nur unter dem Titel ohne Bandangabe. `baende`: (245 $n, 245 $p)."""

    def __init__(self, *baende, titel=TITEL, satz_titel=None, untertitel=()):
        self.baende, self.titel, self.satz_titel = baende, titel, satz_titel or titel
        self.untertitel = untertitel  # 245 $b je Satz

    def __call__(self, url):
        abfrage = parse_qs(urlsplit(url).query).get("query", [""])[0]
        if f'tit="{self.titel}"' not in abfrage:
            return (200, '{"docs": []}') if "openlibrary" in url else (200, LEERES_SRU)
        saetze = "".join(
            '<recordData><record xmlns="http://www.loc.gov/MARC21/slim">'
            f'<controlfield tag="001">{nummer}</controlfield>'
            f'<datafield tag="245" ind1="1" ind2="0"><subfield code="a">{self.satz_titel}</subfield>'
            + (f'<subfield code="b">{self.untertitel[nummer - 1]}</subfield>' if self.untertitel else "")
            + (f'<subfield code="n">{n}</subfield>' if n else "")
            + (f'<subfield code="p">{p}</subfield>' if p else "")
            + '</datafield><datafield tag="490" ind1="0" ind2=" ">'
            '<subfield code="a">Erfundene Reihe</subfield><subfield code="v">17</subfield></datafield>'
            "</record></recordData>"
            for nummer, (n, p) in enumerate(self.baende, 1))
        return 200, f'<searchRetrieveResponse xmlns="http://www.loc.gov/zing/srw/">{saetze}</searchRetrieveResponse>'


def _baende(wahl, *baende, titel=f"{TITEL} 2. Band"):
    return _bestimmen(_dienst(Dnb(*baende)), titel, wahl=wahl, sprache="de")


def test_nach_lockerer_suche_sieht_das_modell_die_baende():
    wahl = Wahl(index=1)
    ergebnis = _baende(wahl, ("Band 1", "Die Ebbe"), ("Band 2", None))
    erste, zweite = wahl.texte[0]["ausgaben"]
    assert (erste["band"], zweite["band"]) == ("Band 1, Die Ebbe", "Band 2")
    assert erste["reihe"] == "Erfundene Reihe ; 17"
    # Band 1 ist ein anderes Buch als das gewählte: Er zählt nicht mit
    assert (ergebnis.gewaehlt, ergebnis.treffer, ergebnis.begruendung) == (1, 1, "erfunden")


def test_der_text_der_genauen_suche_bleibt_zeichen_fuer_zeichen():
    """Sonst gälten gespeicherte Wahlen nicht mehr: Ihre Eingabe ist die Prüfsumme des Texts."""
    texte = []
    _bestimmen(_dienst(Dnb(("Band 2", "Die Flut"), titel="Die Papierstadt", untertitel=("Roman",))),
               "Die Papierstadt",
               wahl=lambda eingabe, text, anzahl: texte.append(text), sprache="de")
    assert texte == [
        '{"ausgaben":[{"auflage":null,"autoren":[],"erscheinungsjahr":null,"isbn":null,"sprache":null,'
        '"titel":"Die Papierstadt","verlag":null}],"buch":{"autor":"Fantasius","isbn":null,"sprache":"de",'
        '"titel":"Die Papierstadt","verlag":null}}']


def test_ein_anderer_untertitel_ist_ein_anderes_werk():
    dnb = Dnb((None, None), (None, None), (None, None),
              untertitel=("Ein Seestück", "Ein Kammerspiel", "Ein Seestück"))
    wahl = Wahl()
    ergebnis = _bestimmen(_dienst(dnb), f"{TITEL} 2. Band", wahl=wahl, sprache="de")
    assert [a["untertitel"] for a in wahl.texte[0]["ausgaben"]] == [
        "Ein Seestück", "Ein Kammerspiel", "Ein Seestück"]
    assert ergebnis.treffer == 2
    assert all("untertitel" not in z for z in ergebnis.kandidaten)


def test_die_zeilen_der_ausgaben_bleiben_wie_im_vertrag():
    """Die Bandzählung geht nur an das Modell: `band` ist die Nummer in der Reihe."""
    ergebnis = _baende(Wahl(), ("Band 2", "Die Flut"))
    vertrag = json.loads((WURZEL / "contracts" / "tabellen" / "ausgaben.json").read_text("utf-8"))
    (z,) = ergebnis.kandidaten
    assert set(z) == {s["name"] for s in vertrag["spalten"]}
    assert (z["reihe"], z["band"], z["titel"]) == ("Erfundene Reihe", "17", TITEL)


def test_ein_anderer_band_als_gelesen_gilt_nicht_als_bestimmt():
    ergebnis = _baende(Wahl(index=0), ("Band 1", None), ("Band 3", None))
    assert len(ergebnis.kandidaten) == 2
    assert (ergebnis.gewaehlt, ergebnis.begruendung, ergebnis.treffer) == (None, None, 0)


def test_heisst_die_reihe_wie_das_werk_zaehlt_ihre_nummer():
    """So verzeichnet die DNB viele mehrbändige Werke: 490 $a das Werk, $v „Band 6“."""
    dnb = Dnb((None, None))
    original = dnb.__call__

    def als_reihe(url):
        status, roh = original(url)
        return status, roh.replace("Erfundene Reihe", TITEL).replace(">17<", ">Band 6<")

    ergebnis = _bestimmen(_dienst(als_reihe), f"{TITEL} 2. Band", wahl=Wahl(), sprache="de")
    assert ergebnis.kandidaten and ergebnis.gewaehlt is None


def test_ohne_bandzaehlung_der_ausgabe_bleibt_die_wahl_beim_modell():
    # Die 17 der Verlagsreihe ist keine Bandzählung des Werks
    assert _baende(Wahl(), (None, None)).gewaehlt == 0


def test_die_genaue_suche_prueft_keine_baende():
    """Sie bleibt, wie sie war: Was sie findet, entscheidet allein das Modell."""
    titel = f"{TITEL} 2. Band"
    ergebnis = _bestimmen(_dienst(Dnb(("Band 1", None), titel=titel)), titel, wahl=Wahl(), sprache="de")
    assert (ergebnis.locker, ergebnis.gewaehlt, ergebnis.treffer) == (False, 0, 1)


def test_auch_der_band_im_titel_der_ausgabe_zaehlt():
    dnb = Dnb((None, None), satz_titel=f"{TITEL} Band 1")
    ergebnis = _bestimmen(_dienst(dnb), f"{TITEL} 2. Band", wahl=Wahl(), sprache="de")
    assert ergebnis.kandidaten and ergebnis.gewaehlt is None


@pytest.mark.parametrize("index, gewaehlt, treffer", [(0, None, 0), (1, 1, 1)])
def test_baende_wie_die_bnf_sie_im_titel_nennt(index, gewaehlt, treffer):
    titel = "Les marées imaginées"

    def bnf(url):
        if f'bib.title all "{titel}"' not in parse_qs(urlsplit(url).query).get("query", [""])[0]:
            return 200, '{"docs": []}' if "openlibrary" in url else LEERES_SRU
        daten = "".join(
            '<srw:recordData><dc xmlns:dc="http://purl.org/dc/elements/1.1/">'
            f"<dc:identifier>https://catalogue.bnf.fr/ark:/12148/cb{n}</dc:identifier>"
            f"<dc:title>{titel}. {n}, {teil}</dc:title></dc></srw:recordData>"
            for n, teil in ((1, "Le flux"), (2, "Le reflux")))
        return 200, (f'<srw:searchRetrieveResponse xmlns:srw="http://www.loc.gov/zing/srw/">{daten}'
                     "</srw:searchRetrieveResponse>")

    ergebnis = _bestimmen(_dienst(bnf), f"{titel} Tome 2", wahl=Wahl(index), sprache="fr")
    assert (ergebnis.gewaehlt, ergebnis.treffer) == (gewaehlt, treffer)


def test_der_text_mit_baenden_bleibt_unter_der_token_grenze():
    konfig, lang = _konfig(), "ü" * 500
    anzahl = konfig.kataloge["treffer_hoechstens"]
    z = {"autoren": [lang] * 100, "titel": lang, "verlag": lang, "auflage": lang, "reihe": lang,
         "band": lang, "erscheinungsjahr": 1999, "isbn": "9783000000010", "sprache": "de"}
    text = ausgaben._auswahltext(
        {"titel": lang, "autor": lang, "verlag": lang, "sprache": "de", "isbn": None}, (z,) * anzahl,
        _grenzen_der_wahl(), [{"bandzaehlung": [lang] * 3, "teiltitel": [lang] * 3, "untertitel": [lang] * 3}] * anzahl)
    assert len(text) + len(konfig.prompts["ausgabe_waehlen"].text) < _grenzen_der_wahl()["eingabe_token_hoechstens"]


def _grenzen_der_wahl():
    return _konfig().ki["aufgaben"]["ausgabe_waehlen"]


# --- im ganzen Lauf ---


def _mit_band(welt):
    """Ein Rücken nennt eine Bandangabe, der Katalog kennt nur den Titel ohne sie."""
    lesungen = [x for x in welt.modell.ruecken.values() if x["titel"] and x["sprache"] == "de"]
    je_titel = Counter(x["titel"] for x in lesungen)
    # Nur auf einem Foto gelesen: Von sich aus ist er „unsicher“
    lesung = next(x for x in lesungen if je_titel[x["titel"]] == 1)
    lesung["titel"] = f"{lesung['titel']} 2. Band"
    antworte = welt.modell.antworte

    def waehlt_den_ersten(anfrage):
        if anfrage.aufgabe == "ausgabe_waehlen" and lesung["titel"] in anfrage.text:
            return {"index": 0, "begruendung": "erfunden"}
        return antworte(anfrage)

    welt.modell.antworte = waehlt_den_ersten
    return lesung


def _buch(welt, lesung):
    (e,) = [e for e in welt.zeilen("exemplare") if e["gelesen_titel"] == lesung["titel"]]
    return e


def test_zweiter_lauf_fragt_nichts_und_aendert_nichts(welt: Welt):
    lesung = _mit_band(welt)
    welt.lege_ab()
    welt.lauf()
    e = _buch(welt, lesung)  # der gelesene Titel bleibt, wie er ist
    assert e["ausgabe"] and e["katalogtreffer"] == 1
    abrufe, aufrufe, abzug = len(welt.kataloge.abrufe), len(welt.modell.aufrufe), welt.abzug()

    welt.lauf()
    assert (len(welt.kataloge.abrufe), len(welt.modell.aufrufe)) == (abrufe, aufrufe)
    assert welt.abzug() == abzug


def test_ein_lockerer_treffer_ersetzt_keine_zweite_lesung(welt: Welt):
    lesung = _mit_band(welt)
    welt.lege_ab()
    welt.lauf()
    e = _buch(welt, lesung)
    assert e["ausgabe"] and e["erkennung"] == "unsicher"


def test_auch_beim_gescannten_barcode_bestaetigt_ein_lockerer_treffer_nichts(welt: Welt):
    """Der Katalog kennt den Barcode nicht: Die Ausgabe kommt dann nicht von ihm."""
    welt.kataloge.buecher[TITEL] = {"titel": TITEL, "autor": "Erna Erfunden",
                                    "sprache": "de"}
    antworte = welt.modell.antworte
    welt.modell.antworte = lambda a: ({"index": 0, "begruendung": "erfunden"}
                                      if a.aufgabe == "ausgabe_waehlen" else antworte(a))
    lege_buch_ab(welt, [("rueckseite", seitenbild("hinten"),
                         seite(titel=f"{TITEL} 2. Band", sprache="de"))], barcode="9783000000010")
    welt.lauf()
    (e,) = welt.zeilen("exemplare")
    assert e["ausgabe"] and e["erkennung"] == "unsicher"


def test_scheitert_die_wahl_endgueltig_gilt_das_buch_als_nicht_gefunden(welt: Welt):
    lesung = _mit_band(welt)
    antworte = welt.modell.antworte
    welt.modell.antworte = lambda a: ({"unbrauchbar": True} if a.aufgabe == "ausgabe_waehlen"
                                      and lesung["titel"] in a.text else antworte(a))
    welt.lege_ab()
    for _ in range(4):  # bis der KI-Dienst aufgibt
        welt.lauf()
        welt.uhr.weiter(days=1)
    e = _buch(welt, lesung)
    assert not e["ausgabe"] and e["katalogtreffer"] == 0


def _selten(welt, exemplar):
    return [z for z in welt.zeilen("besondere")
            if z["exemplar"] == exemplar and z["art_des_werts"] == "selten"]


def test_solange_das_modell_ausfaellt_gibt_es_kein_selten(welt: Welt):
    lesung = _mit_band(welt)
    echtes = welt.modell.frage

    def faellt_bei_der_wahl_aus(anfrage):
        if anfrage.aufgabe == "ausgabe_waehlen" and lesung["titel"] in anfrage.text:
            raise ModellNichtErreichbar("HTTP 503")
        return echtes(anfrage)

    welt.modell.frage = faellt_bei_der_wahl_aus
    welt.lege_ab()
    welt.lauf()
    e = _buch(welt, lesung)
    assert (e["ausgabe"], e["katalogtreffer"]) == (None, None)
    assert not _selten(welt, e["exemplar"])

    welt.modell.frage = echtes
    welt.uhr.weiter(days=1)
    welt.lauf()
    e = _buch(welt, lesung)
    assert e["ausgabe"] and e["katalogtreffer"] == 1
    assert not _selten(welt, e["exemplar"])


def _unbrauchbar_bei(welt, titel):
    antworte = welt.modell.antworte
    welt.modell.antworte = lambda a: ({"unbrauchbar": True} if a.aufgabe == "ausgabe_waehlen"
                                      and titel in a.text else antworte(a))


def _bis_aufgegeben(welt):
    welt.lege_ab()
    for _ in range(4):
        welt.lauf()
        welt.uhr.weiter(days=1)


def test_fehlt_noch_ein_katalog_bleiben_die_treffer_auch_nach_aufgegebener_wahl_leer(welt: Welt):
    lesung = _mit_band(welt)
    echte = welt.kataloge
    ohne_band = lesung["titel"].removesuffix(" 2. Band")

    class DnbAus:
        abrufe = echte.abrufe

        def __call__(self, url):
            werte = parse_qs(urlsplit(url).query)
            if f'tit="{ohne_band}"' in werte.get("query", [""])[0]:
                return 503, ""
            return echte(url)

    welt.kataloge = DnbAus()
    _unbrauchbar_bei(welt, lesung["titel"])
    _bis_aufgegeben(welt)
    e = _buch(welt, lesung)
    assert (e["ausgabe"], e["katalogtreffer"]) == (None, None)


def test_nach_genauer_suche_bleiben_die_treffer_auch_nach_aufgegebener_wahl(welt: Welt):
    lesung = next(x for x in welt.modell.ruecken.values() if x["titel"] and x["sprache"] == "de")
    _unbrauchbar_bei(welt, lesung["titel"])
    _bis_aufgegeben(welt)
    exemplare = [e for e in welt.zeilen("exemplare") if e["gelesen_titel"] == lesung["titel"]]
    assert exemplare and all((e["ausgabe"], e["katalogtreffer"]) == (None, 1) for e in exemplare)
