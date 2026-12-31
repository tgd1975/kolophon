"""Spricht mit dem Server über HTTP nach contracts/api, so wie es die App tut."""
import hashlib
import http.client
import json
import uuid
from datetime import UTC, datetime

_JSON = {"Content-Type": "application/json"}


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

    def _verbindung(self, zeit: float = 120) -> http.client.HTTPConnection:
        return http.client.HTTPConnection("127.0.0.1", self.port, timeout=zeit)

    def roh(self, methode: str, pfad: str, koerper: bytes | None = None,
            kopf: dict | None = None, zeit: float = 120) -> tuple[int, bytes]:
        verbindung = self._verbindung(zeit)
        try:
            verbindung.request(methode, pfad, koerper,
                               {"X-Kolophon-Geraet": self._schluessel, **(kopf or {})})
            antwort = verbindung.getresponse()
            return antwort.status, antwort.read()
        finally:
            verbindung.close()

    def anfrage(self, methode: str, pfad: str, koerper=None, zeit: float = 120) -> tuple[int, dict]:
        daten = None if koerper is None else json.dumps(koerper).encode()
        status, inhalt = self.roh(methode, pfad, daten, _JSON if daten else None, zeit)
        return status, json.loads(inhalt)

    def hole(self, pfad: str) -> dict:
        status, antwort = self.anfrage("GET", pfad)
        if status != 200:
            raise RuntimeError(f"GET {pfad}: {status} {antwort.get('code')}")
        return antwort

    def anlegen(self, aufnahme: Aufnahme) -> int:
        return self.anfrage("POST", "/v1/captures", aufnahme.anlage)[0]

    def stand(self, aufnahme: Aufnahme) -> dict:
        return self.hole(f"/v1/captures/{aufnahme.nummer}")

    def abschliessen(self, aufnahme: Aufnahme) -> int:
        return self.anfrage("POST", f"/v1/captures/{aufnahme.nummer}/abschluss", aufnahme.abschluss)[0]

    def bild(self, aufnahme: Aufnahme, bild: str) -> int:
        inhalt = aufnahme.inhalte[bild]
        return self.roh("PUT", f"/v1/captures/{aufnahme.nummer}/bilder/{bild}", inhalt,
                        {"X-Kolophon-SHA256": hashlib.sha256(inhalt).hexdigest()})[0]

    def halber_upload(self, aufnahme: Aufnahme, bild: str,
                      inhalt: bytes) -> http.client.HTTPConnection:
        """Sendet den halben Körper und hört auf. Schließen ist dann der Netzausfall."""
        verbindung = self._verbindung()
        verbindung.putrequest("PUT", f"/v1/captures/{aufnahme.nummer}/bilder/{bild}")
        for name, wert in (("X-Kolophon-Geraet", self._schluessel),
                           ("X-Kolophon-SHA256", hashlib.sha256(inhalt).hexdigest()),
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
            raise RuntimeError(f"Ereignisse: {status} {antwort.get('code')}")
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
        return {e["exemplar"]: e
                for e in self.alle("/v1/verkauf/vorschlaege", "eintraege", "weiter", "ab")}

    def listen(self) -> dict[str, dict]:
        """Je Exemplar in einer ISBN-Liste sein Eintrag."""
        return {e["exemplar"]: e
                for liste in self.hole("/v1/verkauf/listen")["listen"] for e in liste["eintraege"]}
