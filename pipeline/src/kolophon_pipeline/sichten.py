"""Was `core.umstellen` über die Sichtungen dieses Laufs und über den Bestand wissen muss."""
from collections import Counter
from collections.abc import Mapping
from dataclasses import replace
from functools import cached_property

from kolophon_core.ausrichtung import Foto
from kolophon_core.boden import lies_boden
from kolophon_core.buch import Buch
from kolophon_core.durchgang import Aufnahme
from kolophon_core.hinweise import gruende_von_hand, vereinigt
from kolophon_core.isbn import isbn13
from kolophon_core.ki_angaben import ki_angaben
from kolophon_core.plaetze import ANDERE, Platz, Wohnungen
from kolophon_core.sichtungen import Bestandsbuch, Gesehen, Sichtung, Wie, Zeile
from kolophon_core.sperre import gesperrt
from kolophon_core.status import Status
from kolophon_core.vertragsfelder import buch_aus_angaben
from kolophon_core.zusammenfuehren import zusammenfuehren

from . import ids
from .auswerten import ausgabe_bestimmen, geltende_isbn
from .exemplar import Exemplar
from .kontext import Kontext
from .vorbereiten import lesung
from .zeilen import platz_aus


def _buch_vom_ruecken(kennung: str, zeit, gelesen: Mapping) -> Buch:
    return buch_aus_angaben(
        kennung, ki_angaben(kennung, zeit, ruecken=gelesen, ausgabe=None, seiten={}, einordnung=None),
        ())


