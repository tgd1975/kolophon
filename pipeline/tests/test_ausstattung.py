"""Woran man eine Ausgabe erkennt (Issue 41): aus den gespeicherten Katalogantworten. Alles ist erfunden."""
import json
from urllib.parse import parse_qs, urlsplit

import pytest

import nachgestellt
from hilfen import CONFIG, WURZEL, Speicher, Uhr, Welt
from kolophon_pipeline import ausgaben, konfiguration
from kolophon_pipeline.kataloge import KatalogDienst, vorhandene
from kolophon_pipeline.kataloge.basis import Suche
from kolophon_pipeline.tabellen import Tabellen

LEER = '<searchRetrieveResponse xmlns="http://www.loc.gov/zing/srw/"/>'
TITEL = "Die Gezeiten der Papierstadt"
ERSTE, ZWEITE, DRITTE = "9783000000010", "9783000000027", "9783000000034"


def _feld(tag, **unter):
    teile = "".join(
        f'<subfield code="{code}">{wert}</subfield>'
        for code, werte in unter.items() for wert in ([werte] if isinstance(werte, str) else werte))
    return f'<datafield tag="{tag}" ind1=" " ind2=" ">{teile}</datafield>'


def _marc(nummer, *felder, titel=TITEL):
    kontroll = f'<controlfield tag="001">{nummer}</controlfield>' if nummer else ""
    return ('<recordData><record xmlns="http://www.loc.gov/MARC21/slim">' + kontroll
            + _feld("245", a=titel) + "".join(felder) + "</record></recordData>")


def _sru(*saetze, anzahl=None):
    zahl = "" if anzahl is None else f"<numberOfRecords>{anzahl}</numberOfRecords>"
    return f'<searchRetrieveResponse xmlns="http://www.loc.gov/zing/srw/">{zahl}{"".join(saetze)}</searchRetrieveResponse>'


GEBUNDEN = (_feld("020", a=ERSTE, c="Festeinband : EUR 20.00 (DE)"), _feld("300", a="320 Seiten", c="21 cm"))
BROSCHIERT = (_feld("020", a=ZWEITE), _feld("653", a="(Produktform)Paperback / softback"),
              _feld("250", a="2. Auflage"), _feld("300", a="384 Seiten : Karten", c="19 x 12 cm"))


def _konfig():
    return konfiguration.laden(CONFIG, WURZEL / "prompts")


def _dienst(abruf):
    return KatalogDienst(Tabellen(Speicher(), "probe"), _konfig().kataloge, abruf, Uhr(), schlaf=lambda s: None)


def _dnb(antwort):
    return lambda url: (200, antwort) if "dnb.de" in url else (200, '{"docs": []}')


def _bestimmen(antwort, waehle=None, isbn=None):
    dienst = _dienst(_dnb(antwort))
    texte = []

    def merke(eingabe, text, anzahl):
        texte.append((eingabe, text))
        return waehle

    wahl = ausgaben.bestimmen(
        dienst, dienst.frage, merke, titel=TITEL, autor=None, verlag=None, sprache="de", isbn=isbn,
        grenzen=_konfig().ki["aufgaben"]["ausgabe_waehlen"])
    return dienst, wahl, texte


def _je_isbn(antwort):
    dienst, wahl, _ = _bestimmen(antwort)
    bekannt = ausgaben.ausstattungen(dienst.gespeicherte_saetze(), _konfig().kataloge)
    return {z["isbn"]: bekannt.get(z["ausgabe"]) for z in wahl.kandidaten}


def test_die_dnb_liefert_einband_seiten_und_hoehe():
    assert _je_isbn(_sru(_marc(1, *GEBUNDEN), _marc(2, *BROSCHIERT))) == {
        ERSTE: {"einband": "gebunden", "seiten": 320, "hoehe_cm": 21},
        ZWEITE: {"einband": "broschiert", "seiten": 384, "hoehe_cm": 19},
    }


