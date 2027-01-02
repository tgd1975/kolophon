"""Modell und Kataloge: Anfrageform, Antworten lesen, Ausfälle. Kein Aufruf geht ins Netz."""
import heapq
import io
import itertools
import json
import ssl
import threading
import time
import urllib.error
import urllib.request
from dataclasses import replace
from urllib.parse import parse_qs, urlsplit

import kolophon_contracts as vertrag
import pytest

from hilfen import Speicher, Uhr, WURZEL, CONFIG
from kolophon_pipeline import cli, konfiguration
from kolophon_pipeline.kataloge import KatalogDienst, netz, vorhandene
from kolophon_pipeline.kataloge.basis import Suche
from kolophon_pipeline.mistral import Mistral, lies_antwort
from kolophon_pipeline.modell import Anfrage, ModellLehntAb, ModellNichtErreichbar
from kolophon_pipeline.tabellen import Tabellen

DNB = """<?xml version="1.0"?>
<searchRetrieveResponse xmlns="http://www.loc.gov/zing/srw/"><records><record><recordData>
<record xmlns="http://www.loc.gov/MARC21/slim">
 <controlfield tag="001">1000000001</controlfield>
 <datafield tag="020" ind1=" " ind2=" "><subfield code="a">9783000000010</subfield></datafield>
 <datafield tag="041" ind1=" " ind2=" "><subfield code="a">ger</subfield><subfield code="h">fre</subfield></datafield>
 <datafield tag="100" ind1="1" ind2=" "><subfield code="a">Erfunden, Erna</subfield><subfield code="4">aut</subfield></datafield>
 <datafield tag="700" ind1="1" ind2=" "><subfield code="a">Ausgedacht, Anton</subfield><subfield code="4">trl</subfield></datafield>
 <datafield tag="245" ind1="1" ind2="0"><subfield code="a">\x98Die\x9c Schule der Nebel</subfield></datafield>
 <datafield tag="264" ind1=" " ind2="1"><subfield code="b">Erfundener Verlag</subfield><subfield code="c">[1998]</subfield></datafield>
</record></recordData></record></records></searchRetrieveResponse>"""

BNF = """<?xml version="1.0"?>
<srw:searchRetrieveResponse xmlns:srw="http://www.loc.gov/zing/srw/"><srw:records><srw:record>
<srw:recordData><oai_dc:dc xmlns:oai_dc="http://www.openarchives.org/OAI/2.0/oai_dc/"
 xmlns:dc="http://purl.org/dc/elements/1.1/">
 <dc:identifier>https://catalogue.bnf.fr/ark:/12148/cb00000000x</dc:identifier>
 <dc:identifier>ISBN 9783000000010</dc:identifier>
 <dc:title>L'école des brumes / Erna Inventée</dc:title>
 <dc:creator>Inventée, Erna (1950-....). Auteur du texte</dc:creator>
 <dc:contributor>Imaginé, Antoine. Traducteur</dc:contributor>
 <dc:publisher>Éditions inventées (Paris)</dc:publisher>
 <dc:date>1998</dc:date><dc:language>fre</dc:language>
</oai_dc:dc></srw:recordData></srw:record></srw:records></srw:searchRetrieveResponse>"""

OPEN_LIBRARY = json.dumps({"docs": [{"title": "Werk", "author_name": ["Erna Erfunden"], "editions": {
    "docs": [{"key": "/books/OL1M", "title": "The School of Mists", "publisher": ["Invented Press"],
              "publish_date": ["March 1998"], "isbn": ["3000000013", "9783000000010"],
              "language": ["eng"]}]}}]})


FANTLAB = json.dumps({"total": 2, "total_found": 2, "matches": [
    {"edition_id": 7, "name": "Школа туманов", "autors": "Эрна Выдуманная", "publisher": "Звукозапись",
     "year": 2010, "isbn": "", "series": ""},
    {"edition_id": "8", "name": "[work=3]Школа туманов[/work]", "year": 1998,
     "autors": "[autor=1]Эрна Выдуманная[/autor], Антон Придуманный", "publisher": "[pub=2]Ложь[/pub]",
     "isbn": " 3-00-000001-1, 978-3-00-000002-7 ", "series": "Новые туманы (в переплёте)"},
]}, ensure_ascii=False)


