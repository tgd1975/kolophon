"""Ein Server ohne Netz. Was er bekommt und was er antwortet, wird gegen `contracts/` geprüft.

Alle Titel, Namen, ISBNs und Kennungen sind erfunden.
"""
import itertools
import json
import time
import uuid
from datetime import UTC, datetime, timedelta
from email.utils import format_datetime
from urllib.parse import parse_qs, urlsplit

import kolophon_contracts as vertrag
from fastapi.testclient import TestClient
from kolophon_core.ereignisse import AppEreignis
from kolophon_core.regalplan import regalplan, stimmig, vergebene_kennungen

import bilder

from kolophon_serienscan.betrieb import Kamerabetrieb
from kolophon_serienscan.sammlungen import Sammlungen
from kolophon_serienscan.server import NichtErreichbar
from kolophon_serienscan.server import Server as Anschluss
from kolophon_serienscan.sitzung import Sitzung
from kolophon_serienscan.strichcode import Fund
from kolophon_serienscan.warteschlange import Warteschlange
from kolophon_serienscan.web import create_app
from kunstkamera import Kunstkamera

SCHLUESSEL = "nur-fuer-tests-ohne-wert"
BILD = "ab" * 32
ISBN = "9783000000003"
ANDERE = "9783000000010"
DRITTE = "9783000000027"
ZEIT = "2027-01-01T10:00:00Z"
TEXT = "ISBN 978-3-00-000000-3"  # gedruckt: ISBN
TEXT_ANDERE = "ISBN 978-3-00-000001-0"  # gedruckt: ANDERE


def kennung(n: int) -> str:
    return str(uuid.UUID(int=0x11111111_1111_4111_8111_000000000000 + n))


def ausgabe(n: int, isbn=None, titel="Der Garten der Zahlen", autoren=("Vera Muster",)) -> dict:
    return {
        "ausgabe": kennung(1000 + n), "autoren": list(autoren), "uebersetzer": [], "illustratoren": [],
        "titel": titel, "originaltitel": None, "originalsprache": None, "reihe": None, "band": None,
        "verlag": None, "auflage": None, "erscheinungsjahr": None, "druckjahr": None, "isbn": isbn,
        "sprache": "de", "originalschreibweise": None, "umschrift": None, "quelle": "dnb",
        "katalognummer": None,
    }


def kandidat(a: dict) -> dict:
    felder = ("ausgabe", "quelle", "katalognummer", "autoren", "titel", "verlag", "auflage",
              "erscheinungsjahr", "isbn", "sprache")
    return {**{f: a[f] for f in felder}, "begruendung": None}


def exemplar(n: int, *, kasten="K01", boden="B1", position=1, titel=None, autor=None, ausgabe=None,
             gescannt=None, bild=BILD, status="offen", raum=None) -> dict:
    return {
        "exemplar": kennung(n), "ausgabe": ausgabe and ausgabe["ausgabe"], "aufnahme": kennung(900),
        "standort": {"raum": raum, "kasten": kasten, "boden": boden, "reihe": 1, "position": position},
        "status": status, "erkennung": "unsicher", "bestaetigt": False,
        "gelesen": {"autor": autor, "titel": titel, "verlag": None, "sprache": "de"},
        "zustand": None, "signiert": None, "widmung": None, "isbn_gescannt": gescannt,
        "vorgemerkt": False, "entscheidung": None, "paket": None, "angenommen": None,
        "ruecken_bild": bild,
    }


def meldung(e: dict, vorschlaege=(), ausgabe_=None, titel=None, autor=None) -> dict:
    return {
        "exemplar": e["exemplar"], "aufnahme": e["aufnahme"], "standort": e["standort"],
        "erkennung": e["erkennung"], "bestaetigt": e["bestaetigt"],
        "autor": autor or e["gelesen"]["autor"], "titel": titel or e["gelesen"]["titel"],
        "verlag": None, "sprache": "de", "schrift": None,
        "ausgabe": ausgabe_ and kandidat(ausgabe_),
        "vorschlaege": [kandidat(a) for a in vorschlaege], "vorgemerkt": False,
        "ruecken_bild": e["ruecken_bild"],
    }