@pytest.mark.parametrize("felder, einband", [
    ([_feld("020", a=ERSTE, q="Broschur")], "broschiert"),
    ([_feld("020", a=ERSTE, c="Pp. : DM 20.00")], "gebunden"),
    ([_feld("653", a="(VLB-PF)BB: Gebunden")], "gebunden"),
    # Die Warengruppe nennt beides und sagt nichts über dieses Buch; Schlagwörter zählen auch nicht
    ([_feld("653", a="(VLB-WN)1110: Hardcover, Softcover / Belletristik")], None),
    ([_feld("653", a="Taschenbuch")], None),
    # Nur das Feld der ISBN, die wir für diese Ausgabe nennen
    ([_feld("020", a=ERSTE, c="geb."), _feld("020", a=ZWEITE, c="br.")], "gebunden"),
    ([_feld("020", a=ERSTE, c="geb."), _feld("020", a="3000000013", c="geb.")], "gebunden"),
    ([_feld("020", a=ERSTE, c="geb."), _feld("020", a=ERSTE, c="br.")], None),
    ([_feld("020", a=ERSTE, c="geb."), _feld("653", a="(Produktform)Paperback")], None),
    # Der Preis hinter dem Doppelpunkt ist kein Einband
    ([_feld("020", a=ERSTE, c="EUR 20.00 : br")], None),
])
def test_einband_aus_den_feldern_der_dnb(felder, einband):
    bekannt = _je_isbn(_sru(_marc(1, *felder)))
    assert (next(iter(bekannt.values())) or {}).get("einband") == einband


def _bekannt(*felder):
    (bekannt,) = _je_isbn(_sru(_marc(1, *felder))).values()
    return bekannt or {}


@pytest.mark.parametrize("wert, einband", [
    ("Klappenbroschur", "broschiert"), ("Klappenbr.", "broschiert"), ("kt.", "broschiert"), ("Pb.", "broschiert"),
    ("Halbleder", "gebunden"), ("Hldr.", "gebunden"), ("Pp.", "gebunden"), ("Pb. und Pp.", None),
])
def test_die_woerter_fuer_den_einband(wert, einband):
    assert _bekannt(_feld("020", a=ERSTE, q=wert)).get("einband") == einband


# --- Angaben zu einer anderen ISBN ---

FREMD = _feld("020", a="3-00-000000-0 falsch", c="br.")  # eine Nummer, aber keine gültige


@pytest.mark.parametrize("felder, einband", [
    ([_feld("020", a=ERSTE, c="geb."), FREMD], "gebunden"),
    ([_feld("020", a=ERSTE), FREMD], None),
    ([_feld("020", a=ERSTE), _feld("020", z=ZWEITE, c="br.")], None),
    ([_feld("020", a=ERSTE), _feld("020", z="12345", q="Broschur")], None),
    # Ganz ohne Nummer gilt er für das Buch
    ([_feld("020", a=ERSTE), _feld("020", c="br.")], "broschiert"),
])
def test_der_einband_einer_fremden_nummer_zaehlt_nicht(felder, einband):
    assert _bekannt(*felder).get("einband") == einband


GANZER_SATZ = (_feld("653", a="(Produktform)Paperback"), _feld("300", a="320 Seiten", c="21 cm"))


def test_bei_zwei_isbn_gilt_nichts_vom_ganzen_satz():
    zwei = (_feld("020", a=ERSTE, c="geb."), _feld("020", a=ZWEITE, c="br."))
    assert _bekannt(*zwei, *GANZER_SATZ) == {"einband": "gebunden"}
    assert _bekannt(_feld("020", a=ERSTE), _feld("020", a=ZWEITE), *GANZER_SATZ) == {}


def test_zehn_und_dreizehn_stellen_sind_dieselbe_isbn():
    beide = (_feld("020", a=ERSTE), _feld("020", a="3000000013"))
    assert _bekannt(*beide, *GANZER_SATZ) == {"einband": "broschiert", "seiten": 320, "hoehe_cm": 21}