def test_dnb_liest_marc():
    (satz,) = vorhandene()["dnb"].lies(DNB)
    assert satz["titel"] == "Die Schule der Nebel"
    assert (satz["autoren"], satz["uebersetzer"]) == (["Erfunden, Erna"], ["Ausgedacht, Anton"])
    assert (satz["verlag"], satz["erscheinungsjahr"]) == ("Erfundener Verlag", 1998)
    assert (satz["isbn"], satz["sprache"], satz["originalsprache"]) == ("9783000000010", "de", "fr")
    assert (satz["quelle"], satz["katalognummer"]) == ("dnb", "1000000001")


def test_bnf_liest_dublin_core():
    (satz,) = vorhandene()["bnf"].lies(BNF)
    assert satz["titel"] == "L'école des brumes"
    assert (satz["autoren"], satz["uebersetzer"]) == (["Inventée, Erna"], ["Imaginé, Antoine"])
    assert (satz["verlag"], satz["erscheinungsjahr"], satz["sprache"]) == ("Éditions inventées", 1998, "fr")
    assert (satz["isbn"], satz["katalognummer"]) == ("9783000000010", "12148/cb00000000x")


def test_open_library_liest_die_passende_ausgabe():
    (satz,) = vorhandene()["openlibrary"].lies(OPEN_LIBRARY)
    assert (satz["titel"], satz["autoren"], satz["verlag"]) == (
        "The School of Mists", ["Erna Erfunden"], "Invented Press")
    assert (satz["erscheinungsjahr"], satz["isbn"], satz["sprache"], satz["katalognummer"]) == (
        1998, "9783000000010", "en", "OL1M")


def test_fantlab_liest_kyrillisch_ohne_tags_und_reiht_ohne_isbn_nach_hinten():
    satz, hoerbuch = vorhandene()["fantlab"].lies(FANTLAB)
    assert (satz["titel"], satz["autoren"]) == ("Школа туманов", ["Эрна Выдуманная", "Антон Придуманный"])
    assert (satz["verlag"], satz["erscheinungsjahr"], satz["reihe"]) == ("Ложь", 1998, "Новые туманы")
    assert (satz["isbn"], satz["katalognummer"]) == ("9783000000010", "8")
    assert satz["originalschreibweise"] == "Школа туманов" and satz["umschrift"]
    assert satz["ausstattung"] == {"einband": ["(в переплёте)"]}
    assert satz["sprache"] is None  # FantLab nennt sie in der Suche nicht
    assert (hoerbuch["isbn"], hoerbuch["katalognummer"]) == (None, "7") and "ausstattung" not in hoerbuch


def test_fantlab_nimmt_nicht_angegeben_nicht_als_angabe():
    (satz,) = vorhandene()["fantlab"].lies(json.dumps({"matches": [
        {"edition_id": 1, "name": "Туман", "autors": "не указан", "year": 0, "isbn": None,
         "publisher": "[pub=9][Издательство в книге не указано][/pub]"}]}))
    assert (satz["titel"], satz["autoren"], satz["verlag"], satz["erscheinungsjahr"], satz["isbn"]) == (
        "Туман", [], None, None, None)


def test_fantlab_behaelt_einen_titel_mit_denselben_worten():
    (satz,) = vorhandene()["fantlab"].lies(json.dumps({"matches": [
        {"edition_id": 1, "name": "Адрес не указан", "publisher": "Не указано"}]}))
    assert (satz["titel"], satz["verlag"]) == ("Адрес не указан", None)


def test_fantlab_behaelt_kyrillisch_in_klammern_und_entfernt_html():
    (satz,) = vorhandene()["fantlab"].lies(json.dumps({"matches": [
        {"edition_id": 1, "name": "<b>Туман</b> [Второй том]"}]}))
    assert satz["titel"] == "Туман [Второй том]"


