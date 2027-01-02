"""Was das Modell genau bekam und dabei überlegte, für den digitalen Zwilling (contracts/, `ki_eingaben`).

Nur mitgeschrieben: Kein Ergebnis hängt davon ab.
"""
from collections.abc import Callable

from . import ids
from .modell import Anfrage
from .tabellen import Tabellen


def inhalt_kennung(text: str | None, bild_sha256: str | None) -> str:
    return ids.sha256(ids.kanonisch([text, bild_sha256]))


def eingabe_zeile(aufgabe: str, eingabe: str, text: str | None, bild_sha256: str | None = None, *,
                  nachgetragen: bool = False) -> dict:
    return {"aufgabe": aufgabe, "eingabe": eingabe, "inhalt": inhalt_kennung(text, bild_sha256),
            "text": text, "bild_sha256": bild_sha256, "nachgetragen": nachgetragen}


def prompt_zeile(anfrage: Anfrage, version: str) -> dict:
    zeile = {"aufgabe": anfrage.aufgabe, "prompt_version": version, "nachdenken": anfrage.nachdenken,
             "text": anfrage.prompt, "schema": ids.kanonisch(anfrage.schema)}
    return {"prompt_sha256": ids.sha256(ids.kanonisch(zeile)), **zeile}


class Mitschrift:
    """`ablegen(sha256, bild)` hebt das verschickte Bild auf; ein vorhandenes bleibt."""

    def __init__(self, tabellen: Tabellen, ablegen: Callable[[str, bytes], None]):
        self.tabellen, self.ablegen = tabellen, ablegen
        self._puffer: dict[str, list[dict]] = {"ki_eingaben": [], "ki_prompts": [], "ki_aufrufe": []}

    def gefragt(self, zeile: dict, anfrage: Anfrage) -> dict:
        """Beim Beginn eines Aufrufs; `zeile` ist die für `ki_antworten`. Gibt die für `ki_aufrufe`."""
        sha = None
        if anfrage.bild is not None:
            sha = ids.sha256(anfrage.bild)
            self.ablegen(sha, anfrage.bild)
        eingabe = eingabe_zeile(zeile["aufgabe"], zeile["eingabe"], anfrage.text, sha)
        prompt = prompt_zeile(anfrage, zeile["prompt_version"])
        self._puffer["ki_eingaben"].append(eingabe)
        self._puffer["ki_prompts"].append(prompt)
        return {"ki_antwort": zeile["ki_antwort"], "inhalt": eingabe["inhalt"],
                "prompt_sha256": prompt["prompt_sha256"], "gedanken": None}

    def beendet(self, aufruf: dict, gedanken: str | None) -> None:
        # Einzelne Surrogate lassen sich nicht speichern
        sauber = gedanken and gedanken.encode("utf-8", "replace").decode()
        self._puffer["ki_aufrufe"].append(aufruf | {"gedanken": sauber or None})

    def spuelen(self) -> None:
        for tabelle, zeilen in self._puffer.items():
            if zeilen:
                self.tabellen.ergaenzen(tabelle, zeilen)
                zeilen.clear()