class Server:
    def __init__(self, exemplare=(), ausgaben=(), meldungen=()):
        self.exemplare, self.ausgaben, self.meldungen = list(exemplare), list(ausgaben), list(meldungen)
        self.zweck, self.sammlung, self.name = "aufloesen", "probe", "Probe"
        self.schluessel = SCHLUESSEL
        self.plan = False  # Fähigkeit `shelves`
        self.regale_weg = False  # nur /v1/shelves antwortet nicht
        self.regale_kaputt: bytes | None = None  # oder so etwas
        self.regal_ereignisse: list[dict] = []  # was vorher schon angenommen war
        self.datenbestand = kennung(500)
        self.stand: str | None = ZEIT  # Beginn des letzten Laufs
        self.uhr = datetime(2027, 1, 1, 10, 0, 10, tzinfo=UTC)  # Kopf `Date` seiner Antworten
        self.weg = False  # nicht erreichbar
        self.verliert = False  # nimmt Ereignisse an, die Antwort kommt nicht an
        self.fehlerstatus: int | None = None  # antwortet auf alles damit
        self.ablehnen: str | None = None  # Grund für jedes neue Ereignis
        self.ereignisse: dict[str, dict] = {}
        self.anfragen: list[tuple[str, str]] = []

    def sende(self, methode, url, koepfe, koerper=None):
        if self.weg:
            raise NichtErreichbar("ConnectionRefusedError")
        teile = urlsplit(url)
        self.anfragen.append((methode, url))
        assert self.schluessel not in url and self.schluessel.encode() not in (koerper or b"")
        if self.fehlerstatus:
            return self.fehlerstatus, "", b"", None
        if koepfe.get("X-Kolophon-Geraet") != self.schluessel:
            return self._json(401, "api/Fehler", {"fehler": {
                "code": "nicht_angemeldet", "meldung": "Der Geräteschlüssel gilt nicht.", "details": None}})
        pfad, frage = teile.path, parse_qs(teile.query)
        if pfad == "/v1/info":
            return self._json(200, "api/Info", self._info())
        if pfad in ("/v1/changes", "/v1/results"):
            return self._seite(pfad, int(frage.get("since", ["0"])[0]))
        if pfad == "/v1/shelves":
            assert self.plan, "Ohne die Fähigkeit shelves fragt niemand danach"
            if self.regale_weg:
                raise NichtErreichbar("TimeoutError")
            if self.regale_kaputt is not None:
                return 200, "application/json", self.regale_kaputt, None
            return self._json(200, "api/Regale", self._regale())
        if pfad.startswith("/v1/images/"):
            if pfad.rsplit("/", 1)[1] != BILD:
                return 404, "application/json", b"{}", None
            return 200, "image/jpeg", b"\xff\xd8\xff\xe0kein-echtes-bild", None
        if pfad == "/v1/events" and methode == "POST":
            antwort = self._nimm(json.loads(koerper))
            if self.verliert:
                raise NichtErreichbar("TimeoutError")
            return antwort
        raise AssertionError(f"unerwartet: {methode} {pfad}")

    def _json(self, status, schema, daten):
        vertrag.pruefe(schema, daten)
        datum = self.uhr and format_datetime(self.uhr, usegmt=True)
        return status, "application/json", json.dumps(daten).encode(), datum

    def _info(self):
        return {
            "backend": "lokal", "version": "1.0.0", "api": "v1", "mindestversion_app": "0.1.0",
            "faehigkeiten": ["captures", "results", "changes", "events", "images", *["shelves"] * self.plan],
            "sammlung": {"kennung": self.sammlung, "name": self.name, "zweck": self.zweck},
            "stand": self.stand, "datenbestand": self.datenbestand, "letzte_aenderung": 100,
            "letzte_rueckmeldung": 100,
            "grenzen": {"bild_bytes": 1, "bild_pixel": 1, "bilder_je_aufnahme": 1, "json_bytes": 1_000_000},
        }

    def _regale(self):
        """Wie der echte Server: aus den angenommenen Ereignissen, mit der Funktion aus core/."""
        angenommene = self.regal_ereignisse + [
            e for e in self.ereignisse.values() if e["art"].startswith("regal_")]
        zeitpunkte = {e["kennung"]: e["zeitpunkt"] for e in angenommene}
        ereignisse = [AppEreignis(
            kennung=e["kennung"], geraet=e["geraet"], zeitpunkt=datetime.fromisoformat(e["zeitpunkt"]),
            art=e["art"], daten=e["daten"]) for e in angenommene]
        return {
            "regale": [dict(r.daten) | {"zeitpunkt": zeitpunkte[r.ereignis.kennung],
                                        "kaesten": list(r.kaesten)} for r in regalplan(ereignisse)],
            "vergeben": [{"kasten": k, "boeden": list(b)}
                         for k, b in vergebene_kennungen(ereignisse).items()],
        }

    def _alle(self, pfad):
        if pfad == "/v1/changes":
            eintraege = [("ausgabe", a["ausgabe"], a) for a in self.ausgaben]
            eintraege += [("exemplar", e["exemplar"], e) for e in self.exemplare]
        else:
            eintraege = [("buch", m["exemplar"], m) for m in self.meldungen]
        return [{"nummer": n, "zeitpunkt": ZEIT, "art": art, "kennung": k, "geloescht": False, "daten": d}
                for n, (art, k, d) in enumerate(eintraege, 1)]

    def _seite(self, pfad, seit):
        """Zwei Einträge je Seite, damit auch das Blättern geprüft ist."""
        offen = [e for e in self._alle(pfad) if e["nummer"] > seit]
        seite = offen[:2]
        schema = "api/Aenderungen" if pfad == "/v1/changes" else "api/Rueckmeldungen"
        return self._json(200, schema, {
            "eintraege": seite, "naechste": seite[-1]["nummer"] if seite else seit,
            "weitere": len(offen) > len(seite)})

    def _nimm(self, stapel):
        vertrag.pruefe("api/EreignisStapel", stapel)
        ergebnisse = []
        for stelle, e in enumerate(stapel["ereignisse"]):
            vertrag.pruefe("ereignisse/ereignis", e)
            assert e["sammlung"] == self.sammlung, "Eingabe einer anderen Sammlung"
            widerspruch = e["art"] == "regal_beschrieben" and not stimmig(e["daten"])
            if e["kennung"] in self.ereignisse:
                assert self.ereignisse[e["kennung"]] == e, "gleiche Kennung, anderer Inhalt"
                ergebnis, grund = "bekannt", None
            elif self.ablehnen or widerspruch:
                ergebnis, grund = "abgelehnt", self.ablehnen or "plan_widerspruechlich"
            else:
                self.ereignisse[e["kennung"]] = e
                ergebnis, grund = "angenommen", None
            ergebnisse.append({"stelle": stelle, "kennung": e["kennung"], "ergebnis": ergebnis,
                               "grund": grund, "meldung": grund and "Abgelehnt."})
        return self._json(200, "api/EreignisAntwort", {"ergebnisse": ergebnisse})