class Regalfunde:
    """Die Funde je Aufnahme: wo sie stehen, was zu lesen ist und was die Aufnahme belegt."""

    def __init__(self, k: Kontext, b):
        self.k, self.b = k, b
        self.zeilen = {
            z["buchruecken"]: z for z in k.tabellen.lesen("buchruecken")
            if z["buchruecken"] in b.regale.funde}
        self.boden_je_fund = {
            f: schluessel for schluessel, boden in b.regale.boeden.items() for f in boden.funde}
        self.aufnahmen = {a["aufnahme"]: a for a in b.aufnahmen}

    @property
    def rang(self) -> dict[str, int]:
        return self._je_aufnahme[0]

    @property
    def ohne_beleg(self) -> set[tuple[str, str]]:
        return self._je_aufnahme[1]

    @cached_property
    def _je_aufnahme(self) -> tuple[dict[str, int], set[tuple[str, str]]]:
        """Nur die Fotos einer Aufnahme: die Reihenfolge, die sie zeigt, und ihre Lücken. Erst
        gerechnet, wenn etwas zu entscheiden ist."""
        k, regale = self.k, self.b.regale
        rang: dict[str, int] = {}
        ohne_beleg: set[tuple[str, str]] = set()
        for schluessel, ansicht in regale.ansichten.items():
            je_aufnahme: dict[str, list[Foto]] = {}
            for foto in ansicht:
                je: dict[str, list] = {}
                for fund in foto.funde:
                    je.setdefault(self.zeilen[fund.kennung]["aufnahme"], []).append(fund)
                for aufnahme, funde in je.items():
                    je_aufnahme.setdefault(aufnahme, []).append(Foto(foto.kennung, tuple(funde)))
            for aufnahme, fotos in je_aufnahme.items():
                gelesen = lies_boden(fotos, k.konfig.schwellen, k.konfig.grenzen)
                platz = 0
                for abschnitt in gelesen.abschnitte:
                    for ruecken in abschnitt.ruecken:
                        platz += 1
                        for f in ruecken.funde:
                            rang.setdefault(f, platz)
                unlesbar = any(
                    f.titel is None and f.autor is None for foto in fotos for f in foto.funde)
                if unlesbar or len(gelesen.abschnitte) > 1 or any(a.luecken for a in gelesen.abschnitte):
                    ohne_beleg.add((aufnahme, schluessel[1]))
        return rang, ohne_beleg

    def gruppen(self) -> dict[tuple[str, str], list[dict]]:
        """Je (Aufnahme, wem die Lage die Funde zuschreibt) die Zeilen, die älteste zuerst."""
        je: dict[tuple[str, str], list[dict]] = {}
        for fund, wem in self.b.regale.zuordnung.items():
            je.setdefault((self.zeilen[fund]["aufnahme"], wem), []).append(self.zeilen[fund])
        for zeilen in je.values():
            zeilen.sort(key=lambda z: (z["gefunden"], z["buchruecken"]))
        return je

    def boden(self, funde: list[dict]) -> tuple:
        """Der Boden, auf dem die meisten der Funde stehen."""
        stimmen = Counter(self.boden_je_fund[z["buchruecken"]] for z in funde)
        return min(stimmen, key=lambda s: (-stimmen[s], s))

    def platz(self, funde: list[dict], position: int | None = None) -> Platz:
        schluessel = self.boden(funde)
        boden = self.b.regale.boeden[schluessel]
        return Platz(boden.kasten, boden.boden, boden.reihe, position, boden.raum)

    def ruecken(self, funde: list[dict]) -> str | None:
        """Das Bild des am besten sichtbaren Rückens."""
        regale = self.b.regale
        aktuell = [regale.aktuell.get(z["buchruecken"]) or regale.funde[z["buchruecken"]] for z in funde]
        bester = max(aktuell, key=lambda f: (
            not f.angeschnitten, f.titel is not None, f.sicherheit, f.rechts - f.links, f.kennung))
        return lesung(self.k, self.zeilen[bester.kennung]["sha256"], None).sha

    def sichtung(self, kennung: str, aufnahme: str, funde: list[dict], gruppe: str) -> Sichtung:
        a, regale = self.aufnahmen[aufnahme], self.b.regale
        aktuell = [regale.aktuell.get(z["buchruecken"]) or regale.funde[z["buchruecken"]] for z in funde]
        r = zusammenfuehren(
            [replace(f, links=0.0, rechts=1.0) for f in aktuell], self.k.konfig.schwellen)[0]
        buch = _buch_vom_ruecken(kennung, a["abgeschlossen"], {
            "autor": r.autor, "titel": r.titel, "verlag": r.verlag, "sprache": r.sprache,
            "schrift": r.schrift})
        rang = min((self.rang[z["buchruecken"]] for z in funde if z["buchruecken"] in self.rang),
                   default=0)
        return Sichtung(
            kennung, "fund", a["abgeschlossen"], self.platz(funde, rang or None),
            ids.kennung("exemplar", kennung), buch, aufnahme=aufnahme, ruecken=self.ruecken(funde),
            gruppe=gruppe, ganzer_kasten=a["art"] == "kasten", rang=float(rang))

    def durchgangsaufnahmen(self) -> dict[str, Aufnahme]:
        je: dict[str, set[str]] = {}
        for fund, schluessel in self.boden_je_fund.items():
            je.setdefault(self.zeilen[fund]["aufnahme"], set()).add(schluessel[1])
        ergebnis = {}
        for a in self.b.aufnahmen:
            if a["art"] == "buch":
                continue
            standort = self.b.standorte[a["aufnahme"]]
            boeden = je.get(a["aufnahme"], set())
            # Ein Foto, das weder ein Fach nennt noch genau eines zeigt, belegt kein Fach
            boden = next(iter(boeden)) if len(boeden) == 1 else standort.get("boden") or ""
            ergebnis[a["aufnahme"]] = Aufnahme(
                a["aufnahme"], standort["kasten"], boden, a["begonnen"] or a["abgeschlossen"],
                a["abgeschlossen"], a["art"] == "kasten",
                all(self.b.fertig[x] and x not in self.b.gescheitert for x in a["bilder"]))
        return ergebnis


def ruecken_der_aufnahmen(k: Kontext) -> dict[str, str]:
    """Je einzeln aufgenommenem Buch das Foto seines Rückens."""
    ergebnis: dict[str, str] = {}
    for s in k.tabellen.lesen("buchseiten"):
        if s["seite"] == "ruecken":
            ergebnis.setdefault(s["aufnahme"], s["sha256"])
    return ergebnis


def buchsichtung(b, a: dict, e: Exemplar, ruecken: Mapping[str, str]) -> Sichtung:
    """Eine Einzelaufnahme ohne `exemplar`; `e`: sie allein ausgewertet."""
    isbn = e.isbn_gescannt
    return Sichtung(
        a["aufnahme"], "buch", a["abgeschlossen"], platz_aus(b.standorte[a["aufnahme"]]),
        ids.kennung("exemplar", "aufnahme", a["aufnahme"]), e.buch, aufnahme=a["aufnahme"],
        isbns=frozenset(filter(None, (isbn,))), fest=isbn,
        ruecken=ruecken.get(a["aufnahme"]))