def test_fantlab_behaelt_die_reihung_des_katalogs():
    saetze = vorhandene()["fantlab"].lies(json.dumps({"matches": [
        {"edition_id": 1, "name": "А", "isbn": "978-3-00-000003-4"}, {"edition_id": 2, "name": "Б"},
        {"edition_id": 3, "name": "В", "isbn": "978-3-00-000001-0"}, {"edition_id": 4, "name": "Г"}]}))
    assert [s["katalognummer"] for s in saetze] == ["1", "3", "2", "4"]


def test_fantlab_nimmt_die_erste_gueltige_isbn():
    (satz,) = vorhandene()["fantlab"].lies(json.dumps({"matches": [
        {"edition_id": 1, "name": "Туман", "isbn": "3-00-000001-2; 978-3-00-000002-7"}]}))
    assert satz["isbn"] == "9783000000027"


def test_fantlab_liest_von_einer_riesigen_antwort_nur_den_anfang():
    saetze = vorhandene()["fantlab"].lies(json.dumps({"matches": [{"edition_id": 1}] * 2000}))
    assert len(saetze) == 500


@pytest.mark.parametrize("suche, frage", [
    (Suche(titel="«Туман-Туман» | !(да) @x", autor="Э. Выдуманная"), "Туман Туман да x Э Выдуманная"),
    (Suche(titel="Туман"), "Туман"),
    (Suche(titel="а_б " + "я" * 300), "а б " + "я" * 196),
    (Suche(titel="Трои\u0306ка за\u0301мок"), "Тройка замок"),  # zerlegtes й, Betonung
    (Suche(isbn="9785000000014"), "9785000000014"),
])
def test_fantlab_fragt_nur_mit_woertern(suche, frage):
    url = urlsplit(vorhandene()["fantlab"].url(suche, 5))
    assert url.path == "/search-editions" and parse_qs(url.query) == {"q": [frage]}


@pytest.mark.parametrize("name", ["dnb", "bnf", "fantlab", "openlibrary"])
@pytest.mark.parametrize("antwort", [
    "", "<html>Fehlerseite</html>", '<!DOCTYPE x [<!ENTITY a "b">]><x>&a;</x>', '{"docs": 1}', "[" * 9999,
    '{"matches": 1}', '{"matches": [1]}',
])
def test_unbrauchbare_katalogantwort(name, antwort):
    with pytest.raises(ValueError):
        vorhandene()[name].lies(antwort)


@pytest.mark.parametrize("name, gueltig", [("dnb", DNB), ("bnf", BNF)])
def test_dokumenttyp_macht_auch_eine_sonst_gueltige_antwort_unbrauchbar(name, gueltig):
    assert vorhandene()[name].lies(gueltig)
    kopf, _, rest = gueltig.partition("?>")
    with pytest.raises(ValueError):
        vorhandene()[name].lies(f'{kopf}?><!DOCTYPE x [<!ENTITY a "b">]>{rest}')


@pytest.mark.parametrize("name", ["dnb", "bnf", "fantlab", "openlibrary"])
def test_abfrage_bleibt_ein_wert(name):
    """Gelesenes kann die Abfrage nicht umbauen: Anführungszeichen und Steuerzeichen fallen weg."""
    boese = 'x" or mat=alle &recordSchema=x\n'
    url = vorhandene()[name].url(Suche(titel=boese, autor=boese), 5)
    teile = urlsplit(url)
    assert url.startswith("https://") and teile.netloc in (
        "services.dnb.de", "catalogue.bnf.fr", "api.fantlab.ru", "openlibrary.org")
    werte = parse_qs(teile.query)
    for abfrage in werte.get("query", []):
        assert abfrage.count('"') == 4 and "\n" not in abfrage
    assert werte.get("recordSchema", ["x"])[0] != "x" or name in ("fantlab", "openlibrary")


def _dienst(abruf, speicher):
    konfig = konfiguration.laden(CONFIG, WURZEL / "prompts")
    tabellen = Tabellen(speicher, "probe")
    return KatalogDienst(tabellen, konfig.kataloge, abruf, Uhr(), schlaf=lambda s: None)


