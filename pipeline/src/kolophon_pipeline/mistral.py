"""Mistral über die Chat-Completions-Schnittstelle, mit festem Antwortschema."""
import base64
import json
import urllib.error
import urllib.request

from .modell import Anfrage, Antwort, ModellLehntAb, ModellNichtErreichbar

_HOECHSTENS_BYTES = 2_000_000


class Mistral:
    def __init__(self, adresse: str, schluessel: str, zeitlimit: float):
        if not adresse.startswith("https://"):
            raise ValueError("Der Schlüssel geht nur über https")
        self.adresse, self._schluessel, self.zeitlimit = adresse, schluessel, zeitlimit

    def koerper(self, anfrage: Anfrage) -> dict:
        teile = []
        if anfrage.text is not None:
            teile.append({"type": "text", "text": anfrage.text})
        if anfrage.bild is not None:
            url = "data:image/jpeg;base64," + base64.b64encode(anfrage.bild).decode()
            teile.append({"type": "image_url", "image_url": url})
        schema = {k: v for k, v in anfrage.schema.items() if k != "$schema"}
        return {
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
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {self._schluessel}"},
        )
        try:
            with urllib.request.urlopen(sendung, timeout=self.zeitlimit) as antwort:
                roh = antwort.read(_HOECHSTENS_BYTES)
        except urllib.error.HTTPError as fehler:
            # Nur der Status: Körper und Köpfe gehören nicht ins Protokoll
            if fehler.code in (401, 403, 408, 429) or fehler.code >= 500:
                raise ModellNichtErreichbar(f"HTTP {fehler.code}") from None
            raise ModellLehntAb(f"HTTP {fehler.code}") from None
        except TimeoutError:
            raise ModellNichtErreichbar("Zeitlimit", abgerechnet=True) from None
        except OSError as fehler:
            raise ModellNichtErreichbar(type(fehler).__name__) from None
        return lies_antwort(roh)


def lies_antwort(roh: bytes) -> Antwort:
    """Was nicht die erwartete Form hat, ergibt eine leere Antwort: Sie ist dann ungültig."""
    try:
        daten = json.loads(roh)
        verbrauch = daten.get("usage") or {}
        inhalt = daten["choices"][0]["message"]["content"]
        if isinstance(inhalt, list):  # Modelle mit Nachdenkschritt liefern Teile
            inhalt = "".join(t.get("text", "") for t in inhalt if t.get("type") == "text")
        return Antwort(inhalt, verbrauch.get("prompt_tokens"), verbrauch.get("completion_tokens"))
    except (ValueError, KeyError, IndexError, TypeError, AttributeError):
        return Antwort(None)