@pytest.mark.parametrize("kennungen, bekannt", [
    # Zwei ISBN: nur der Zusatz hinter unserer, nichts aus dc:format
    ([f"ISBN {ERSTE}", f"ISBN {ERSTE} (rel.)", f"ISBN {ZWEITE} (br.)"], {"einband": "gebunden"}),
    # Eine Nummer, die keine ISBN ist, und eine ungültige
    ([f"ISBN {ERSTE}", "ISBN 12345 (br.)"], {"seiten": 320, "hoehe_cm": 21}),
    ([f"ISBN {ERSTE}", "ISBN 9783000000011 (br.)"], {"seiten": 320, "hoehe_cm": 21}),
    # Ganz ohne Nummer
    ([f"ISBN {ERSTE}", "ISBN (rel.)"], {"einband": "gebunden", "seiten": 320, "hoehe_cm": 21}),
    # Die einzige ISBN steht nur mit Zusatz da
    ([f"ISBN {ERSTE} (br.)"], {"einband": "broschiert", "seiten": 320, "hoehe_cm": 21}),
    # Zwei, und keine ist als unsere zu erkennen
    ([f"ISBN {ERSTE} (br.)", f"ISBN {ZWEITE} (rel.)"], {}),
])
def test_bnf_zaehlt_nur_was_zu_unserer_isbn_gehoert(kennungen, bekannt):
    antwort = (
        '<srw:searchRetrieveResponse xmlns:srw="http://www.loc.gov/zing/srw/"><srw:recordData>'
        '<dc xmlns:dc="http://purl.org/dc/elements/1.1/">'
        "<dc:identifier>https://catalogue.bnf.fr/ark:/12148/cb1</dc:identifier>"
        + "".join(f"<dc:identifier>{k}</dc:identifier>" for k in kennungen)
        + "<dc:title>La marée</dc:title><dc:format>1 vol. (320 p.) ; 21 cm</dc:format>"
        "</dc></srw:recordData></srw:searchRetrieveResponse>")
    ergebnis = ausgaben.ausstattungen(vorhandene()["bnf"].lies(antwort), _konfig().kataloge)
    assert (next(iter(ergebnis.values()), {})) == bekannt


def test_fehlt_alles_ist_nichts_bekannt():
    assert _je_isbn(_sru(_marc(1, _feld("020", a=ERSTE)))) == {ERSTE: None}


def test_bnf_nennt_einband_seiten_und_hoehe():
    antwort = (
        '<srw:searchRetrieveResponse xmlns:srw="http://www.loc.gov/zing/srw/"><srw:recordData>'
        '<dc xmlns:dc="http://purl.org/dc/elements/1.1/">'
        "<dc:identifier>https://catalogue.bnf.fr/ark:/12148/cb1</dc:identifier>"
        f"<dc:identifier>ISBN {ERSTE}</dc:identifier><dc:identifier>ISBN {ERSTE} (rel.)</dc:identifier>"
        "<dc:title>La marée</dc:title><dc:format>1 vol. (320 p.) : ill. ; 21 cm</dc:format>"
        "</dc></srw:recordData></srw:searchRetrieveResponse>")
    (satz,) = vorhandene()["bnf"].lies(antwort)
    assert ausgaben.ausstattungen([satz], _konfig().kataloge) == {
        ausgaben.zeile({"quelle": "bnf", "katalognummer": "12148/cb1"})["ausgabe"]: {
            "einband": "gebunden", "seiten": 320, "hoehe_cm": 21}}


def test_kart_heisst_bei_dnb_und_bnf_verschiedenes():
    """„kart.“ ist deutsch kartoniert, also weich; „cart.“ französisch ein fester Einband."""
    woerter = _konfig().kataloge
    saetze = [{"quelle": q, "katalognummer": "1", "ausstattung": {"einband": [w]}}
              for q, w in (("dnb", "kart."), ("bnf", "cart."))]
    satz = [{"titel": None} | s for s in saetze]
    assert [a["einband"] for a in ausgaben.ausstattungen(satz, woerter).values()] == ["broschiert", "gebunden"]


def test_widersprechen_sich_zwei_antworten_bleibt_das_feld_leer():
    erste = _sru(_marc(1, _feld("300", a="320 Seiten", c="21 cm")))
    zweite = _sru(_marc(1, _feld("020", q="geb."), _feld("300", a="336 Seiten")))
    saetze = [s for a in (erste, zweite) for s in vorhandene()["dnb"].lies(a)]
    (bekannt,) = ausgaben.ausstattungen(saetze, _konfig().kataloge).values()
    assert bekannt == {"einband": "gebunden", "hoehe_cm": 21}


def test_eine_unlesbare_antwort_bricht_nichts_ab():
    """Etwa eine Wartungsseite mit Status 200: Sie ist gespeichert und käme in jedem Lauf wieder."""
    dienst = _dienst(_dnb("<html>Wartung"))
    assert dienst.frage("dnb", Suche(titel=TITEL)) is None
    assert ausgaben.ausstattungen(dienst.gespeicherte_saetze(), _konfig().kataloge) == {}


