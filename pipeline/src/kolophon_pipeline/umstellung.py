"""Umgestellt oder doppelt (contracts/): welche Sichtungen neu sind, was `core` dazu sagt und
was daraus für die Exemplare folgt."""
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import timedelta
from functools import cached_property

from kolophon_core.durchgang import durchgaenge
from kolophon_core.plaetze import ANDERE, wohnungen
from kolophon_core.scans import im_kasten
from kolophon_core.sichtungen import FRAGE, OFFEN, Frage, Sichtung, Umfeld, Wie, Zeile
from kolophon_core.umstellen import entscheiden as entscheide_sichtungen

from . import ids, scanzuordnung, sichten, zeilen as tabelle
from .kontext import Kontext

@dataclass
class Umstellung:
    zeilen: dict[str, Zeile]  # die Tabelle `sichtungen`, wie sie nach diesem Lauf steht
    fragen: dict[str, Frage] = field(default_factory=dict)  # die offenen
    wartend: dict[str, tuple[str, ...]] = field(default_factory=dict)  # Platzhalter -> Kandidaten
    # Je Sichtung eines Buchs oder Scans: das Exemplar oder der Platzhalter
    buecher: dict[str, str] = field(default_factory=dict)  # je Einzelaufnahme
    scans: dict[str, str] = field(default_factory=dict)  # je Scan mit Standort

    def kandidaten(self, platzhalter: str) -> tuple[str, ...]:
        if platzhalter.startswith(FRAGE):
            frage = self.fragen.get(platzhalter.removeprefix(FRAGE))
            return frage.kandidaten if frage else ()
        return self.wartend.get(platzhalter, ())

    def gleich(self) -> set[tuple[str, str]]:
        """Paare, die für die Sperre das gleiche Buch sind: ausgeschieden nur wegen Durchgang oder
        Rücken, und die Hälften getrennter Paare."""
        paare = {(z.exemplar, x) for z in self.zeilen.values() if z.exemplar
                 for x in z.gleich_fuer_sperre}
        return paare | self.getrennt()

    def getrennt(self) -> set[tuple[str, str]]:
        """`(neue, alte Hälfte)` je getrenntem Paar."""
        return {(z.exemplar, z.umgestelltes_exemplar) for z in self.zeilen.values()
                if z.exemplar and z.umgestelltes_exemplar and z.exemplar != z.umgestelltes_exemplar}


def ist_platzhalter(kennung: str) -> bool:
    return kennung.startswith((FRAGE, OFFEN))


def _antworten(ereignisse) -> dict[str, list[str | None]]:
    je: dict[str, list[str | None]] = {}
    for x in sorted(ereignisse, key=lambda x: (x.zeitpunkt, x.kennung)):
        if x.art == "umstellung_geklaert" and isinstance(x.daten.get("frage"), str):
            je.setdefault(x.daten["frage"], []).append(x.daten.get("gemeint"))
    return je


def _trennungen(ereignisse) -> list[str]:
    return [x.daten["umstellung"]
            for x in sorted(ereignisse, key=lambda x: (x.zeitpunkt, x.kennung))
            if x.art == "doch_zwei_buecher" and isinstance(x.daten.get("umstellung"), str)]