def test_ausfall_wird_einmal_je_lauf_bemerkt_und_spaeter_nachgeholt():
    speicher, abrufe = Speicher(), []

    def aus(url):
        abrufe.append(url)
        raise netz.KatalogNichtErreichbar("URLError")

    dienst = _dienst(aus, speicher)
    assert dienst.frage("openlibrary", Suche(titel="a")) is None
    assert dienst.frage("openlibrary", Suche(titel="b")) is None
    dienst.spuelen()
    assert len(abrufe) == 1

    dienst = _dienst(lambda url: (200, OPEN_LIBRARY), speicher)
    assert dienst.frage("openlibrary", Suche(titel="a")).saetze[0]["katalognummer"] == "OL1M"
    dienst.spuelen()
    assert sorted(z["status"] or 0 for z in speicher.lesen("probe", "katalogantworten")) == [0, 200]
    # Gespeichertes geht nie noch einmal hinaus
    assert _dienst(None, speicher).gespeichert("openlibrary", Suche(titel="a")) is not None


def test_dauerhafter_fehler_wird_nicht_endlos_gefragt():
    speicher, abrufe = Speicher(), []

    def kaputt(url):
        abrufe.append(url)
        return 503, ""

    for _ in range(5):
        dienst = _dienst(kaputt, speicher)
        dienst.frage("openlibrary", Suche(titel="a"))
        dienst.spuelen()
    assert len(abrufe) == 3


def test_anfragen_an_eine_quelle_haben_abstand(monkeypatch):
    uhr = [1000.0]  # die Zeit steht, außer der Test stellt sie weiter
    monkeypatch.setattr(time, "monotonic", lambda: uhr[0])
    konfig = konfiguration.laden(CONFIG, WURZEL / "prompts")
    pausen = []
    dienst = KatalogDienst(Tabellen(Speicher(), "probe"), konfig.kataloge,
                           lambda url: (200, OPEN_LIBRARY), Uhr(), schlaf=pausen.append)
    dienst.frage("openlibrary", Suche(titel="a"))
    dienst.frage("openlibrary", Suche(titel="b"))
    abstand = konfig.kataloge["openlibrary"]["abstand_sekunden"]
    assert pausen == [pytest.approx(abstand)]
    uhr[0] += abstand + 0.4
    dienst.frage("openlibrary", Suche(titel="c"))
    assert pausen == [pytest.approx(abstand)], "nach dem Abstand wird nicht mehr gewartet"


# --- Mistral ---

ANFRAGE = Anfrage(aufgabe="ruecken_lesen", modell="erfunden-1", prompt="Lies den Rücken.",
                  schema=vertrag.schema("ki/ruecken_lesen"), ausgabe_token_hoechstens=600, bild=b"\xff\xd8x")


class _Netz:
    """Statt der Verbindung: merkt sich die Sendung und liefert, was vorgegeben ist."""

    def __init__(self, antwort):
        self.antwort, self.sendungen = antwort, []

    def __call__(self, sendung, timeout):
        self.sendungen.append(sendung)
        if isinstance(self.antwort, Exception):
            raise self.antwort
        return io.BytesIO(self.antwort)


def _mistral():
    return Mistral("https://api.example.invalid/v1/chat/completions", "nur-ein-testwert", 5)


def test_mistral_schickt_schema_bild_und_auftrag_getrennt(monkeypatch):
    netz_ersatz = _Netz(json.dumps({"choices": [{"message": {"content": '{"a":1}'}}],
                                    "usage": {"prompt_tokens": 11, "completion_tokens": 3}}).encode())
    monkeypatch.setattr(urllib.request.OpenerDirector, "open", netz_ersatz)
    antwort = _mistral().frage(ANFRAGE)
    assert (antwort.inhalt, antwort.eingabe_token, antwort.ausgabe_token) == ('{"a":1}', 11, 3)
    (sendung,) = netz_ersatz.sendungen
    koerper = json.loads(sendung.data)
    assert (koerper["model"], koerper["max_tokens"], koerper["temperature"]) == ("erfunden-1", 600, 0)
    assert koerper["messages"][0] == {"role": "system", "content": "Lies den Rücken."}
    (bild,) = koerper["messages"][1]["content"]
    assert bild["image_url"].startswith("data:image/jpeg;base64,")
    schema = koerper["response_format"]["json_schema"]
    assert schema["strict"] and "$schema" not in schema["schema"]
    assert sendung.get_header("Authorization") == "Bearer nur-ein-testwert"


