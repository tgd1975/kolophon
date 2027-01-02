"""Mistral über die Chat-Completions-Schnittstelle, mit festem Antwortschema."""
import base64
import http.client
import json
import urllib.error
import urllib.request

from .modell import Anfrage, Antwort, ModellLehntAb, ModellNichtErreichbar

_HOECHSTENS_BYTES = 2_000_000


class _KeineWeiterleitung(urllib.request.HTTPRedirectHandler):
    """Der Schlüssel geht an keine andere Adresse: Eine Weiterleitung bleibt ein Fehler."""

    def redirect_request(self, *args, **kwargs):
        return None


class Mistral:
    def __init__(self, adresse: str, schluessel: str, zeitlimit: float):
        if not adresse.startswith("https://"):
            raise ValueError("Der Schlüssel geht nur über https")
        self.adresse, self._schluessel, self.zeitlimit = adresse, schluessel, zeitlimit
        self._oeffner = urllib.request.build_opener(_KeineWeiterleitung)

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
            # Nur der Status: Körper und Köpfe gehören nicht ins Protokoll
            # 402: Ausgabenlimit erreicht oder Guthaben leer, das liegt nicht an der Eingabe
            if 300 <= fehler.code < 400 or fehler.code in (401, 402, 403, 408, 429) or fehler.code >= 500:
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