def test_nach_einem_fehlschlag_zaehlt_die_brauchbare_antwort():
    antworten = iter([(503, "<html>"), (200, _sru(_marc(1, *GEBUNDEN)))])
    dienst = _dienst(lambda url: next(antworten))
    assert dienst.frage("dnb", Suche(titel=TITEL)).saetze
    (bekannt,) = ausgaben.ausstattungen(dienst.gespeicherte_saetze(), _konfig().kataloge).values()
    assert bekannt == {"einband": "gebunden", "seiten": 320, "hoehe_cm": 21}


# --- mehr Treffer als abgerufen ---


def _ol(anzahl, werke=1, ausgaben_je_werk=None):
    ausgabe = {"docs": [{"key": "/books/OL1M", "title": TITEL}]}
    if ausgaben_je_werk is not None:
        ausgabe["numFound"] = ausgaben_je_werk
    return json.dumps({"numFound": anzahl, "docs": [{"title": TITEL, "editions": ausgabe}] * werke})


def _bnf(anzahl, saetze):
    return (f'<srw:searchRetrieveResponse xmlns:srw="http://www.loc.gov/zing/srw/">'
            f'<srw:numberOfRecords>{anzahl}</srw:numberOfRecords>'
            + '<srw:recordData><dc/></srw:recordData>' * saetze + "</srw:searchRetrieveResponse>")


def _fantlab(anzahl, ausgaben):
    return json.dumps({"total_found": anzahl, "matches": [{"edition_id": 1, "name": TITEL}] * ausgaben})


@pytest.mark.parametrize("reihe, einband", [
    ("Новый туман (в переплёте)", "gebunden"), ("Новый туман (в обложке)", "broschiert"),
    ("Новый туман (в переплете)", "gebunden"), ("Новый туман (В переплёте)", "gebunden"),
    ("Новый туман", None), ("Туман (в обложке), Туман (в переплёте)", None),
])
def test_fantlab_nennt_den_einband_bei_der_reihe(reihe, einband):
    (satz,) = vorhandene()["fantlab"].lies(json.dumps(
        {"matches": [{"edition_id": 1, "name": "Туман", "series": reihe}]}))
    bekannt = ausgaben.ausstattungen([satz], _konfig().kataloge)
    assert {n: w for je in bekannt.values() for n, w in je.items()} == ({"einband": einband} if einband else {})


@pytest.mark.parametrize("quelle, antwort, mehr", [
    ("dnb", _sru(_marc(1), _marc(2), anzahl=2), False),
    ("dnb", _sru(_marc(1), _marc(2), anzahl=3), True),
    ("dnb", _sru(*[_marc(n) for n in range(7)], anzahl=7), True),  # abgerufen sind höchstens 5
    ("dnb", _sru(_marc(1)), False),
    ("dnb", _sru(_marc(1), anzahl="viele"), False),
    ("bnf", _bnf(1, 1), False),
    ("bnf", _bnf(12, 5), True),
    # Unsinnig lange Zahlen: Python wandelt ab rund 4300 Ziffern nicht mehr um
    ("dnb", _sru(_marc(1), anzahl="9" * 5000), False),
    ("bnf", _bnf("9" * 5000, 1), False),
    ("openlibrary", '{"numFound": ' + "9" * 5000 + ', "docs": []}', False),
    ("dnb", "<html>", False),
    ("fantlab", _fantlab(1, 1), False),
    ("fantlab", _fantlab("16", 3), True),  # Zahlen kommen auch als Text
    ("fantlab", _fantlab(None, 6), True),
    ("fantlab", _fantlab("viele", 1), False),
    ("fantlab", '{"total_found": 1e999, "matches": []}', False),
    ("fantlab", "<html>", False),
    ("openlibrary", _ol(1), False),
    ("openlibrary", _ol(9, werke=5), True),
    ("openlibrary", _ol(7, werke=7), True),  # mehr Werke geliefert, als genommen werden
    ("openlibrary", _ol("viele"), False),
    # Von jedem Werk nur eine Ausgabe: Kennt es weitere passende, fehlen sie
    ("openlibrary", _ol(1, ausgaben_je_werk=1), False),
    ("openlibrary", _ol(1, ausgaben_je_werk=4), True),
])
def test_kennt_der_katalog_mehr(quelle, antwort, mehr):
    assert vorhandene()[quelle].weitere(antwort, 5) is mehr