GARTEN = {"titel": "Der Garten der Zahlen", "autoren": ["Vera Muster"], "sprache": "de"}


def kasten():
    """1: ISBN steht fest. 2: zwei mögliche Ausgaben. 3: nur gelesener Titel. 4: anderer Kasten."""
    a = ausgabe(1, ISBN, "Das erste Buch")
    b1, b2 = ausgabe(2, ANDERE, "Das zweite Buch"), ausgabe(3, None, "Das zweite Buch")
    e1 = exemplar(1, ausgabe=a, titel="Das erste Buch", autor="Otto Beispiel", position=1)
    e2 = exemplar(2, titel="Das zweite Buch", autor="Otto Beispiel", position=2)
    e3 = exemplar(3, titel="Garten der Zahlen", autor="Muster, Vera", position=3)
    e4 = exemplar(4, kasten="K02", titel="Fern", position=1)
    return Server(
        [e1, e2, e3, e4], [a], [meldung(e2, vorschlaege=[b1, b2])])


class Texterkennung:
    """Liefert der Reihe nach vorgegebene Zeilen und hält fest, welche Bilder sie bekam."""

    def __init__(self, *lesungen):
        self.lesungen, self.bilder = list(lesungen), []

    def __call__(self, bild):
        self.bilder.append(bild)
        zeilen = self.lesungen.pop(0) if self.lesungen else []
        return [([[10, 10], [200, 10], [200, 40], [10, 40]], z) for z in zeilen]


class Strichcodes:
    """Ein Strichcodeleser, der je Bild Vorgegebenes findet, danach nichts mehr."""

    def __init__(self, *funde, kasten=None):
        self.funde, self.kasten, self.bilder = list(funde), kasten, 0

    def lies(self, grau, gruendlich=True):
        self.bilder += 1
        return Fund(frozenset(self.funde.pop(0) if self.funde else ()), self.kasten)


class Fest:
    """Schärfe, die nichts sucht."""

    vorlaeufig, wert = False, 60

    def __init__(self, sucht=False):
        self.sucht = sucht

    def schritt(self, grau, gelesen, jetzt):
        pass


ADRESSE = "http://127.0.0.1:8765"
ZUFALL = "zufall-nur-fuer-den-test"
LEER = bilder.kamerabild()


