"""Mistral über die Chat-Completions-Schnittstelle, mit festem Antwortschema."""
import base64
import http.client
import json
import logging
import time
import urllib.error
import urllib.request
from collections.abc import Callable

from .modell import Anfrage, Antwort, ModellLehntAb, ModellNichtErreichbar

protokoll = logging.getLogger("kolophon_pipeline")

_HOECHSTENS_BYTES = 2_000_000
# Sekunden Pause nach „zu viele Anfragen“, jede doppelt so lang wie die davor, solange nichts durchkommt
_PAUSE, _PAUSE_HOECHSTENS = 5, 40


class _ZuVieleAnfragen(Exception):
    pass


class _KeineWeiterleitung(urllib.request.HTTPRedirectHandler):
    """Der Schlüssel geht an keine andere Adresse: Eine Weiterleitung bleibt ein Fehler."""

    def redirect_request(self, *args, **kwargs):
        return None


class Mistral:
    """`geduld`: Lehnt das Modell so viele Sekunden lang jeden Aufruf ab, weil es zu viele sind, gilt es
    als nicht erreichbar."""

    def __init__(self, adresse: str, schluessel: str, zeitlimit: float, *, geduld: float = 0,
                 uhr: Callable[[], float] = time.monotonic, schlaf: Callable[[float], None] = time.sleep):
        if not adresse.startswith("https://"):
            raise ValueError("Der Schlüssel geht nur über https")
        self.adresse, self._schluessel, self.zeitlimit = adresse, schluessel, zeitlimit
        self._oeffner = urllib.request.build_opener(_KeineWeiterleitung)
        self._geduld, self._uhr, self._schlaf = geduld, uhr, schlaf
        self._frei_ab = float("-inf")  # bis dahin fragt niemand
        self._erfolg = float("-inf")  # da kam zuletzt eine Antwort, gleich auf welchen Aufruf
        self._gemeldet = False

    def koerper(self, anfrage: Anfrage) -> dict:
        teile = []
        if anfrage.text is not None:
            teile.append({"type": "text", "text": anfrage.text})
        if anfrage.bild is not None:
            url = "data:image/jpeg;base64," + base64.b64encode(anfrage.bild).decode()
            teile.append({"type": "image_url", "image_url": url})
        schema = {k: v for k, v in anfrage.schema.items() if k != "$schema"}
        nachdenken = {} if anfrage.nachdenken is None else {"reasoning_effort": anfrage.nachdenken}
        return nachdenken | {
            "model": anfrage.modell,
            "temperature": 0,
            "max_tokens": anfrage.ausgabe_token_hoechstens,
            "messages": [
                {"role": "system", "content": anfrage.prompt},
                {"role": "user", "content": teile},
            ],
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": anfrage.aufgabe, "schema": schema, "strict": True},
            },
        }

    def frage(self, anfrage: Anfrage) -> Antwort:
        """Nach „zu viele Anfragen“ (HTTP 429) warten alle Aufrufe gemeinsam und fragen dann noch einmal.

        Aufgegeben wird erst, wenn die ganze Geduld lang keiner durchkommt: Bekommen andere Antwort,
        ist das Modell erreichbar, und auch der Aufruf, der bisher Pech hatte, kommt noch dran.
        """
        pause = seit = absage = None  # die nächste Pause, die erste und die letzte Absage
        while True:
            while (rest := self._frei_ab - self._uhr()) > 0:
                self._schlaf(rest)
            try:
                antwort = self._sende(anfrage)
                self._erfolg = self._uhr()
                return antwort
            except _ZuVieleAnfragen:
                jetzt = self._uhr()
                if absage is None or self._erfolg > absage:
                    pause, seit = _PAUSE, jetzt  # Seither kam etwas durch: Das Zählen beginnt neu
                absage = jetzt
                if jetzt + pause - seit > self._geduld:
                    raise ModellNichtErreichbar("HTTP 429") from None
                if not self._gemeldet:
                    self._gemeldet = True
                    protokoll.info("Zu viele Anfragen an das Modell (HTTP 429): Die Aufrufe warten kurz")
                self._frei_ab = max(self._frei_ab, jetzt + pause)
                pause = min(2 * pause, _PAUSE_HOECHSTENS)

    def _sende(self, anfrage: Anfrage) -> Antwort:
        sendung = urllib.request.Request(
            self.adresse,
            data=json.dumps(self.koerper(anfrage)).encode(),
            headers={"Content-Type": "application/json"},
        )
        sendung.add_unredirected_header("Authorization", f"Bearer {self._schluessel}")
        try:
            with self._oeffner.open(sendung, timeout=self.zeitlimit) as antwort:
                roh = antwort.read(_HOECHSTENS_BYTES)
        except urllib.error.HTTPError as fehler:
            if fehler.code == 429:
                raise _ZuVieleAnfragen from None
            # Nur der Status: Körper und Köpfe gehören nicht ins Protokoll
            # 402: Ausgabenlimit erreicht oder Guthaben leer, das liegt nicht an der Eingabe
            if 300 <= fehler.code < 400 or fehler.code in (401, 402, 403, 408) or fehler.code >= 500:
                raise ModellNichtErreichbar(f"HTTP {fehler.code}") from None
            raise ModellLehntAb(f"HTTP {fehler.code}") from None
        except TimeoutError:
            raise ModellNichtErreichbar("Zeitlimit", abgerechnet=True) from None
        except http.client.HTTPException as fehler:
            # Abgerissen, nachdem die Anfrage draußen war: Das kann Geld gekostet haben
            raise ModellNichtErreichbar(type(fehler).__name__, abgerechnet=True) from None
        except urllib.error.URLError as fehler:
            # So meldet urllib, was schon beim Aufbau scheitert: Es kam nichts an
            raise ModellNichtErreichbar(type(fehler).__name__) from None
        except OSError as fehler:
            raise ModellNichtErreichbar(type(fehler).__name__, abgerechnet=True) from None
        return lies_antwort(roh)