def scansichtung(k: Kontext, x, neu: str, hole, waehle) -> tuple[Sichtung, bool]:
    """Ein Scan mit Standort, und ob die Abfrage zu seiner ISBN noch aussteht.

    Ohne `exemplar` sucht ihn der Katalog: Auch Titel und Autor finden dann das gleiche Buch.
    """
    daten = x.daten
    isbn = isbn13(daten["isbn"]) or daten["isbn"]
    genannt = daten.get("exemplar")
    buch, offen = Buch(x.kennung), False
    if not genannt:
        e = Exemplar(neu, zeit=x.zeitpunkt)
        ausgabe_bestimmen(k, e, isbn, hole, waehle)
        offen = e.wahl.abfrage == "offen" and not e.abfrage_aufgegeben
        if e.wahl.gewaehlt is not None:
            gewaehlt = e.wahl.kandidaten[e.wahl.gewaehlt]
            buch = Buch(
                x.kennung, titel=gewaehlt["titel"], autoren=tuple(gewaehlt["autoren"]),
                sprache=gewaehlt["sprache"], reihe=gewaehlt["reihe"], band=gewaehlt["band"])
    return Sichtung(
        x.kennung, "scan", x.zeitpunkt, platz_aus(daten["standort"]), neu, buch,
        isbns=frozenset([isbn]), fest=isbn, genannt=genannt,
        eigenes_buch=daten.get("eigenes_buch") is True and not genannt), offen


def bestandsbuecher(
    b, funde: Regalfunde, zeilen: Mapping[str, Zeile], scans: Mapping[str, object],
    besondere: Mapping[str, tuple], wohnungen: Wohnungen, ruecken: Mapping[str, str],
) -> dict[str, Bestandsbuch]:
    """`b`: der Bestand aus dem, was schon entschieden ist."""
    gruppen = funde.gruppen()
    ergebnis = {}
    for n, e in b.exemplare.items():
        if not e.orte:
            continue
        isbn = geltende_isbn(b, e)
        fest = e.isbn_gescannt or isbn13(e.menschlich("isbn"))
        gruende = vereinigt(besondere.get(n, ()), gruende_von_hand(e.ereignisse))
        ergebnis[n] = Bestandsbuch(
            n, platz_aus(e.standort), e.buch,
            _buch_vom_ruecken(n, e.zeit, e.gelesen) if e.gelesen else None,
            isbn13(isbn), frozenset(filter(None, map(isbn13, (isbn, e.isbn_gescannt)))),
            fest, e.isbn_gescannt is not None,
            abgegeben=e.verlauf.status == Status.ABGEGEBEN, eingaben=bool(e.ereignisse),
            gesperrt=gesperrt(replace(e.angaben, gruende=gruende)),
            von_hand=max((x.zeitpunkt for x in e.ereignisse if x.feld == "standort"), default=None))

    for s, z in sorted(zeilen.items()):
        buch = ergebnis.get(z.exemplar)
        if buch is None:
            continue
        if s in funde.zeilen:
            eigene = gruppen.get((funde.zeilen[s]["aufnahme"], z.exemplar))
            if not eigene:
                continue
            position = b.regale.positionen.get((funde.boden(eigene), z.exemplar))
            aufnahme = funde.zeilen[s]["aufnahme"]
            rang = min((funde.rang[x["buchruecken"]] for x in eigene if x["buchruecken"] in funde.rang),
                       default=0)
            buch.gesehen.append(Gesehen(
                s, z.zeitpunkt, funde.platz(eigene, position), "fund", aufnahme, funde.ruecken(eigene),
                float(rang)))
        elif s in funde.aufnahmen:
            buch.gesehen.append(Gesehen(
                s, z.zeitpunkt, platz_aus(b.standorte[s]), "buch", s, ruecken.get(s)))
        elif x := scans.get(s):
            platz = platz_aus(x.daten["standort"])
            # In einer anderen Wohnung zählt der Scan, der Platz bleibt
            if (z.entscheidung == Wie.GENANNT and not z.umstellung
                    and wohnungen.vergleich(platz.kasten, buch.platz.kasten) == ANDERE):
                platz = None
            buch.gesehen.append(Gesehen(s, z.zeitpunkt, platz, "scan"))
    return ergebnis


def offene_katalogabfrage(e: Exemplar) -> bool:
    return e.wahl.abfrage == "offen" and not e.abfrage_aufgegeben


def offene_abfrage(e: Exemplar) -> bool:
    """Über das Buch kommt noch etwas: eine Abfrage oder Wahl, die niemand aufgegeben hat."""
    return offene_katalogabfrage(e) or (e.wahl_offen and not e.wahl_aufgegeben)