def test_eine_gescheiterte_zaehlung_bricht_keinen_lauf_ab():
    """Die Antwort ist gespeichert: Sonst scheiterte jeder weitere Lauf an ihr."""
    dienst = _dienst(_dnb(_sru(_marc(1), anzahl=12)))

    def kaputt(antwort, hoechstens):
        raise RuntimeError("erfunden")

    dienst.kataloge["dnb"].weitere = kaputt
    treffer = dienst.frage("dnb", Suche(titel=TITEL))
    assert treffer.saetze and not treffer.weitere


def test_die_wahl_merkt_sich_dass_es_mehr_gibt():
    assert _bestimmen(_sru(_marc(1), _marc(2), anzahl=12))[1].weitere
    assert not _bestimmen(_sru(_marc(1), _marc(2), anzahl=2))[1].weitere


# --- die Wahl bleibt ---


def _vergleich(*felder, anzahl=None, nummer=True):
    antwort = _sru(*[_marc(n if nummer else None, *f) for n, f in enumerate(felder, 1)], anzahl=anzahl)
    _, wahl, texte = _bestimmen(antwort)
    return wahl.kandidaten, texte


@pytest.mark.parametrize("nummer", [True, False], ids=["mit-katalognummer", "kennung-aus-dem-inhalt"])
def test_die_wahl_sieht_nichts_davon(nummer):
    """Sonst gälten gespeicherte Wahlen nicht mehr, und jedes Buch würde neu gefragt."""
    mit = _vergleich(GEBUNDEN, BROSCHIERT, anzahl=12, nummer=nummer)
    ohne = _vergleich((_feld("020", a=ERSTE),), (_feld("020", a=ZWEITE), _feld("250", a="2. Auflage")),
                      nummer=nummer)
    assert mit == ohne
    assert mit[1] and "320" not in mit[1][0][1] and "gebunden" not in mit[1][0][1]
    vertrag = json.loads((WURZEL / "contracts" / "tabellen" / "ausgaben.json").read_text("utf-8"))
    assert all(set(z) == {s["name"] for s in vertrag["spalten"]} for z in mit[0])


def test_die_kennung_ohne_katalognummer_bleibt():
    """Fester Wert vom Stand vor Issue 41: Gespeicherte Wahlen und Korrekturen zeigen auf ihn."""
    (kandidat,), _ = _vergleich(GEBUNDEN, nummer=False)
    assert kandidat["ausgabe"] == "f56d3801-619d-53b2-adf7-22d07985b02b"


# --- im ganzen Lauf ---


class Dnb:
    """Kennt von einem Buch drei Ausgaben, nennt zwölf; sonst antwortet der Testkasten."""

    def __init__(self, sonst, titel):
        self.sonst, self.titel, self.abrufe = sonst, titel, []

    def __call__(self, url):
        self.abrufe.append(url)
        abfrage = parse_qs(urlsplit(url).query).get("query", [""])[0]
        if f'tit="{self.titel}"' not in abfrage:
            return self.sonst(url)
        dritte = (_feld("020", a=DRITTE),)
        # Am Verlag ist die erste von den anderen zu unterscheiden, sofern er gelesen ist
        erste = (*GEBUNDEN, _feld("260", b=VERLAG))
        return 200, _sru(*[_marc(n, *f, titel=self.titel) for n, f in enumerate(
            (erste, BROSCHIERT, dritte), 1)], anzahl=12)


VERLAG = "Musterhaus"


def _welt_mit_ausgaben(welt, katalog=Dnb, verlag=None):
    lesungen = [x for x in welt.modell.ruecken.values() if x["titel"] and x["sprache"] == "de"]
    titel = lesungen[0]["titel"]
    for lesung in lesungen:
        if verlag and lesung["titel"] == titel:
            lesung["verlag"] = verlag
    welt.kataloge = katalog(nachgestellt.Kataloge(welt.kasten), titel)
    welt.lege_ab()
    welt.lauf()
    return titel


def _buchmeldungen(welt, titel):
    je = {}
    for z in sorted(welt.zeilen("rueckmeldungen"), key=lambda z: z["nummer"]):
        if z["art"] == "buch" and not z["geloescht"]:
            je[z["kennung"]] = json.loads(z["daten"])
    return [d for d in je.values() if d["titel"] == titel], [d for d in je.values() if d["titel"] != titel]


