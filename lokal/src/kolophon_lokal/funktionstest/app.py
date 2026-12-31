"""Spricht mit dem Server über HTTP nach contracts/api, so wie es die App tut."""
import hashlib
import http.client
import json
import re
import uuid
from datetime import UTC, datetime

import kolophon_contracts as vertrag
from jsonschema import ValidationError

from .pruefung import je_exemplar

_JSON = {"Content-Type": "application/json"}
_BILD = {"Content-Type": "image/jpeg"}
_ZEIT = 30  # so lange wartet die App (apps/, ApiKlient.kt)
# Womit der Server laut contracts/api auf welche Route antwortet, wenn es gelingt
_ANTWORTEN = [(methode, re.compile(pfad), f"api/{name}") for methode, pfad, name in (
    ("GET", "/v1/info", "Info"),
    ("POST", "/v1/captures", "AufnahmeStand"),
    ("GET", "/v1/captures/[^/]+", "AufnahmeStand"),
    ("PUT", "/v1/captures/[^/]+/bilder/[^/]+", "BildStand"),
    ("POST", "/v1/captures/[^/]+/abschluss", "AufnahmeStand"),
    ("GET", "/v1/results", "Rueckmeldungen"),
    ("GET", "/v1/changes", "Aenderungen"),
    ("POST", "/v1/events", "EreignisAntwort"),
    ("GET", "/v1/verkauf/vorschlaege", "VerkaufsVorschlaege"),
    ("GET", "/v1/verkauf/listen", "IsbnListen"),
    ("GET", "/v1/verkauf/besondere", "Besondere"),
    ("GET", "/v1/verkauf/kennzahlen", "Kennzahlen"),
)]


def fehlercode(antwort: dict) -> str | None:
    return antwort.get("fehler", {}).get("code")


def _lies(methode: str, pfad: str, status: int, inhalt: bytes) -> dict:
    """Die Antwort, geprüft gegen den Vertrag."""
    antwort = json.loads(inhalt)
    route = pfad.partition("?")[0]
    name = "api/Fehler" if status >= 400 else next(
        n for m, muster, n in _ANTWORTEN if m == methode and muster.fullmatch(route))
    try:
        vertrag.pruefe(name, antwort)
    except ValidationError:
        raise RuntimeError(f"{methode} {route}: Die Antwort {status} passt nicht zu {name}.") from None
    return antwort


def jetzt() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


class Aufnahme:
    """Was die App zu einer Aufnahme behält und nach einem Abbruch unverändert noch einmal sendet."""

    def __init__(self, sammlung: str, geraet: str, art: str, standort: dict, bilder: list):
        """`bilder`: je Bild (Inhalt, Angaben zum Abschluss)."""
        self.nummer = str(uuid.uuid4())
        self.inhalte = {str(uuid.uuid4()): inhalt for inhalt, _ in bilder}
        self.anlage = {"aufnahme": self.nummer, "sammlung": sammlung, "geraet": geraet,
                       "art": art, "standort": standort, "begonnen": jetzt()}
        angaben = [
            {"bild": nummer, "sha256": hashlib.sha256(inhalt).hexdigest(), "aufgenommen": jetzt(),
             **{n: w for n, w in zusatz.items() if w is not None}}
            for (nummer, inhalt), (_, zusatz) in zip(self.inhalte.items(), bilder)]
        self.abschluss = {"anzahl": len(angaben), "abgeschlossen": jetzt(), "bilder": angaben}

    @property
    def bilder(self) -> list[str]:
        return list(self.inhalte)

    @property
    def summen(self) -> list[str]:
        return [b["sha256"] for b in self.abschluss["bilder"]]