def _token(wert: object) -> int | None:
    """Sonst gilt die Reserve: Was keine Zahl ist, sagt nichts über die Kosten."""
    return wert if type(wert) is int and 0 <= wert < 2**31 else None


def _gedanken(teile: list) -> str | None:
    """Der Text der Teile `thinking`. Eine unerwartete Form darf die bezahlte Antwort nicht kosten."""
    texte = []
    for teil in teile:
        if not isinstance(teil, dict) or teil.get("type") != "thinking":
            continue
        gedacht = teil.get("thinking")
        for stueck in gedacht if isinstance(gedacht, list) else [gedacht]:
            text = stueck.get("text") if isinstance(stueck, dict) else stueck
            if isinstance(text, str):
                texte.append(text)
    return "".join(texte) or None


def lies_antwort(roh: bytes) -> Antwort:
    """Was nicht die erwartete Form hat, ergibt eine leere Antwort: Sie ist dann ungültig."""
    try:
        daten = json.loads(roh)
        verbrauch = daten.get("usage") or {}
        wahl = daten["choices"][0]
        inhalt = wahl["message"].get("content")  # fehlt vielleicht, wenn nur nachgedacht wurde
        gedanken = None
        if isinstance(inhalt, list):  # Modelle mit Nachdenkschritt liefern Teile
            gedanken = _gedanken(inhalt)
            inhalt = "".join(t.get("text", "") for t in inhalt if t.get("type") == "text")
        if inhalt is not None and not isinstance(inhalt, str):
            inhalt = None
        return Antwort(
            inhalt, _token(verbrauch.get("prompt_tokens")), _token(verbrauch.get("completion_tokens")),
            abgeschnitten=wahl.get("finish_reason") in ("length", "model_length"), gedanken=gedanken)
    except (ValueError, KeyError, IndexError, TypeError, AttributeError, RecursionError):
        return Antwort(None)