class Aufbau:
    def __init__(self, ordner, konfig, kamera=None):
        a = ausgabe(1, ISBN, "<img src=x onerror=alert(1)>")
        self.fern = Server(
            [exemplar(1, ausgabe=a, titel="<b>Böse</b>"), exemplar(2, position=2)], [a])
        self.schlange = Warteschlange(ordner)
        self.schlange.merke("schaerfe", 60)  # schon eingestellt
        self.sitzung = Sitzung(
            Anschluss("http://127.0.0.1:8000", SCHLUESSEL, self.fern.sende), self.schlange)
        self.sitzung.verbinde()
        self.kamera = kamera or Kunstkamera([LEER])
        self.betrieb = Kamerabetrieb(
            konfig, lambda: self.kamera, self.schlange, self.sitzung.lies, ocr=lambda bild: [],
            hefte=self.sitzung, fragen=self.sitzung, noch=self.sitzung.liegt_noch)
        self.sammlungen = Sammlungen([self.sitzung], self.schlange)
        self.app = create_app(self.sammlungen, self.betrieb, konfig, port=8765, zufall=ZUFALL)

    def seite(self, angemeldet=True):
        seite = TestClient(self.app, base_url=ADRESSE, follow_redirects=False)
        if angemeldet:
            seite.get(f"/start?zufall={ZUFALL}")
        seite.headers["Origin"] = ADRESSE
        return seite


def warte(bedingung, sekunden=8.0):
    ende = time.monotonic() + sekunden
    while time.monotonic() < ende:
        if ergebnis := bedingung():
            return ergebnis
        time.sleep(0.02)
    raise AssertionError("nicht eingetreten")


def regal(n=1, *kaesten, wohnung="Wohnung 1", zimmer="Zimmer 1", name="Regal 1") -> dict:
    """`daten` eines schon angenommenen `regal_beschrieben`."""
    return {"regal": kennung(3000 + n), "wohnung": wohnung, "zimmer": zimmer, "name": name,
            "kaesten": list(kaesten)}


def regalkasten(code, buchstabe="A", spalte=1, ebene=1, faecher=("B1", "B2"), aufsatz=False) -> dict:
    return {"kasten": code, "buchstabe": buchstabe, "spalte": spalte, "ebene": ebene, "aufsatz": aufsatz,
            "faecher": [{"boden": b} for b in faecher]}


def plane(fern: Server, *regale) -> Server:
    """Der Server kann Regalpläne und hat diese schon angenommen."""
    fern.plan = True
    for daten_ in regale:
        n = len(fern.regal_ereignisse) + 1
        fern.regal_ereignisse.append({
            "kennung": kennung(4000 + n), "geraet": kennung(1), "zeitpunkt": f"2026-12-01T10:00:{n:02d}Z",
            "sammlung": fern.sammlung, "art": "regal_beschrieben", "daten": daten_})
    return fern


class Welt:
    """Eine Sitzung am nachgestellten Server; der Katalog antwortet erst bei `nachschlagen_fertig`."""

    def __init__(self, ordner, fern, katalog=None):
        self.ordner, self.fern, self.spaeter = ordner, fern, []
        self.gefragt = []
        self.katalog = katalog or {}
        self.katalog_fragt = lambda isbn: self.katalog.get(isbn, [])  # ersetzbar: Ausfall, Eingriff
        self.reihen, self.reihen_gefragt = {}, []  # ISSN: Name laut ZDB
        takt, nummern = itertools.count(), itertools.count(1)
        self.sitzung = Sitzung(
            Anschluss("http://127.0.0.1:8000", SCHLUESSEL, fern.sende),
            Warteschlange(ordner),
            nachschlagen=self._frage,
            reihenname=self._reihe,
            hintergrund=self.spaeter.append,
            uhr=lambda: datetime(2027, 1, 1, 10, tzinfo=UTC) + timedelta(seconds=next(takt)),
            neue_kennung=lambda: kennung(7000 + next(nummern) + 100 * len(list(ordner.rglob("*.json")))),
        )

    def _frage(self, isbn):
        self.gefragt.append(isbn)
        return self.katalog_fragt(isbn)

    def _reihe(self, issn):
        self.reihen_gefragt.append(issn)
        return self.reihen.get(issn)

    def start(self, code="K01"):
        self.sitzung.verbinde()
        self.sitzung.waehle(code, None)
        return self

    def lies(self, isbn):
        self.sitzung.lies(isbn)
        return self.sitzung.ansicht()["meldungen"][-1]

    def nachschlagen_fertig(self):
        while self.spaeter:
            self.spaeter.pop(0)()

    def sende(self):
        self.sitzung.sende()
        return list(self.fern.ereignisse.values())

    @property
    def zweifel(self):
        return self.sitzung.ansicht()["zweifel"]


def daten(ereignisse):
    return [(e["art"], e["daten"]) for e in ereignisse]