def test_mistral_bekommt_die_denkstufe_nur_wenn_eine_gesetzt_ist():
    assert "reasoning_effort" not in _mistral().koerper(ANFRAGE)
    assert _mistral().koerper(replace(ANFRAGE, nachdenken="low"))["reasoning_effort"] == "low"


@pytest.mark.parametrize("ende, abgeschnitten", [("length", True), ("stop", False), (None, False)])
def test_mistral_nur_der_text_zaehlt_und_abgeschnitten_wird_erkannt(ende, abgeschnitten):
    """Das Modell denkt zuerst nach; war dabei das Limit erreicht, fehlt der Text."""
    teile = [{"type": "thinking", "thinking": [{"type": "text", "text": "hm"}]}]
    if not abgeschnitten:
        teile.append({"type": "text", "text": "{}"})
    antwort = lies_antwort(json.dumps({"choices": [{"message": {"content": teile}, "finish_reason": ende}],
                                       "usage": {"completion_tokens": 600}}).encode())
    assert (antwort.inhalt, antwort.abgeschnitten) == ("" if abgeschnitten else "{}", abgeschnitten)


def test_mistral_schluessel_geht_nur_ueber_https():
    with pytest.raises(ValueError):
        Mistral("http://api.example.invalid", "x", 5)


def _http(code):
    return urllib.error.HTTPError("https://x", code, "Text mit nur-ein-testwert", {}, io.BytesIO(b""))


@pytest.mark.parametrize("fehler, erwartet, abgerechnet", [
    (_http(401), ModellNichtErreichbar, False),
    (_http(402), ModellNichtErreichbar, False),
    (_http(429), ModellNichtErreichbar, False),
    (_http(500), ModellNichtErreichbar, False),
    (_http(400), ModellLehntAb, None),
    (TimeoutError(), ModellNichtErreichbar, True),
    (urllib.error.URLError("weg"), ModellNichtErreichbar, False),
    # Ohne URLError ist die Anfrage schon draußen
    (ConnectionResetError(), ModellNichtErreichbar, True),
    (ssl.SSLError("abgerissen"), ModellNichtErreichbar, True),
])
def test_mistral_fehler_nennen_keine_inhalte(monkeypatch, fehler, erwartet, abgerechnet):
    monkeypatch.setattr(urllib.request.OpenerDirector, "open", _Netz(fehler))
    with pytest.raises(erwartet) as gefangen:
        _mistral().frage(ANFRAGE)
    assert "testwert" not in str(gefangen.value)
    if abgerechnet is not None:
        assert gefangen.value.abgerechnet == abgerechnet


class _Ueberlastet:
    """Die ersten `mal` Anfragen sind zu viele. Die Uhr läuft nur, während jemand wartet."""

    def __init__(self, monkeypatch, mal):
        self.mal, self.zeit, self.pausen, self.gesendet = mal, 0.0, [], 0
        monkeypatch.setattr(urllib.request.OpenerDirector, "open", lambda *_, **__: self.antworte())

    def antworte(self):
        self.gesendet += 1
        if self.gesendet <= self.mal:
            raise _http(429)
        return io.BytesIO(b'{"choices": [{"message": {"content": "{}"}}]}')

    def schlaf(self, sekunden):
        self.pausen.append(sekunden)
        self.zeit += sekunden

    def mistral(self, geduld):
        return Mistral("https://api.example.invalid/v1", "nur-ein-testwert", 5, geduld=geduld,
                       uhr=lambda: self.zeit, schlaf=self.schlaf)


def test_mistral_wartet_nach_zu_vielen_anfragen_und_fragt_noch_einmal(monkeypatch, caplog):
    caplog.set_level("INFO")
    netz_ersatz = _Ueberlastet(monkeypatch, mal=5)
    assert netz_ersatz.mistral(geduld=180).frage(ANFRAGE).inhalt == "{}"
    assert netz_ersatz.pausen == [5, 10, 20, 40, 40]
    (meldung,) = [r.getMessage() for r in caplog.records]
    assert "429" in meldung and "testwert" not in meldung