class App:
    """Ein Handy mit dem Geräteschlüssel einer Sammlung."""

    def __init__(self, port: int, schluessel: str, sammlung: str):
        self.port, self.sammlung = port, sammlung
        self.geraet = str(uuid.uuid4())
        self._schluessel = schluessel

    def _verbindung(self, zeit: float = _ZEIT) -> http.client.HTTPConnection:
        return http.client.HTTPConnection("127.0.0.1", self.port, timeout=zeit)

    def roh(self, methode: str, pfad: str, koerper: bytes | None = None,
            kopf: dict | None = None, zeit: float = _ZEIT) -> tuple[int, bytes]:
        verbindung = self._verbindung(zeit)
        try:
            verbindung.request(methode, pfad, koerper,
                               {"X-Kolophon-Geraet": self._schluessel, **(kopf or {})})
            antwort = verbindung.getresponse()
            return antwort.status, antwort.read()
        finally:
            verbindung.close()

    def anfrage(self, methode: str, pfad: str, koerper=None) -> tuple[int, dict]:
        daten = None if koerper is None else json.dumps(koerper).encode()
        status, inhalt = self.roh(methode, pfad, daten, _JSON if daten else None)
        return status, _lies(methode, pfad, status, inhalt)

    def hole(self, pfad: str) -> dict:
        status, antwort = self.anfrage("GET", pfad)
        if status != 200:
            raise RuntimeError(f"GET {pfad}: {status} {fehlercode(antwort)}")
        return antwort

    def anlegen(self, aufnahme: Aufnahme) -> int:
        return self.anfrage("POST", "/v1/captures", aufnahme.anlage)[0]

    def stand(self, aufnahme: Aufnahme) -> dict:
        return self.hole(f"/v1/captures/{aufnahme.nummer}")

    def abschliessen(self, aufnahme: Aufnahme) -> int:
        return self.anfrage("POST", f"/v1/captures/{aufnahme.nummer}/abschluss", aufnahme.abschluss)[0]

    def bild(self, aufnahme: Aufnahme, bild: str) -> int:
        inhalt = aufnahme.inhalte[bild]
        pfad = f"/v1/captures/{aufnahme.nummer}/bilder/{bild}"
        status, antwort = self.roh(
            "PUT", pfad, inhalt, _BILD | {"X-Kolophon-SHA256": hashlib.sha256(inhalt).hexdigest()})
        _lies("PUT", pfad, status, antwort)
        return status

    def halber_upload(self, aufnahme: Aufnahme, bild: str,
                      inhalt: bytes) -> http.client.HTTPConnection:
        """Sendet den halben Körper und hört auf. Schließen ist dann der Netzausfall."""
        verbindung = self._verbindung()
        verbindung.putrequest("PUT", f"/v1/captures/{aufnahme.nummer}/bilder/{bild}")
        for name, wert in (("X-Kolophon-Geraet", self._schluessel),
                           ("X-Kolophon-SHA256", hashlib.sha256(inhalt).hexdigest()),
                           *_BILD.items(),
                           ("Content-Length", str(len(inhalt)))):
            verbindung.putheader(name, wert)
        verbindung.endheaders()
        verbindung.send(inhalt[: len(inhalt) // 2])
        return verbindung

    def ereignis(self, art: str, daten: dict) -> dict:
        return {"kennung": str(uuid.uuid4()), "geraet": self.geraet, "zeitpunkt": jetzt(),
                "sammlung": self.sammlung, "art": art, "daten": daten}

    def sende(self, ereignisse: list[dict]) -> list[tuple[str, str | None]]:
        """Je Ereignis Ergebnis und Grund."""
        status, antwort = self.anfrage("POST", "/v1/events", {"ereignisse": ereignisse})
        if status != 200:
            raise RuntimeError(f"Ereignisse: {status} {fehlercode(antwort)}")
        return [(e["ergebnis"], e["grund"]) for e in antwort["ergebnisse"]]

    def alle(self, pfad: str, liste: str, naechste: str, parameter: str) -> list[dict]:
        """Seitenweise bis zum Ende: vorschlaege (`ab`), results und changes (`since`)."""
        gefunden, weiter = [], None
        while True:
            zusatz = "" if weiter is None else f"&{parameter}={weiter}"
            seite = self.hole(f"{pfad}?limit=500{zusatz}")
            gefunden += seite[liste]
            mehr = seite.get("weitere", seite[naechste] is not None)
            if not mehr:
                return gefunden
            weiter = seite[naechste]

    def vorschlaege(self) -> dict[str, dict]:
        return je_exemplar(self.alle("/v1/verkauf/vorschlaege", "eintraege", "weiter", "ab"))

    def listen(self) -> dict[str, dict]:
        """Je Exemplar in einer ISBN-Liste sein Eintrag."""
        return je_exemplar([e for liste in self.hole("/v1/verkauf/listen")["listen"]
                            for e in liste["eintraege"]])
