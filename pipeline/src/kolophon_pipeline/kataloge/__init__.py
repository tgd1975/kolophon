"""Kataloge fragen. Jede Rohantwort liegt in `katalogantworten`; dieselbe Abfrage geht nie zweimal
hinaus, außer die frühere ist gescheitert.
"""
import logging
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass, replace

from kolophon_core.isbn import sprache_der_gruppe
from kolophon_core.suchfassungen import fassungen, zusammengeschrieben

from .. import ids
from ..tabellen import Tabellen
from .basis import Katalog, Suche
from .bnf import Bnf
from .dnb import Dnb
from .fantlab import FantLab
from .k10plus import K10plus
from .netz import KatalogNichtErreichbar
from .openlibrary import OpenLibrary

protokoll = logging.getLogger("kolophon_pipeline")


def vorhandene() -> dict[str, Katalog]:
    return {k.name: k for k in (Dnb(), K10plus(), Bnf(), FantLab(), OpenLibrary())}


@dataclass(frozen=True)
class Treffer:
    saetze: tuple[dict, ...]
    katalogantwort: str
    weitere: bool = False  # der Katalog nennt mehr Treffer, als `saetze` hat
    eingeengt: bool = False  # nach Jahr oder Verlag gefunden: Andere Ausgaben sind ausgeblendet


