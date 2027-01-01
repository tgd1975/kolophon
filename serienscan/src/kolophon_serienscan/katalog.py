"""Titel und Autor zu einer ISBN, über die Kataloganschlüsse der Pipeline, ohne Spark.

Hinaus geht nur die ISBN. Ohne Antwort in der Zeitgrenze ist das Ergebnis leer.
"""
import threading
import time
from collections.abc import Callable, Mapping

from kolophon_core.isbn import isbn13, sprache_der_gruppe
from kolophon_pipeline.kataloge import netz, vorhandene
from kolophon_pipeline.kataloge.basis import Suche


class Nachschlagen:
    def __init__(self, konfig: Mapping, zeitlimit: float, abrufer: Callable = netz.abrufer,
                 schlaf: Callable = time.sleep):
        """`konfig`: config/kataloge.toml."""
        self._konfig, self._zeitlimit, self._abrufer, self._schlaf = konfig, zeitlimit, abrufer, schlaf
        self._kataloge = vorhandene()
        self._zuletzt: dict[str, float] = {}

    def __call__(self, isbn: str) -> list[dict]:
        if isbn13(isbn) != isbn:
            return []
        ende, treffer = time.monotonic() + self._zeitlimit, []
        # Eigener Faden: Die Grenze gilt auch, wenn eine Antwort nur tröpfelt
        faden = threading.Thread(target=lambda: treffer.extend(self._frage(isbn, ende)), daemon=True)
        faden.start()
        faden.join(self._zeitlimit)
        return list(treffer)

    def _frage(self, isbn: str, ende: float) -> list[dict]:
        """Die Kataloge der Sprache der Reihe nach, bis einer etwas findet."""
        sprache = sprache_der_gruppe(isbn, self._konfig["sprache_je_isbn_gruppe"])
        reihenfolge = self._konfig["reihenfolge"]
        hoechstens = self._konfig["treffer_hoechstens"]
        for quelle in reihenfolge.get(sprache or "", reihenfolge["standard"]):
            abstand = self._konfig[quelle]["abstand_sekunden"]
            if (warten := self._zuletzt.get(quelle, float("-inf")) + abstand - time.monotonic()) > 0:
                self._schlaf(warten)
            if (rest := ende - time.monotonic()) <= 0:
                break
            self._zuletzt[quelle] = time.monotonic()
            katalog = self._kataloge[quelle]
            try:
                status, roh = self._abrufer(self._konfig["kennung"], rest)(
                    katalog.url(Suche(isbn=isbn), hoechstens))
                if status == 200 and (saetze := katalog.lies(roh)[:hoechstens]):
                    return saetze
            except (netz.KatalogNichtErreichbar, ValueError):
                continue
        return []