class _Lauf:
    def __init__(self, k: Kontext, b, zeilen: dict[str, Zeile], fertige: list[dict]):
        self.k, self.b, self.zeilen = k, b, zeilen
        self.funde = sichten.Regalfunde(k, b)
        # Je Gruppe die Sichtung: die mit Zeile, sonst der älteste Fund
        self.gruppen = self.funde.gruppen()
        self.sichtung_je_gruppe = {
            g: next((z["buchruecken"] for z in eigene if z["buchruecken"] in zeilen),
                    eigene[0]["buchruecken"])
            for g, eigene in self.gruppen.items()}
        self.buecher = [a for a in fertige if a["art"] == "buch" and not a["exemplar"]]
        self.scans = {x.kennung: x for x in b.ereignisse if scanzuordnung.ist_standortscan(x)}
        self.trennungen = _trennungen(b.ereignisse)

    @cached_property
    def ruecken_bilder(self) -> dict[str, str]:
        """Je Einzelaufnahme das Foto ihres Rückens."""
        return sichten.ruecken_der_aufnahmen(self.k)

    def offen(self, sichtung: str) -> bool:
        z = self.zeilen.get(sichtung)
        return z is None or z.entscheidung == Wie.FRAGE

    def faellig(self) -> bool:
        return (
            any(self.offen(s) for s in self.sichtung_je_gruppe.values())
            or any(self.offen(a["aufnahme"]) for a in self.buecher)
            or any(self.offen(s) for s in self.scans)
            or any(z.umstellung in self.trennungen and z.exemplar == z.umgestelltes_exemplar
                   for z in self.zeilen.values()))

    # --- Der Bestand ohne das, was noch offen ist ---

    def entschiedene_zuordnung(self) -> dict[str, str]:
        je = {}
        for gruppe, eigene in self.gruppen.items():
            s = self.sichtung_je_gruppe[gruppe]
            wem = tabelle.ziel(self.zeilen[s]) if s in self.zeilen else OFFEN + s
            for z in eigene:
                eigen = self.zeilen.get(z["buchruecken"])
                je[z["buchruecken"]] = (eigen and tabelle.ziel(eigen)) or wem
        return je

    def entschiedene_buecher(self) -> dict[str, str]:
        """Noch offene Einzelaufnahmen stehen darin unter ihrer eigenen Kennung: So sind sie
        ausgewertet, zählen aber nicht zum Bestand."""
        return {
            a["aufnahme"]: ids.kennung("exemplar", "aufnahme", a["aufnahme"])
            if self.offen(a["aufnahme"]) else tabelle.ziel(self.zeilen[a["aufnahme"]])
            for a in self.buecher}

    def entschiedene_scans(self) -> dict[str, str]:
        return {s: tabelle.ziel(self.zeilen[s]) for s in self.scans if s in self.zeilen}

    # --- Entscheiden ---

    def sichtungen(self, vorher, hole, waehle) -> tuple[list[Sichtung], list[Sichtung], set[str]]:
        """`(neue, offene, Scans, deren Abfrage aussteht)`."""
        neue, offene, abfrage_offen = [], [], set()

        def dazu(s: Sichtung) -> None:
            (offene if s.kennung in self.zeilen else neue).append(s)

        for (aufnahme, wem), eigene in self.gruppen.items():
            s = self.sichtung_je_gruppe[aufnahme, wem]
            if self.offen(s):
                gruppe = tabelle.ziel(self.zeilen[s]) if s in self.zeilen else wem
                dazu(self.funde.sichtung(s, aufnahme, eigene, gruppe))
        for a in self.buecher:
            neu = ids.kennung("exemplar", "aufnahme", a["aufnahme"])
            if self.offen(a["aufnahme"]) and neu in vorher.exemplare:
                dazu(sichten.buchsichtung(vorher, a, vorher.exemplare[neu], self.ruecken_bilder))
        for kennung, x in self.scans.items():
            if self.offen(kennung):
                s, offen = sichten.scansichtung(
                    self.k, x, scanzuordnung.neue_kennung(kennung), hole, waehle)
                dazu(s)
                if offen:
                    abfrage_offen.add(kennung)
        return neue, offene, abfrage_offen

    def wartet(self, vorher, buecher, abfrage_offen: set[str]) -> Callable[[Sichtung], bool]:
        """Regel 12."""
        wartende = [standort for _, standort in scanzuordnung.wartende_aufnahmen(self.k, vorher)]
        offen = {n for n, e in vorher.exemplare.items() if sichten.offene_abfrage(e)}
        # Ein Fund wartet nur auf die Katalogabfrage, nicht auf die Wahl der Ausgabe
        nur_gescannt = [
            b for n, b in buecher.items()
            if n in offen and sichten.offene_katalogabfrage(vorher.exemplare[n])
            and b.gesehen and all(g.art == "scan" for g in b.gesehen)]
        plaene = self.plaene()

        def wartet(s: Sichtung) -> bool:
            if s.art != "scan":
                return any(
                    plaene.vergleich(s.platz.kasten, b.platz.kasten) != ANDERE for b in nur_gescannt)
            genannt = tabelle.standort_aus(s.platz)
            return (
                s.kennung in abfrage_offen
                or any(im_kasten(o, genannt) for o in wartende)
                or any(n in offen and not b.gescannt and b.platz.kasten == s.platz.kasten
                       for n, b in buecher.items()))
        return wartet

    def plaene(self):
        return wohnungen(x for x in self.b.ereignisse
                         if x.art in ("regal_beschrieben", "regal_entfernt"))

    def entscheiden(self, vorher, besondere, vergleiche, hole, waehle):
        k = self.k
        plaene = self.plaene()
        buecher = sichten.bestandsbuecher(
            vorher, self.funde, self.zeilen, self.scans, besondere, plaene, self.ruecken_bilder)
        # Offene Einzelaufnahmen sind dafür ausgewertet, aber noch keine Bücher des Bestands
        for a in self.buecher:
            if self.offen(a["aufnahme"]):
                buecher.pop(ids.kennung("exemplar", "aufnahme", a["aufnahme"]), None)
        neue, offene, abfrage_offen = self.sichtungen(vorher, hole, waehle)
        aufnahmen = self.funde.durchgangsaufnahmen()
        umfeld = Umfeld(
            wohnungen=plaene, aufnahmen=aufnahmen,
            durchgang=durchgaenge(
                aufnahmen.values(), timedelta(minutes=k.konfig.schwellen.durchgang_pause_minuten)),
            ohne_beleg=frozenset(self.funde.ohne_beleg), vergleiche=vergleiche,
            wartet=self.wartet(vorher, buecher, abfrage_offen),
            fragekennung=lambda s: ids.kennung("frage", s),
            umstellkennung=lambda s: ids.kennung("umstellung", s),
            trennkennung=lambda u: ids.kennung("exemplar", "umstellung", u),
            zugeordnet_um=k.beginn or k.uhr(),  # die eine Zeit aus der Uhr (contracts/)
            aehnlich_ab=k.konfig.schwellen.titel_aehnlich_ab)
        ergebnis, _ = entscheide_sichtungen(
            neue, buecher, self.zeilen, umfeld, offene=offene, antworten=_antworten(self.b.ereignisse),
            trennungen=self.trennungen)
        return ergebnis

    # --- Was daraus folgt ---

    def ergebnis(self, entschieden) -> tuple[dict[str, str], Umstellung]:
        """`(je Fund, wem er gehört, Umstellung)`."""
        zeilen = entschieden.zeilen if entschieden else self.zeilen
        zuordnung = entschieden.zuordnung if entschieden else {}

        def wem(sichtung: str) -> str | None:
            if ziel := zuordnung.get(sichtung):
                return ziel
            return tabelle.ziel(zeilen[sichtung]) if sichtung in zeilen else None

        funde = {}
        for gruppe, eigene in self.gruppen.items():
            s = self.sichtung_je_gruppe[gruppe]
            for z in eigene:
                kennung = z["buchruecken"]
                eigen = kennung != s and kennung in zeilen
                if ziel := wem(kennung) if eigen else wem(s):
                    funde[kennung] = ziel
        u = Umstellung(
            zeilen,
            dict(entschieden.fragen) if entschieden else {},
            dict(entschieden.wartend) if entschieden else {},
            {a["aufnahme"]: w for a in self.buecher if (w := wem(a["aufnahme"]))},
            {s: w for s in self.scans if (w := wem(s))})
        return funde, u


def entscheiden(
    k: Kontext, b, zeilen: dict[str, Zeile], fertige: list[dict], *, vorher: Callable,
    besondere: dict, vergleiche, hole, waehle,
) -> Umstellung:
    """Entscheidet jede noch offene Sichtung und setzt `b.regale` auf das Ergebnis.

    `vorher(zuordnung, buecher, scans)` setzt den Bestand aus dem schon Entschiedenen zusammen.
    """
    lauf = _Lauf(k, b, zeilen, fertige)
    entschieden = None
    if lauf.faellig():
        stand = vorher(lauf.entschiedene_zuordnung(), lauf.entschiedene_buecher(),
                       lauf.entschiedene_scans())
        entschieden = lauf.entscheiden(stand, besondere, vergleiche, hole, waehle)
    funde, u = lauf.ergebnis(entschieden)
    b.regale.umsetzen(funde)
    return u