class KatalogDienst:
    def __init__(self, tabellen: Tabellen, konfig, abruf: Callable | None, uhr: Callable,
                 schlaf: Callable = time.sleep):
        self.tabellen, self.konfig, self.abruf, self.uhr, self.schlaf = tabellen, konfig, abruf, uhr, schlaf
        self.kataloge = vorhandene()
        self._puffer: list[dict] = []
        self._zeilen: dict[tuple[str, str], list[dict]] | None = None
        self._zuletzt: dict[str, float] = {}
        self._treffer: dict[tuple[str, str], Treffer] = {}  # schon Ausgelesenes
        self._ausgefallen: set[str] = set()

    def sprache_fuer(self, sprache: str | None, isbn: str | None) -> str | None:
        """Für die Reihenfolge: die erkannte Sprache, sonst die der Ländergruppe der ISBN."""
        return sprache or sprache_der_gruppe(isbn, self.konfig["sprache_je_isbn_gruppe"])

    def quellen(self, sprache: str | None) -> list[str]:
        reihenfolge = self.konfig["reihenfolge"]
        return list(reihenfolge.get(sprache or "", reihenfolge["standard"]))

    def fassungen(self, titel: str, autor: str | None) -> list[Suche]:
        """Die lockereren Suchen nach Titel und Autor, höchstens so viele, wie in config/ steht."""
        lockerer = fassungen(titel, autor, **self.konfig["aussagekraft"])
        return [Suche(titel=f.titel, autor=f.autor) for f in lockerer[:self.konfig["fassungen_hoechstens"]]]

    def zusammengeschrieben(self, titel: str, autor: str | None, sprache: str | None,
                            verbraucht: int) -> Suche | None:
        """Die Suche mit zwei Wörtern als einem, falls nach `verbraucht` lockereren noch eine erlaubt ist."""
        if verbraucht >= self.konfig["fassungen_hoechstens"]:
            return None
        f = zusammengeschrieben(titel, autor, sprache, **self.konfig["aussagekraft"])
        return f and Suche(titel=f.titel, autor=f.autor)

    def _je_abfrage(self) -> dict[tuple[str, str], list[dict]]:
        if self._zeilen is None:
            self._zeilen = {}
            for z in self.tabellen.lesen("katalogantworten"):
                self._zeilen.setdefault((z["quelle"], z["anfrage"]), []).append(z)
        return self._zeilen

    def _url(self, quelle: str, suche: Suche) -> str:
        return self.kataloge[quelle].url(suche, self.konfig["treffer_hoechstens"])

    def antworten(self, quelle: str, suche: Suche) -> set[str]:
        """Die Kennungen aller Antworten auf diese Abfrage, auch der gescheiterten."""
        zeilen = self._je_abfrage().get((quelle, self._url(quelle, suche)), ())
        return {z["katalogantwort"] for z in zeilen}

    def gespeichert(self, quelle: str, suche: Suche) -> Treffer | None:
        """Ohne Abfrage. None: noch keine brauchbare Antwort."""
        schluessel = (quelle, self._url(quelle, suche))
        if schluessel in self._treffer:
            return self._treffer[schluessel]
        for z in self._je_abfrage().get(schluessel, ()):
            if z["status"] == 200:
                try:
                    saetze = self.kataloge[quelle].lies(z["rohantwort"] or "")
                except ValueError:
                    continue
                saetze = saetze[:self.konfig["treffer_hoechstens"]]  # Manche liefern mehr
                self._treffer[schluessel] = Treffer(
                    tuple(saetze), z["katalogantwort"], self._weitere(quelle, z["rohantwort"] or ""))
                return self._treffer[schluessel]
        return None

    def _weitere(self, quelle: str, antwort: str) -> bool:
        """Nur ein Hinweis für die App: Er bricht keinen Lauf ab, sonst scheiterte jeder weitere an
        derselben gespeicherten Antwort."""
        try:
            return self.kataloge[quelle].weitere(antwort, self.konfig["treffer_hoechstens"])
        except Exception as fehler:
            protokoll.warning("%s: mehr Treffer nicht gezählt (%s)", quelle, type(fehler).__name__)
            return False

    def aufgegeben(self, quelle: str, suche: Suche) -> bool:
        """So oft gescheitert, dass niemand mehr auf diese Abfrage wartet. Gefragt wird weiter."""
        if self.gespeichert(quelle, suche) is not None:
            return False
        bisher = self._je_abfrage().get((quelle, self._url(quelle, suche)), [])
        return len(bisher) >= self.konfig["versuche_bis_aufgegeben"]

    def gespeicherte_saetze(self) -> Iterator[dict]:
        """Alle Sätze aller gespeicherten Antworten, ohne Abfrage."""
        for (quelle, _), zeilen in self._je_abfrage().items():
            if quelle not in self.kataloge:
                continue
            for z in zeilen:
                if z["status"] == 200:
                    try:
                        yield from self.kataloge[quelle].lies(z["rohantwort"] or "")
                    except ValueError:
                        continue

    def frage(self, quelle: str, suche: Suche) -> Treffer | None:
        """Gespeichertes, sonst eine Abfrage mit einer Wiederholung. None: unbekannt."""
        for _ in range(2):
            if (da := self.gespeichert(quelle, suche)) is not None:
                return da
            url = self._url(quelle, suche)
            bisher = self._je_abfrage().get((quelle, url), [])
            heute = self.uhr().date()
            if (self.abruf is None or quelle in self._ausgefallen
                    or sum(z["zeitpunkt"].date() == heute for z in bisher) >= self.konfig["versuche_je_tag"]):
                return None
            self._warten(quelle)
            try:
                status, roh = self.abruf(url)
            except KatalogNichtErreichbar:
                self._ausgefallen.add(quelle)
                status, roh = None, None
            z = {
                "katalogantwort": ids.kennung("katalog", quelle, url, len(bisher) + 1),
                "quelle": quelle, "anfrage": url, "zeitpunkt": self.uhr(), "status": status,
                "rohantwort": roh,
            }
            self._je_abfrage().setdefault((quelle, url), []).append(z)
            self._puffer.append(z)
            if len(self._puffer) >= 10:
                self.spuelen()
        return self.gespeichert(quelle, suche)

    def _warten(self, quelle: str) -> None:
        abstand = self.konfig[quelle]["abstand_sekunden"]
        rest = self._zuletzt.get(quelle, float("-inf")) + abstand - time.monotonic()
        if rest > 0:
            self.schlaf(rest)
        self._zuletzt[quelle] = time.monotonic()

    def spuelen(self) -> None:
        if self._puffer:
            self.tabellen.anhaengen("katalogantworten", self._puffer)
            self._puffer = []

    def suchen(self, suche: Suche, sprache: str | None, hole: Callable) -> tuple[Treffer | None, bool]:
        """Die Kataloge der Sprache der Reihe nach, bis einer etwas findet.

        Ist die Suche eingeengt, zuerst so und erst dann ohne, denn Jahr und Verlag können falsch
        gelesen sein. Dazwischen steht der Verlag in allen Feldern: Am Rücken steht oft eine Marke
        wie „rororo“, die im Verlagsfeld fehlt. Die allgemeinen Kataloge (`standard`) kommen in beidem erst nach denen der
        Sprache, damit ein Treffer dort deren weitere Suche nicht abschneidet.

        `hole` ist `frage` oder `gespeichert`. Zurück: die Treffer und ob alle befragten Kataloge
        geantwortet haben.
        """
        quellen = self.quellen(sprache)
        if not suche.eingeengt:
            return self._reihum(quellen, suche, hole)
        weit = suche.ohne_einengung()
        allgemeine = self.konfig["reihenfolge"]["standard"]
        vollstaendig, leer = True, None
        for gruppe in ([q for q in quellen if q not in allgemeine], [q for q in quellen if q in allgemeine]):
            # Wer nicht einengen kann, hat dieselbe Adresse wie ohne und kommt erst dort dran
            gesehen = {self._url(q, weit) for q in gruppe}
            stufen = []
            for womit in (suche, replace(suche, ueberall=True)):
                befragte = [q for q in gruppe if self._url(q, womit) not in gesehen]
                gesehen |= {self._url(q, womit) for q in befragte}
                stufen.append((befragte, womit))
            for befragte, womit in (*stufen, (gruppe, weit)):
                treffer, alle = self._reihum(befragte, womit, hole)
                vollstaendig = vollstaendig and alle
                if treffer is not None:
                    if treffer.saetze:
                        return replace(treffer, eingeengt=womit.eingeengt), vollstaendig
                    leer = treffer
        return leer, vollstaendig

    def _reihum(self, quellen: list[str], suche: Suche, hole: Callable) -> tuple[Treffer | None, bool]:
        vollstaendig, leer = True, None
        for quelle in quellen:
            treffer = hole(quelle, suche)
            if treffer is None:
                vollstaendig = False
            elif treffer.saetze:
                return treffer, vollstaendig
            else:
                leer = treffer
        return leer, vollstaendig