def test_die_rueckmeldung_nennt_was_die_ausgaben_unterscheidet(welt: Welt):
    titel = _welt_mit_ausgaben(welt, verlag=VERLAG)
    eigene, andere = _buchmeldungen(welt, titel)
    assert eigene
    for daten in eigene:
        assert daten["mehr_ausgaben"] is True
        je = {v["isbn"]: {n: v[n] for n in ("einband", "seiten", "hoehe_cm") if n in v}
              for v in daten["vorschlaege"]}
        assert je == {ERSTE: {"einband": "gebunden", "seiten": 320, "hoehe_cm": 21},
                      ZWEITE: {"einband": "broschiert", "seiten": 384, "hoehe_cm": 19}, DRITTE: {}}
        # Auch die gewählte Ausgabe nennt es
        gewaehlt = daten["ausgabe"]
        assert (gewaehlt["einband"], gewaehlt["seiten"], gewaehlt["hoehe_cm"]) == ("gebunden", 320, 21)
    # Wo nichts bekannt ist, steht auch nichts: Solche Rückmeldungen bleiben, wie sie waren
    ohne = [a for d in andere for a in (d["ausgabe"], *d["vorschlaege"]) if a]
    assert ohne
    assert not any({"einband", "seiten", "hoehe_cm"} & set(a) for a in ohne)
    assert not any("mehr_ausgaben" in d for d in andere)


class EineVonVielen(Dnb):
    """Nur eine Ausgabe abgerufen, zwölf genannt."""

    def __call__(self, url):
        abfrage = parse_qs(urlsplit(url).query).get("query", [""])[0]
        if f'tit="{self.titel}"' not in abfrage:
            return self.sonst(url)
        return 200, _sru(_marc(1, *GEBUNDEN, titel=self.titel), anzahl=12)


def test_auch_ein_sicheres_unbestaetigtes_buch_nennt_weitere_treffer(welt: Welt):
    """Die App bietet auch dort die Ausgabe zum Bestätigen an."""
    titel = _welt_mit_ausgaben(welt, EineVonVielen)
    eigene, _ = _buchmeldungen(welt, titel)
    sichere = [d for d in eigene if d["erkennung"] == "sicher"]
    assert sichere
    for daten in sichere:
        assert daten["vorschlaege"] == [] and daten["ausgabe"] and daten["mehr_ausgaben"] is True

    daten = sichere[0]
    welt.ereignis("ausgabe_bestaetigt",
                  {"exemplar": daten["exemplar"], "ausgabe": daten["ausgabe"]["ausgabe"]})
    welt.lauf()
    (nachher,) = [d for d in _buchmeldungen(welt, titel)[0] if d["exemplar"] == daten["exemplar"]]
    assert nachher["bestaetigt"] and "mehr_ausgaben" not in nachher


@pytest.mark.parametrize("im_katalog", [True, False])
def test_nach_einem_scan_fehlt_die_ausgabe_nur_wenn_der_katalog_sie_nicht_kennt(welt: Welt, im_katalog):
    titel = _welt_mit_ausgaben(welt, EineVonVielen)
    daten = next(d for d in _buchmeldungen(welt, titel)[0] if d.get("mehr_ausgaben"))
    isbn = daten["ausgabe"]["isbn"] if im_katalog else "9783000000973"
    welt.ereignis("isbn_gescannt", {"exemplar": daten["exemplar"], "isbn": isbn})
    welt.lauf()
    (nachher,) = [d for d in _buchmeldungen(welt, titel)[0] if d["exemplar"] == daten["exemplar"]]
    assert nachher["vorschlaege"] or nachher["ausgabe"]
    assert nachher.get("mehr_ausgaben", False) is not im_katalog


def test_ein_zweiter_lauf_fragt_nichts_und_aendert_nichts(welt: Welt):
    _welt_mit_ausgaben(welt)
    abrufe, aufrufe, abzug = len(welt.kataloge.abrufe), len(welt.modell.aufrufe), welt.abzug()
    welt.uhr.weiter(hours=1)
    welt.lauf()
    assert (len(welt.kataloge.abrufe), len(welt.modell.aufrufe)) == (abrufe, aufrufe)
    assert welt.abzug() == abzug
