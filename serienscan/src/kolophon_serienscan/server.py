"""Der Server, nur über den Vertrag (contracts/api/openapi.yaml).

Der Geräteschlüssel steht allein im Kopf der Anfrage, nie in einer Adresse oder Meldung. Einer
Weiterleitung folgt niemand, und kein Proxy aus der Umgebung sieht die Anfrage.
"""
import email.utils
import http.client
import json
import urllib.error
import urllib.request
from datetime import UTC
from urllib.parse import urlencode, urlsplit

KOPF = "X-Kolophon-Geraet"
_HOECHSTENS_BYTES = 50_000_000
_EIGENER_RECHNER = ("127.0.0.1", "localhost", "::1")


class NichtErreichbar(Exception):
    pass


class ServerFehler(Exception):
    def __init__(self, status: int):
        super().__init__(f"Der Server antwortet mit {status}.")
        self.status = status


def ist_eigener_rechner(wert: str) -> bool:
    return urlsplit(wert).hostname in _EIGENER_RECHNER


def adresse(wert: str) -> str:
    """Ohne Verschlüsselung nur der eigene Rechner; keine Zugangsdaten und Abfragen in der Adresse."""
    teile = urlsplit(wert)
    sicher = teile.scheme == "https" or (teile.scheme == "http" and teile.hostname in _EIGENER_RECHNER)
    if not (sicher and teile.hostname) or "@" in teile.netloc or teile.query or teile.fragment:
        raise ValueError("Die Adresse des Servers braucht https; http gilt nur für 127.0.0.1.")
    return wert.rstrip("/")


class _Nirgendhin(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def transport(zeitlimit: float):
    """`sende(methode, adresse, koepfe, koerper)` liefert Status, Typ, Inhalt und den Kopf `Date`."""
    oeffner = urllib.request.build_opener(_Nirgendhin, urllib.request.ProxyHandler({}))

    def sende(methode: str, url: str, koepfe: dict, koerper: bytes | None = None):
        anfrage = urllib.request.Request(url, data=koerper, headers=koepfe, method=methode)
        try:
            with oeffner.open(anfrage, timeout=zeitlimit) as antwort:
                return (antwort.status, antwort.headers.get_content_type(),
                        antwort.read(_HOECHSTENS_BYTES), antwort.headers.get("Date"))
        except urllib.error.HTTPError as fehler:
            return fehler.code, "", b"", None
        except (OSError, http.client.HTTPException) as fehler:
            raise NichtErreichbar(type(fehler).__name__) from None

    return sende


def _zeit(kopf: str | None) -> str | None:
    """Der Kopf `Date` als Zeit wie im Vertrag."""
    try:
        zeit = email.utils.parsedate_to_datetime(kopf).astimezone(UTC)
    except (TypeError, ValueError):
        return None
    return zeit.isoformat().replace("+00:00", "Z")


class Server:
    def __init__(self, adresse_: str, schluessel: str, sende):
        self._adresse, self._schluessel, self._sende = adresse(adresse_), schluessel, sende

    def _ruf(self, methode: str, pfad: str, daten: object = None) -> tuple[str, bytes, str | None]:
        koepfe = {KOPF: self._schluessel}
        koerper = None
        if daten is not None:
            koepfe["Content-Type"] = "application/json"
            koerper = json.dumps(daten, ensure_ascii=False).encode()
        status, typ, inhalt, datum = self._sende(methode, self._adresse + pfad, koepfe, koerper)
        if status != 200:
            raise ServerFehler(status)
        return typ, inhalt, datum

    def _json(self, methode: str, pfad: str, daten: object = None) -> dict:
        return self._lies(self._ruf(methode, pfad, daten)[1])

    @staticmethod
    def _lies(inhalt: bytes) -> dict:
        try:
            antwort = json.loads(inhalt)
        except ValueError:
            antwort = None
        if not isinstance(antwort, dict):
            raise ServerFehler(200)
        return antwort

    def info(self) -> dict:
        return self._json("GET", "/v1/info")

    def _alle(self, pfad: str) -> list[dict]:
        eintraege, seit = [], 0
        while True:
            seite = self._json("GET", f"{pfad}?{urlencode({'since': seit, 'limit': 500})}")
            eintraege += seite["eintraege"]
            if not seite["weitere"] or seite["naechste"] <= seit:
                return eintraege
            seit = seite["naechste"]

    def regalplan(self) -> dict:
        """Nur mit der Fähigkeit `shelves`: die geltenden `regale` und alles je `vergeben`e."""
        antwort = self._json("GET", "/v1/shelves")
        if not isinstance(antwort.get("regale"), list) or not isinstance(antwort.get("vergeben"), list):
            raise ServerFehler(200)
        return antwort

    def aenderungen(self) -> list[dict]:
        return self._alle("/v1/changes")

    def rueckmeldungen(self) -> list[dict]:
        return self._alle("/v1/results")

    def bild(self, sha256: str) -> tuple[str, bytes]:
        """`sha256` hat der Aufrufer geprüft."""
        return self._ruf("GET", f"/v1/images/{sha256}?groesse=gross")[:2]

    def ereignisse(self, stapel: list[dict]) -> tuple[list[dict], str | None]:
        """Je Ereignis das Ergebnis, dazu die Zeit der Annahme laut Server."""
        _, inhalt, datum = self._ruf("POST", "/v1/events", {"ereignisse": stapel})
        return self._lies(inhalt)["ergebnisse"], _zeit(datum)
