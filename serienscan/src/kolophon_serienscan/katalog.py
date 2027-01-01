"""Titel und Autor zu einer ISBN, über die Kataloganschlüsse der Pipeline, ohne Spark; dazu der Name
der Reihe zu einer ISSN.

Hinaus geht nur die Nummer. Ohne Antwort in der Zeitgrenze ist das Ergebnis leer.
"""
import threading
import time
from collections.abc import Callable, Mapping

from kolophon_core.hefte import issn_gueltig
from kolophon_core.isbn import isbn13, sprache_der_gruppe
from kolophon_pipeline.kataloge import netz, vorhandene
from kolophon_pipeline.kataloge.basis import Suche

from . import zdb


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
        return self._in_der_zeit(lambda ende: self._frage(isbn, ende)) or []

    def reihe(self, issn: str) -> str | None:
        """Der Name der Zeitschrift oder Reihe laut ZDB."""
        if not issn_gueltig(issn):
            return None
        return self._in_der_zeit(lambda ende: self._frage_reihe(issn, ende))

    def _in_der_zeit(self, frage: Callable):
        """`frage(ende)`; None, wenn die Zeit nicht reicht oder nichts kommt."""
        ende, ergebnis = time.monotonic() + self._zeitlimit, []
        # Eigener Faden: Die Grenze gilt auch, wenn eine Antwort nur tröpfelt
        faden = threading.Thread(target=lambda: ergebnis.append(frage(ende)), daemon=True)
        faden.start()
        faden.join(self._zeitlimit)
        return ergebnis[0] if ergebnis else None

    def _hole(self, rechner: str, abstand: float, url: str, ende: float) -> str | None:
        """Eine Abfrage, mit Abstand zur vorigen am selben Rechner. None ohne brauchbare Antwort."""
        if (warten := self._zuletzt.get(rechner, float("-inf")) + abstand - time.monotonic()) > 0:
            self._schlaf(warten)
        if (rest := ende - time.monotonic()) <= 0:
            return None
        self._zuletzt[rechner] = time.monotonic()
        try:
            status, roh = self._abrufer(self._konfig["kennung"], rest)(url)
        except (netz.KatalogNichtErreichbar, ValueError):
            return None
        return roh if status == 200 else None

    def _frage(self, isbn: str, ende: float) -> list[dict]:
        """Die Kataloge der Sprache der Reihe nach, bis einer etwas findet."""
        sprache = sprache_der_gruppe(isbn, self._konfig["sprache_je_isbn_gruppe"])
        reihenfolge = self._konfig["reihenfolge"]
        hoechstens = self._konfig["treffer_hoechstens"]
        for quelle in reihenfolge.get(sprache or "", reihenfolge["standard"]):
            katalog = self._kataloge[quelle]
            roh = self._hole(quelle, self._konfig[quelle]["abstand_sekunden"],
                             katalog.url(Suche(isbn=isbn), hoechstens), ende)
            if roh is None:
                continue
            try:
                if saetze := katalog.lies(roh)[:hoechstens]:
                    return saetze
            except ValueError:
                continue
        return []

    def _frage_reihe(self, issn: str, ende: float) -> str | None:
        # Die ZDB liegt am selben Rechner wie der Katalog der DNB, darum gilt dessen Abstand
        roh = self._hole("dnb", self._konfig["dnb"]["abstand_sekunden"],
                         zdb.url(issn, self._konfig["treffer_hoechstens"]), ende)
        try:
            return None if roh is None else zdb.lies(roh, issn)
        except ValueError:
            return None