def test_mistral_verliert_nach_zu_vielen_anfragen_einmal_die_geduld(monkeypatch):
    netz_ersatz = _Ueberlastet(monkeypatch, mal=99)
    with pytest.raises(ModellNichtErreichbar, match="HTTP 429") as gefangen:
        netz_ersatz.mistral(geduld=60).frage(ANFRAGE)
    assert not gefangen.value.abgerechnet
    assert netz_ersatz.pausen == [5, 10, 20], "Noch einmal 40 Sekunden wären zu lang"


def test_mistral_gibt_nicht_auf_solange_andere_antwort_bekommen(monkeypatch):
    """Einer hat jedes Mal Pech, dazwischen kommen andere durch: Das Modell ist erreichbar."""
    netz_ersatz = _Ueberlastet(monkeypatch, mal=0)
    mistral = netz_ersatz.mistral(geduld=60)
    absagen = iter([True, False] * 30)  # abwechselnd der mit dem Pech und ein anderer

    def antworte():
        netz_ersatz.mal = netz_ersatz.gesendet + next(absagen, False)
        return _Ueberlastet.antworte(netz_ersatz)

    def schlaf(sekunden):
        netz_ersatz.schlaf(sekunden)
        mistral.frage(ANFRAGE)

    netz_ersatz.antworte, mistral._schlaf = antworte, schlaf
    assert mistral.frage(ANFRAGE).inhalt == "{}"
    assert netz_ersatz.pausen == [5] * 30, "Kommt etwas durch, beginnt die Pause wieder kurz"


def test_mistral_waehrend_einer_wartet_fragt_auch_kein_anderer(monkeypatch):
    netz_ersatz = _Ueberlastet(monkeypatch, mal=1)
    mistral = netz_ersatz.mistral(geduld=180)
    zweiter = []

    def schlaf(sekunden):
        if not zweiter:  # der erste wartet, jetzt kommt ein anderer Aufruf dazu
            zweiter.append("wartet auch")
            mistral.frage(ANFRAGE)
            assert netz_ersatz.pausen == [5] and netz_ersatz.gesendet == 2
        else:
            netz_ersatz.schlaf(sekunden)

    mistral._schlaf = schlaf
    assert mistral.frage(ANFRAGE).inhalt == "{}"
    assert netz_ersatz.pausen == [5] and netz_ersatz.gesendet == 3


def test_nach_einem_erfolg_waechst_die_pause_wieder_und_die_geduld_laeuft_ab(monkeypatch):
    netz_ersatz = _Ueberlastet(monkeypatch, mal=1)
    mistral = netz_ersatz.mistral(geduld=60)

    def schlaf(sekunden):
        netz_ersatz.schlaf(sekunden)
        if len(netz_ersatz.pausen) == 1:
            mistral.frage(ANFRAGE)  # einmal kommt ein anderer durch, danach niemand mehr
            netz_ersatz.mal = 99

    mistral._schlaf = schlaf
    with pytest.raises(ModellNichtErreichbar, match="HTTP 429"):
        mistral.frage(ANFRAGE)
    assert netz_ersatz.pausen == [5, 5, 10, 20]


def test_die_geduld_zaehlt_die_wirkliche_zeit_nicht_nur_die_eigenen_pausen(monkeypatch):
    netz_ersatz = _Ueberlastet(monkeypatch, mal=99)
    echt = netz_ersatz.antworte

    def antworte():
        netz_ersatz.zeit += 30  # auch das Absagen dauert
        return echt()

    netz_ersatz.antworte = antworte
    with pytest.raises(ModellNichtErreichbar, match="HTTP 429"):
        netz_ersatz.mistral(geduld=60).frage(ANFRAGE)
    assert netz_ersatz.pausen == [5, 10]


