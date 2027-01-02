"""Was das Modell genau bekam und dabei überlegte, für den digitalen Zwilling (contracts/, `ki_eingaben`).

Nur mitgeschrieben: Kein Ergebnis hängt davon ab, und scheitert es, geht der Lauf weiter.
"""
import logging
from collections.abc import Callable

from . import ids
from .modell import Anfrage
from .tabellen import Tabellen


protokoll = logging.getLogger("kolophon_pipeline")


def inhalt_kennung(text: str | None, bild_sha256: str | None) -> str:
    return ids.sha256(ids.kanonisch([text, bild_sha256]))


def eingabe_zeile(aufgabe: str, eingabe: str, text: str | None, bild_sha256: str | None = None, *,
                  nachgetragen: bool = False) -> dict:
    return {"aufgabe": aufgabe, "eingabe": eingabe, "inhalt": inhalt_kennung(text, bild_sha256),
            "text": text, "bild_sha256": bild_sha256, "nachgetragen": nachgetragen}


def spur_der_frage(exemplar: str, aufgabe: str, eingabe: str) -> dict:
    return {"exemplar": exemplar, "art": "ki_eingabe", "beleg": f"{aufgabe}/{eingabe}"}


def prompt_zeile(anfrage: Anfrage, version: str) -> dict:
    zeile = {"aufgabe": anfrage.aufgabe, "prompt_version": version, "nachdenken": anfrage.nachdenken,
             "text": anfrage.prompt, "schema": ids.kanonisch(anfrage.schema)}
    return {"prompt_sha256": ids.sha256(ids.kanonisch(zeile)), **zeile}


class Mitschrift:
    """`ablegen(sha256, bild)` hebt das verschickte Bild auf; ein vorhandenes bleibt.

    Geschrieben wird erst ab `gebuendelt` Aufrufen: Jedes Schreiben kostet Sekunden.
    """

    def __init__(self, tabellen: Tabellen, ablegen: Callable[[str, bytes], None], gebuendelt: int = 1):
        self.tabellen, self.ablegen, self.gebuendelt = tabellen, ablegen, gebuendelt
        self._puffer: dict[str, list[dict]] = {
            "ki_eingaben": [], "ki_prompts": [], "ki_aufrufe": [], "spuren": []}

    def gefragt(self, zeile: dict, anfrage: Anfrage, exemplar: str | None = None) -> dict:
        """Beim Beginn eines Aufrufs; `zeile` ist die für `ki_antworten`. Gibt die für `ki_aufrufe`."""
        sha = None
        if anfrage.bild is not None:
            sha = ids.sha256(anfrage.bild)
            try:
                self.ablegen(sha, anfrage.bild)
            except OSError as fehler:
                protokoll.warning("Mitschrift: Bild nicht abgelegt (%s)", type(fehler).__name__)
        eingabe = eingabe_zeile(zeile["aufgabe"], zeile["eingabe"], anfrage.text, sha)
        prompt = prompt_zeile(anfrage, zeile["prompt_version"])
        self._puffer["ki_eingaben"].append(eingabe)
        self._puffer["ki_prompts"].append(prompt)
        if exemplar:
            # Schon jetzt: Nach einem Abbruch kann die nächste Frage zu diesem Buch anders lauten
            self._puffer["spuren"].append(spur_der_frage(exemplar, zeile["aufgabe"], zeile["eingabe"]))
        return {"ki_antwort": zeile["ki_antwort"], "inhalt": eingabe["inhalt"],
                "prompt_sha256": prompt["prompt_sha256"], "gedanken": None}

    def beendet(self, aufruf: dict, gedanken: str | None) -> None:
        # Einzelne Surrogate lassen sich nicht speichern
        sauber = gedanken and gedanken.encode("utf-8", "replace").decode()
        self._puffer["ki_aufrufe"].append(aufruf | {"gedanken": sauber or None})

    def spuelen(self, *, alles: bool) -> None:
        if not alles and len(self._puffer["ki_aufrufe"]) < self.gebuendelt:
            return
        for tabelle, zeilen in self._puffer.items():
            try:
                self.tabellen.ergaenzen(tabelle, zeilen)
                zeilen.clear()
            except Exception as fehler:  # Bleibt im Puffer für den nächsten Versuch
                protokoll.warning("Mitschrift: %s nicht geschrieben (%s)", tabelle, type(fehler).__name__)