class _Zeit:
    """Künstliche Zeit für echte Threads: Immer läuft genau einer, und schlafen alle, springt die Uhr."""

    def __init__(self):
        self.jetzt, self._sperre, self._schlafend, self._nr = 0.0, threading.Lock(), [], itertools.count()

    def _wecke(self):
        if self._schlafend:
            self.jetzt, _, wecker = heapq.heappop(self._schlafend)
            wecker.set()

    def _stelle(self, sekunden) -> threading.Event:
        wecker = threading.Event()
        heapq.heappush(self._schlafend, (self.jetzt + sekunden, next(self._nr), wecker))
        return wecker

    def schlaf(self, sekunden):
        with self._sperre:
            wecker = self._stelle(sekunden)
            self._wecke()
        assert wecker.wait(20)

    def lauf(self, aufrufe):
        """`aufrufe`: je Name `(Beginn, Funktion)`; kehrt zurück, wenn alle fertig sind."""
        def rahmen(wecker, arbeit):
            assert wecker.wait(20)
            try:
                arbeit()
            finally:
                with self._sperre:
                    self._wecke()

        faeden = [threading.Thread(target=rahmen, name=name, args=(self._stelle(beginn), arbeit), daemon=True)
                  for name, (beginn, arbeit) in aufrufe.items()]
        for f in faeden:
            f.start()
        self._wecke()
        for f in faeden:
            f.join(20)
            assert not f.is_alive()


def _sendungen(monkeypatch, beginn, dauer, erst_ab):
    """Wann wer fragt. `dauer`: bis die Antwort da ist; vor `erst_ab` ist jede ein „zu viele Anfragen“."""
    zeit, gesendet = _Zeit(), {name: [] for name in beginn}

    def sende(*_, **__):
        name = threading.current_thread().name
        gesendet[name].append(round(zeit.jetzt, 1))
        gut = zeit.jetzt >= erst_ab.get(name, 0)
        zeit.schlaf(dauer[name] if len(gesendet[name]) == 1 else 0.1)
        if not gut:
            raise _http(429)
        return io.BytesIO(b'{"choices": [{"message": {"content": "{}"}}]}')

    monkeypatch.setattr(urllib.request.OpenerDirector, "open", sende)
    m = Mistral("https://api.example.invalid/v1", "nur-ein-testwert", 5, geduld=180, uhr=lambda: zeit.jetzt,
                schlaf=zeit.schlaf)
    zeit.lauf({name: (wann, lambda: m.frage(ANFRAGE)) for name, wann in beginn.items()})
    return gesendet


def test_kommt_einer_durch_beginnt_die_pause_fuer_alle_wieder_kurz(monkeypatch):
    """A und B werden zugleich abgelehnt, C bekommt dazwischen seine Antwort."""
    gesendet = _sendungen(monkeypatch, {"A": 0, "B": 0, "C": 0}, {"A": 1, "B": 1, "C": 20}, {"A": 45, "B": 45})
    assert gesendet["A"] == gesendet["B"] == [0, 6, 16.1, 36.2, 41.3, 51.4]


def test_eine_spaete_absage_verlaengert_die_pause_und_verkuerzt_sie_nie(monkeypatch):
    """B war schon unterwegs: Die Absage kommt, während A wartet. C kommt erst später dazu."""
    gesendet = _sendungen(monkeypatch, {"A": 0, "B": 0, "C": 9}, {"A": 1, "B": 4, "C": 0.1}, {"A": 9, "B": 9})
    assert gesendet == {"A": [0, 9], "B": [0, 9], "C": [9]}
    # A wartet schon 20 Sekunden, B bekommt seine erste Absage: Auch C fragt erst nach den 20
    gesendet = _sendungen(monkeypatch, {"A": 0, "B": 0, "C": 24}, {"A": 1, "B": 18, "C": 0.1}, {"A": 30, "B": 30})
    assert gesendet == {"A": [0, 6, 16.1, 36.2], "B": [0, 36.2], "C": [36.2]}


def test_die_geduld_steht_in_der_konfiguration(monkeypatch):
    konfig = konfiguration.laden(CONFIG, WURZEL / "prompts")
    monkeypatch.setenv(konfig.ki["schluessel_variable"], "nur-ein-testwert")
    modell, _ = cli._anschluesse(konfig)
    assert modell._geduld == konfig.ki["zu_viele_anfragen_geduld_sekunden"] > 60


@pytest.mark.parametrize("roh", [b"", b"[]", b'{"choices": []}', b'{"choices": [{}]}'])
def test_mistral_unerwartete_form_ergibt_eine_leere_antwort(roh):
    assert lies_antwort(roh).inhalt is None
