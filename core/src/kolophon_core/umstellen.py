"""Umgestellt oder doppelt (contracts/, Regeln 1 bis 12, Entscheidung 0020).

Im Zweifel umgestellt, nicht doppelt. Jede Sichtung wird einmal entschieden; `zeilen` sind die
schon getroffenen Entscheidungen. Nichts hier fragt eine Uhr, ein Netz oder ein Modell selbst.
"""
import math
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import replace
from datetime import datetime

from .gleiches_buch import aehnlicher_titel, gleiches_buch, schluessel, widerspricht
from .plaetze import ANDERE, GLEICH, Platz, am_ort, gleiches_fach
from .reihenfolge import der_reihe_nach, ergaenzt, zusammengefuegt
from .serienscan import regalfolge
from .sichtungen import (
    FRAGE, OFFEN, Bestandsbuch, Ergebnis, Frage, Gesehen, Grund, Sichtung, Umfeld, Urteil, Wie,
    Zeile,
)

_FUNDE = ("fund", "buch")  # alles, was ein Foto zeigt


def _folge(s) -> tuple:
    return s.zeit, s.kennung


def _juengste(b: Bestandsbuch) -> datetime | None:
    """Zeit der letzten Sichtung, die am Platz etwas sagt."""
    return max((g.zeit for g in b.gesehen if g.platz is not None), default=None)


def _aelter(s: Sichtung, b: Bestandsbuch) -> bool:
    letzte = _juengste(b)
    return letzte is not None and s.zeit < letzte


def _alter_platz(b: Bestandsbuch) -> tuple[Gesehen, Gesehen] | None:
    """`(letzte Sichtung am alten Platz, erste seither am jetzigen)`; None, wenn das Buch nicht
    durch Sichtungen an einen anderen Platz kam."""
    verlauf = sorted((g for g in b.gesehen if g.platz is not None), key=_folge)
    if not verlauf or not gleiches_fach(verlauf[-1].platz, b.platz):
        return None  # Von Hand woandershin gestellt
    seither = verlauf[-1]
    for g in reversed(verlauf[:-1]):
        if not gleiches_fach(g.platz, b.platz):
            return g, seither
        seither = g
    return None


class _Lauf:
    def __init__(self, buecher: Mapping[str, Bestandsbuch], zeilen: Mapping[str, Zeile],
                 umfeld: Umfeld):
        self.buecher = {n: replace(b, gesehen=list(b.gesehen)) for n, b in buecher.items()}
        self.zeilen = dict(zeilen)
        self.umfeld = umfeld
        # Die Reihenfolge im Fach, wie sie vor diesem Lauf war
        self.vorher = {n: b.platz for n, b in buecher.items()}
        self.weitere_funde: dict[str, list[Gesehen]] = defaultdict(list)
        self.gruppen: dict[str, str] = {}  # was die Lage nennt -> Exemplar oder Platzhalter
        self.zuordnung: dict[str, str] = {}
        self.fragen: dict[str, Frage] = {}
        self.wartend: dict[str, tuple[str, ...]] = {}
        # Je Sichtung, für die Sperre; was schon gespeichert ist, bleibt
        self._paare: dict[str, set[str]] | None = None  # je Exemplar die anderen Hälften
        self.gleich: dict[str, set[str]] = defaultdict(set, {
            z.sichtung: set(z.gleich_fuer_sperre) for z in zeilen.values() if z.gleich_fuer_sperre})
        self._verzeichnis: dict[tuple[str, str], set[str]] = defaultdict(set)
        for b in self.buecher.values():
            self._eintragen(b)

    def _eintragen(self, b: Bestandsbuch) -> None:
        for s in schluessel(b.buch, b.isbns):
            self._verzeichnis[s].add(b.exemplar)

    # --- Rückenvergleich und Kandidaten ---

    def urteil(self, s: Sichtung, b: Bestandsbuch) -> str | None:
        """None: Die Antwort steht noch aus. Fehlt ein Rückenbild, ist es `unklar`."""
        bilder = [g for g in b.gesehen if g.ruecken and g.kennung != s.kennung]
        if not bilder or not s.ruecken:
            return Urteil.UNKLAR
        frueher = [g for g in bilder if g.zeit <= s.zeit]
        alt = max(frueher, key=_folge) if frueher else min(bilder, key=_folge)
        paar = (alt.ruecken, s.ruecken) if alt.zeit <= s.zeit else (s.ruecken, alt.ruecken)
        return Urteil.PASST if paar[0] == paar[1] else self.umfeld.vergleiche(*paar)

    def in_aufnahme(self, b: Bestandsbuch, aufnahme: str | None) -> bool:
        """Zwei Rücken einer Aufnahme gehen nie an dasselbe Exemplar."""
        return aufnahme is not None and any(g.aufnahme == aufnahme for g in b.gesehen)

    def anderswo(self, s: Sichtung, b: Bestandsbuch) -> bool:
        """Im selben Durchgang an einem anderen Platz fotografiert: Je Platz zählt nur die jüngste
        fertige Aufnahme."""
        aufnahmen, durchgang = self.umfeld.aufnahmen, self.umfeld.durchgang
        if s.aufnahme not in aufnahmen:
            return False
        nummer = durchgang[s.aufnahme]
        hier = [a for a in aufnahmen.values() if a.fertig and durchgang[a.aufnahme] == nummer]
        for g in b.gesehen:
            a = aufnahmen.get(g.aufnahme)
            if a is None or durchgang[a.aufnahme] != nummer or g.platz is None:
                continue
            if gleiches_fach(g.platz, s.platz):
                continue
            rang = (a.abgeschlossen, a.aufnahme)
            if not any((x.abgeschlossen, x.aufnahme) > rang and x.zeigt(a.kasten, g.platz.boden)
                       for x in hier):
                return True
        return False

    def gleiche(self, s: Sichtung) -> list[Bestandsbuch]:
        """Das gleiche Buch in derselben oder unbekannten Wohnung, noch im Bestand und nicht schon
        eine andere Sichtung derselben Aufnahme. Durchgang und Rücken sieht erst der Aufrufer."""
        aehnliche = set().union(
            *(self._verzeichnis.get(x, ()) for x in schluessel(s.buch, s.isbns)))
        return [
            b for b in map(self.buecher.__getitem__, sorted(aehnliche))
            if not b.abgegeben
            and gleiches_buch(s.buch, s.isbns, s.fest, b.buch, b.isbns, b.fest)
            and not self.in_aufnahme(b, s.aufnahme)
            and self.umfeld.wohnungen.vergleich(s.platz.kasten, b.platz.kasten) != ANDERE
        ]

    def partner(self, kennung: str) -> set[str]:
        """Die anderen Hälften getrennter Paare."""
        if self._paare is None:  # Neue Paare entstehen nur beim Trennen
            self._paare = defaultdict(set)
            for z in self.zeilen.values():
                alt, neu = z.umgestelltes_exemplar, z.exemplar
                if neu and alt and neu != alt:
                    self._paare[alt].add(neu)
                    self._paare[neu].add(alt)
        return self._paare.get(kennung, set())

    # --- Zuordnen ---

    def _gesehen(self, s: Sichtung, b: Bestandsbuch, platz: Platz | None) -> None:
        neuer = not _aelter(s, b) and (b.von_hand is None or s.zeit >= b.von_hand)
        b.gesehen.append(Gesehen(
            s.kennung, s.zeit, platz, s.art, s.aufnahme, s.ruecken, s.rang))
        if platz is not None and neuer:
            # Ohne genanntes Fach bleibt im selben Kasten das bisherige
            if platz.boden is None and platz.kasten == b.platz.kasten:
                platz = replace(b.platz, raum=platz.raum or b.platz.raum)
            b.platz = platz
        if s.art == "scan":
            b.gescannt = True
        b.isbns |= s.isbns
        b.fest = b.fest or s.fest
        b.isbn = b.isbn or s.fest
        self._eintragen(b)

    def _zeile(self, s: Sichtung, wie: Wie, exemplar: str | None, **mehr) -> None:
        alt = self.zeilen.get(s.kennung)
        self.zeilen[s.kennung] = Zeile(
            s.kennung, s.zeit, str(wie), exemplar, frage=alt.frage if alt else None,
            zugeordnet_um=self.umfeld.zugeordnet_um,
            gleich_fuer_sperre=tuple(sorted(self.gleich.pop(s.kennung, set()) - {exemplar})), **mehr)

    def _merke(self, s: Sichtung, ziel: str) -> None:
        self.zuordnung[s.kennung] = ziel
        if s.gruppe:
            self.gruppen.setdefault(s.gruppe, ziel)

    def zuordnen(self, s: Sichtung, b: Bestandsbuch, wie: Wie, *, vergleich: str | None = None,
                 platz: Platz | None = None, bleibt: bool = False) -> None:
        """`vergleich`: Es ist ein Umstellen mit Hinweis. `bleibt`: Der Platz ändert sich nicht."""
        mehr = {}
        if vergleich is not None and not _aelter(s, b) and not gleiches_fach(b.platz, s.platz):
            bilder = [g for g in b.gesehen if g.ruecken]
            vorher = max(bilder, key=_folge).ruecken if bilder else None
            mehr = dict(
                umstellung=self.umfeld.umstellkennung(s.kennung), umgestelltes_exemplar=b.exemplar,
                von=b.platz, nach=s.platz, ruecken_vorher=vorher, ruecken_nachher=s.ruecken,
                vergleich=str(Urteil.PASST if vergleich == Urteil.PASST and vorher and s.ruecken
                              else Urteil.UNKLAR))
        self._zeile(s, wie, b.exemplar, **mehr)
        self._gesehen(s, b, None if bleibt else platz or s.platz)
        self._merke(s, b.exemplar)

    def neu(self, s: Sichtung, wie: Wie = Wie.NEU) -> None:
        self.buecher[s.neu] = b = Bestandsbuch(
            s.neu, s.platz, s.buch, s.gelesen, s.fest or min(s.isbns, default=None), s.isbns, s.fest)
        self._eintragen(b)
        self._zeile(s, wie, s.neu)
        self._gesehen(s, b, s.platz)
        self._merke(s, s.neu)

    def frage(self, s: Sichtung, grund: Grund, kandidaten: Iterable[Bestandsbuch]) -> None:
        alt = self.zeilen.get(s.kennung)
        kennung = alt.frage if alt and alt.frage else self.umfeld.fragekennung(s.kennung)
        self.zeilen[s.kennung] = Zeile(
            s.kennung, s.zeit, str(Wie.FRAGE), frage=kennung,
            zugeordnet_um=alt.zugeordnet_um if alt else self.umfeld.zugeordnet_um,
            gleich_fuer_sperre=tuple(sorted(self.gleich.get(s.kennung, set()))))
        reihe = sorted(kandidaten, key=lambda b: (b.platz.kasten, regalfolge(
            {"boden": b.platz.boden, "reihe": b.platz.reihe, "position": b.platz.position},
            b.exemplar)))
        self.fragen[kennung] = Frage(kennung, s, str(grund), tuple(b.exemplar for b in reihe))
        self._merke(s, FRAGE + kennung)

    def warte(self, s: Sichtung, kandidaten: Iterable[Bestandsbuch] = ()) -> None:
        """Noch nicht entschieden: keine Zeile, der nächste Lauf sieht sie wieder."""
        ziel = OFFEN + s.kennung
        self.wartend[ziel] = tuple(b.exemplar for b in kandidaten)
        self._merke(s, ziel)

    def dazu(self, s: Sichtung, ziel: str) -> None:
        """Ein weiterer Fund zu einer offenen oder wartenden Sichtung."""
        if ziel.startswith(FRAGE):
            kennung = ziel.removeprefix(FRAGE)
            self.zeilen[s.kennung] = Zeile(
                s.kennung, s.zeit, str(Wie.FRAGE), frage=kennung,
                zugeordnet_um=self.umfeld.zugeordnet_um,
                gleich_fuer_sperre=tuple(sorted(self.gleich.get(s.kennung, set()))))
            self.weitere_funde[kennung].append(
                Gesehen(s.kennung, s.zeit, s.platz, s.art, s.aufnahme, s.ruecken, s.rang))
        self.zuordnung[s.kennung] = ziel

    # --- Regel 2: erst am Platz ---

    def am_platz(self, s: Sichtung) -> bool:
        """Ein Fund, den die Lage einem Buch zuschreibt. Wer laut Bestand nicht mehr dort steht oder
        anders heißt, ist es nicht."""
        ziel = self.gruppen.get(s.gruppe, s.gruppe) if s.gruppe else None
        if ziel is None:
            return False
        if ziel.startswith((FRAGE, OFFEN)):
            self.dazu(s, ziel)
            return True
        b = self.buecher.get(ziel)
        if b is None or self.in_aufnahme(b, s.aufnahme):
            return False
        if not gleiches_fach(b.platz, s.platz) and not _aelter(s, b):
            return False
        durchgang = self.umfeld.durchgang
        nummer = durchgang.get(s.aufnahme)
        frueher = [durchgang.get(g.aufnahme) for g in b.gesehen if g.aufnahme in durchgang]
        if frueher and nummer not in frueher and widerspricht(
                s.lesung, b.buch, b.lesung, self.umfeld.aehnlich_ab):
            if b.gesperrt:  # Nur der Titel spricht dagegen: Er kann falsch gelesen sein
                self.gleich[s.kennung].add(b.exemplar)
            return False
        self.zuordnen(s, b, Wie.PLATZ)
        return True

    def scan_am_platz(self, s: Sichtung) -> bool:
        """Nach der ISBN unter den Büchern ohne gültigen Scan."""
        dort = sorted(
            (b for b in self.buecher.values() if b.isbn == s.fest and am_ort(b.platz, s.platz)),
            key=lambda b: (b.platz.reihe or 0, b.platz.position or 0, b.exemplar))
        if offen := [b for b in dort if not b.gescannt]:
            self.zuordnen(s, offen[0], Wie.PLATZ)
        elif self.umfeld.wartet(s):
            self.warte(s)
        elif dort:
            self.neu(s)  # Ein weiteres Exemplar daneben; anderswo wird nicht gesucht
        else:
            return False
        return True

    # --- Regel 10 ---

    def genannt(self, s: Sichtung) -> None:
        b = self.buecher.get(s.genannt)
        if b is None:
            return  # Das genannte Buch fehlt noch: Das Ereignis bleibt offen
        andere = self.umfeld.wohnungen.vergleich(b.platz.kasten, s.platz.kasten) == ANDERE
        self.zuordnen(
            s, b, Wie.GENANNT, vergleich=None if andere else Urteil.UNKLAR, bleibt=andere)

    # --- Regel 3: im selben Kasten ---

    def im_kasten(self, s: Sichtung) -> bool:
        alle = [b for b in self.gleiche(s) if not self.anderswo(s, b)]
        kasten = [b for b in alle if b.platz.kasten == s.platz.kasten]
        treffer = [b for b in kasten if gleiches_fach(b.platz, s.platz)]
        if not treffer:
            if s.art == "scan":
                treffer = [b for b in kasten if not b.gescannt]
            elif s.ganzer_kasten:
                treffer = kasten
        if len(treffer) != 1 or self.partner(treffer[0].exemplar) & {b.exemplar for b in alle}:
            return False  # Bei mehreren gilt Regel 4
        self.zuordnen(s, treffer[0], Wie.FACH)
        return True

    # --- Regel 2: der Reihe nach ---

    @staticmethod
    def _fach(p: Platz) -> tuple:
        return p.kasten, p.boden, p.reihe or 0

    def reihenfolge(self, batch: Sequence[Sichtung], offen: list[Sichtung]) -> list[Sichtung]:
        """Je Fach der Aufnahme, das der Bestand schon kennt, ohne Rückenvergleich.
        Zurück: was danach noch offen ist."""
        je_fach: dict[tuple, list[Sichtung]] = defaultdict(list)
        for s in batch:
            if s.art == "fund" and s.platz.boden is not None:
                je_fach[self._fach(s.platz)].append(s)
        rest = list(offen)
        for fach, alle in sorted(je_fach.items()):
            if any(s in rest for s in alle):
                self._im_fach(fach, alle, rest)
        return rest

    def _bisherige_folge(self, fach: tuple, aufnahme: str | None) -> list[Bestandsbuch]:
        """Die Bücher des Fachs von links, wie sie ohne diese Aufnahme standen: nach den Funden
        der jüngsten früheren, wer dort fehlte, hinter seinen Nachbarn von davor."""
        buecher = {
            n: b for n, b in sorted(self.buecher.items())
            if not b.abgegeben and self._fach(b.platz) == fach == self._fach(self.vorher.get(n, b.platz))}
        je_aufnahme: dict[str, dict[str, float]] = defaultdict(dict)
        zeiten: dict[str, datetime] = {}
        for n, b in buecher.items():
            for g in b.gesehen:
                if (g.art == "fund" and g.aufnahme != aufnahme and g.platz
                        and self._fach(g.platz) == fach):
                    je_aufnahme[g.aufnahme][n] = min(g.rang, je_aufnahme[g.aufnahme].get(n, g.rang))
                    zeiten[g.aufnahme] = g.zeit
        folge = zusammengefuegt([
            sorted(je_aufnahme[a], key=lambda n: (je_aufnahme[a][n], n))
            for a in sorted(je_aufnahme, key=lambda a: (zeiten[a], a), reverse=True)])
        # Ohne frühere Funde, etwa nur gescannt: hinten, nach dem Platz
        ohne = sorted(
            (n for n, b in buecher.items() if n not in folge and not self.in_aufnahme(b, aufnahme)),
            key=lambda n: (buecher[n].platz.position or math.inf, n))
        return [buecher[n] for n in [*folge, *ohne]]

    def _im_fach(self, fach: tuple, alle: list[Sichtung], rest: list[Sichtung]) -> None:
        aufnahme, ab = alle[0].aufnahme, self.umfeld.aehnlich_ab
        alt = [
            b for b in self._bisherige_folge(fach, aufnahme)
            if self.in_aufnahme(b, aufnahme) or not self.anderswo(alle[0], b)]
        if not alt:
            return
        offen = {s.kennung: s for s in alle if s in rest}
        # Wer wartet, wird nicht zugeordnet, hält aber seinen Platz in der Reihe
        ohne_buch = offen | {
            s.kennung: s for s in alle if self.zuordnung.get(s.kennung) == OFFEN + s.kennung}

        # Die Rücken der Aufnahme von links, die schon zugeordneten als Anker
        anker_je_buch = {}
        for j, b in enumerate(alt):
            raenge = [
                (g.rang, g.kennung) for g in b.gesehen
                if g.art == "fund" and g.aufnahme == aufnahme and g.platz and self._fach(g.platz) == fach]
            if raenge:
                anker_je_buch[j] = min(raenge)
        folge = sorted(
            [(s.rang, s.kennung, s, None) for s in ohne_buch.values()]
            + [(rang, kennung, None, j) for j, (rang, kennung) in anker_je_buch.items()],
            key=lambda x: x[:2])
        anker = {i: j for i, (_, _, _, j) in enumerate(folge) if j is not None}
        zu_vergeben = [i for i, (_, _, s, _) in enumerate(folge) if s is not None]
        frei = [j for j, b in enumerate(alt) if not self.in_aufnahme(b, aufnahme)]
        anderswo_im_bestand = {
            s.kennung for s in ohne_buch.values()
            if s.lesung.titel and any(self._fach(x.platz) != fach for x in self.gleiche(s))}

        def aehnlich(s: Sichtung, b: Bestandsbuch) -> bool:
            return aehnlicher_titel(s.lesung, b.lesung, ab) or aehnlicher_titel(s.lesung, b.buch, ab)

        def passt(i: int, j: int) -> float | None:
            s, b = folge[i][2], alt[j]
            if s is None or j not in frei or widerspricht(s.lesung, b.buch, b.lesung, ab):
                return None
            titel = s.lesung.titel, b.buch.titel or b.lesung.titel
            # Ein gelesener Rücken, dessen Buch anderswo steht, nimmt keines ohne Titel
            if titel[0] and not titel[1] and s.kennung in anderswo_im_bestand:
                return None
            if all(titel):
                return 2.0 if aehnlich(s, b) else 1.5
            return 1.0 if not any(titel) else 0.5

        # Gelesene Rücken zuerst zu ähnlichen Titeln, wo im Fach sie auch stehen
        gelesen = ergaenzt(
            zu_vergeben, frei, {},
            lambda i, j: passt(i, j) if aehnlich(folge[i][2], alt[j]) else None)
        paare = der_reihe_nach(len(folge), len(alt), anker | gelesen, passt)
        # Dann alles Übrige gegen alle Übrigen im Fach
        frei_dann = [j for j in frei if j not in gelesen.values()]
        paare = ergaenzt([i for i in zu_vergeben if i not in gelesen], frei_dann, paare, passt)
        paare |= gelesen

        # Bei ungleicher Zahl sieht niemand, welcher Rücken das gesperrte Buch ist;
        # sicher ist nur, wer zu einem ähnlichen Titel kam
        ungleich = len(zu_vergeben) != len(frei)
        for i in zu_vergeben:
            s = folge[i][2]
            sicher = i in paare and aehnlich(s, alt[paare[i]])
            wahl = frei_dann if ungleich and not sicher else (
                [] if i in paare else [j for j in frei_dann if j not in paare.values()])
            self.gleich[s.kennung] |= {
                alt[j].exemplar for j in wahl
                if alt[j].gesperrt and not widerspricht(s.lesung, alt[j].buch, alt[j].lesung, ab)}
        for i, j in sorted(paare.items()):
            s = folge[i][2]
            if s.kennung in offen:
                self.zuordnen(s, alt[j], Wie.PLATZ)
                rest.remove(s)

    def wartende_unlesbare(self, sichtungen: Iterable[Sichtung]) -> None:
        """Ohne Titel gibt es keine Kandidaten; solange er wartet, kann er jedes Buch seines
        Fachs sein, das die Aufnahme sonst nicht zeigt."""
        for s in sichtungen:
            ziel = OFFEN + s.kennung
            if ziel not in self.wartend or s.art != "fund" or s.lesung.titel:
                continue
            fach = {
                n for n, b in self.buecher.items()
                if not b.abgegeben and b.platz.kasten == s.platz.kasten
                and gleiches_fach(b.platz, s.platz) and not self.in_aufnahme(b, s.aufnahme)}
            self.wartend[ziel] = tuple(sorted(fach | set(self.wartend[ziel])))

    # --- Regeln 4 bis 7 ---

    def belegt_weg(self, b: Bestandsbuch, s: Sichtung, alt: Gesehen) -> bool:
        """Wurde das Fach seit der letzten Sichtung dort ohne das Buch fotografiert?"""
        kasten, boden = alt.platz.kasten, alt.platz.boden
        for a in self.umfeld.aufnahmen.values():
            if (not a.fertig or a.aufnahme == s.aufnahme or not a.zeigt(kasten, boden)
                    or not alt.zeit < a.abgeschlossen <= s.zeit or self.in_aufnahme(b, a.aufnahme)):
                continue
            if not any(x == a.aufnahme and boden in (y, None) for x, y in self.umfeld.ohne_beleg):
                return True
        return False

    def trennen(self, b: Bestandsbuch, ab: tuple, alt: Platz) -> None:
        """Was seit dem Umstellen nicht am alten Platz war, wird ein eigenes Exemplar."""
        zeit_ab, kennung = ab
        umstellung = self.umfeld.umstellkennung(kennung)
        weg = [g for g in b.gesehen
               if _folge(g) >= ab and g.platz is not None and not gleiches_fach(g.platz, alt)]
        if not weg:
            return
        neu = self.umfeld.trennkennung(umstellung)
        bleibt = [g for g in b.gesehen if g not in weg]
        b.gesehen = bleibt
        dort = [g for g in bleibt if g.platz is not None]
        if b.von_hand is None or b.von_hand < zeit_ab:
            b.platz = max(dort, key=_folge).platz if dort else alt
        self.buecher[neu] = replace(
            b, exemplar=neu, gesehen=weg, platz=max(weg, key=_folge).platz, von_hand=None,
            eingaben=any(g.art == "scan" for g in weg), gesperrt=b.gesperrt,
            gescannt=any(g.art == "scan" for g in weg), abgegeben=False)
        self._eintragen(self.buecher[neu])
        self._paare = None
        for g in weg:
            zeile = self.zeilen.get(g.kennung) or Zeile(g.kennung, g.zeit, str(Wie.PLATZ))
            self.zeilen[g.kennung] = replace(zeile, exemplar=neu, umgestelltes_exemplar=b.exemplar)
            if g.kennung in self.zuordnung:
                self.zuordnung[g.kennung] = neu
        for gruppe, ziel in list(self.gruppen.items()):
            if ziel == b.exemplar:
                del self.gruppen[gruppe]

    def zurueck(self, s: Sichtung, kandidaten: list[Bestandsbuch]) -> bool:
        """Regel 6: Der alte Platz zeigt das Buch wieder. Ohne Beleg, dass es weg war: trennen."""
        for b in kandidaten:
            verlauf = _alter_platz(b)
            if verlauf is None or _aelter(s, b):
                continue
            alt, seither = verlauf
            if not gleiches_fach(alt.platz, s.platz):
                continue
            urteil = self.urteil(s, b)
            if urteil is None:
                self.warte(s, [b])
                return True
            if urteil == Urteil.VERSCHIEDEN or self.belegt_weg(b, s, alt):
                continue
            self.trennen(b, _folge(seither), alt.platz)
            self.zuordnen(s, b, Wie.PLATZ)
            return True
        return False

    def ohne_durchgang(self, s: Sichtung, kandidaten: list[Bestandsbuch]) -> list[Bestandsbuch]:
        dort = [b for b in kandidaten if self.anderswo(s, b)]
        self.gleich[s.kennung] |= {b.exemplar for b in dort}
        return [b for b in kandidaten if b not in dort]

    def verglichen(
        self, s: Sichtung, kandidaten: list[Bestandsbuch]
    ) -> dict[str, str] | None:
        """Je Kandidat sein Urteil, ohne die deutlich verschiedenen; None: eines steht noch aus."""
        urteile = {b.exemplar: self.urteil(s, b) for b in kandidaten}
        if any(u is None for u in urteile.values()):
            return None
        verschieden = {n for n, u in urteile.items() if u == Urteil.VERSCHIEDEN}
        self.gleich[s.kennung] |= verschieden
        return {n: u for n, u in urteile.items() if n not in verschieden}

    def umstellen(self, s: Sichtung, b: Bestandsbuch, urteil: str, wie: Wie = Wie.UMGESTELLT) -> None:
        if _aelter(s, b) or gleiches_fach(b.platz, s.platz):
            self.zuordnen(s, b, wie if wie == Wie.ANTWORT else Wie.PLATZ)
        else:
            self.zuordnen(s, b, wie, vergleich=urteil)

    def in_der_wohnung(self, s: Sichtung) -> None:
        alle = self.gleiche(s)
        if s.art == "fund" and self.zurueck(s, alle):
            return None
        urteile = self.verglichen(s, self.ohne_durchgang(s, alle))
        if urteile is None:
            return self.warte(s, alle)
        bleiben = [self.buecher[n] for n in urteile]
        if not bleiben:
            return self.neu(s)
        sicher = (len(bleiben) == 1 and self.umfeld.wohnungen.vergleich(
            s.platz.kasten, bleiben[0].platz.kasten) == GLEICH)
        if sicher:
            return self.umstellen(s, bleiben[0], urteile[bleiben[0].exemplar])
        grund = Grund.MEHRERE_PASSEN if len(bleiben) > 1 else Grund.WOHNUNG_UNBEKANNT
        return self.frage(s, grund, bleiben)

    # --- Regel 8: offene Fragen ---

    def offene_pruefen(
        self, offene: dict[str, Sichtung], antworten: Mapping[str, Sequence[str | None]],
        *, nur_antworten: bool = False,
    ) -> None:
        """Bis sich nichts ändert: Eine wirksame Antwort gilt, sonst entscheidet, was übrig ist."""
        geaendert = True
        while geaendert:
            geaendert = False
            for kennung, s in sorted(offene.items(), key=lambda f: _folge(f[1])):
                aufnahmen = {
                    g.aufnahme for g in self.weitere_funde.get(kennung, []) if g.aufnahme} | {s.aufnahme}
                kandidaten = [
                    b for b in self.gleiche(s)
                    if not any(self.in_aufnahme(b, a) for a in aufnahmen)]
                kandidaten = self.ohne_durchgang(s, kandidaten)
                urteile = self.verglichen(s, kandidaten)
                wirksam = [x for x in antworten.get(kennung, ())
                           if x is None or x in (urteile or {b.exemplar: 0 for b in kandidaten})]
                if wirksam:
                    if wirksam[0] is None:
                        self.neu(s, Wie.ANTWORT)
                    else:
                        self.umstellen(s, self.buecher[wirksam[0]],
                                       (urteile or {}).get(wirksam[0], Urteil.UNKLAR), Wie.ANTWORT)
                elif nur_antworten:
                    continue
                elif urteile is None:
                    self.frage(s, Grund.MEHRERE_PASSEN if len(kandidaten) > 1
                               else Grund.WOHNUNG_UNBEKANNT, kandidaten)
                    continue
                elif not urteile:
                    self.neu(s)
                elif len(urteile) == 1 and self.umfeld.wohnungen.vergleich(
                        s.platz.kasten, self.buecher[next(iter(urteile))].platz.kasten) == GLEICH:
                    ((n, urteil),) = urteile.items()
                    self.umstellen(s, self.buecher[n], urteil)
                else:
                    self.frage(s, Grund.MEHRERE_PASSEN if len(urteile) > 1
                               else Grund.WOHNUNG_UNBEKANNT, [self.buecher[n] for n in urteile])
                    continue
                self.beantwortet(kennung, s)
                del offene[kennung]
                geaendert = True

    def beantwortet(self, frage: str, s: Sichtung) -> None:
        """Die weiteren Funde der Frage gehören jetzt zum selben Exemplar."""
        exemplar = self.zeilen[s.kennung].exemplar
        self.fragen.pop(frage, None)
        self.zeilen[s.kennung] = replace(self.zeilen[s.kennung], frage=frage)
        for g in self.weitere_funde.get(frage, []):
            alt = self.zeilen.get(g.kennung)
            zeit = alt.zeitpunkt if alt else g.zeit
            self.zeilen[g.kennung] = Zeile(
                g.kennung, zeit, self.zeilen[s.kennung].entscheidung, exemplar, frage=frage,
                zugeordnet_um=self.umfeld.zugeordnet_um,
                gleich_fuer_sperre=tuple(sorted(self.gleich.get(g.kennung, set()) - {exemplar})))
            self.buecher[exemplar].gesehen.append(g)
            if g.kennung in self.zuordnung:
                self.zuordnung[g.kennung] = exemplar
        for gruppe, ziel in list(self.gruppen.items()):
            if ziel == FRAGE + frage:
                self.gruppen[gruppe] = exemplar


def entscheiden(
    sichtungen: Iterable[Sichtung],
    buecher: Mapping[str, Bestandsbuch],
    zeilen: Mapping[str, Zeile],
    umfeld: Umfeld,
    *,
    offene: Iterable[Sichtung] = (),
    antworten: Mapping[str, Sequence[str | None]] | None = None,
    trennungen: Iterable[str] = (),
) -> tuple[Ergebnis, dict[str, Bestandsbuch]]:
    """`sichtungen`: die noch nicht entschiedenen. `buecher`: der Bestand aus den entschiedenen.
    `offene`: Sichtungen mit offener Frage aus früheren Läufen, `zeilen` nennt ihre Frage.
    `antworten`: je Frage das `gemeint` jeder `umstellung_geklaert`, die älteste zuerst.
    `trennungen`: die `umstellung` jedes `doch_zwei_buecher`.
    """
    lauf = _Lauf(buecher, zeilen, umfeld)
    antworten = antworten or {}
    for umstellung in trennungen:
        for z in list(lauf.zeilen.values()):
            if z.umstellung != umstellung or z.exemplar != z.umgestelltes_exemplar or not z.von:
                continue
            if b := lauf.buecher.get(z.exemplar):
                lauf.trennen(b, (z.zeitpunkt, z.sichtung), z.von)

    offen: dict[str, Sichtung] = {}
    for s in sorted(offene, key=_folge):
        frage = lauf.zeilen[s.kennung].frage
        if frage in offen:
            lauf.weitere_funde[frage].append(
                Gesehen(s.kennung, s.zeit, s.platz, s.art, s.aufnahme, s.ruecken, s.rang))
        else:
            offen[frage] = s
    # Was ein Mensch beantwortet hat, steht fest, bevor etwas anderes entschieden wird
    lauf.offene_pruefen(offen, antworten, nur_antworten=True)

    neue = sorted(sichtungen, key=_folge)
    rest: set[str] = set()  # Kennungen, die am Platz nichts gefunden haben
    for s in neue:  # Regel 2: zuerst alle am Platz
        if s.eigenes_buch:
            lauf.neu(s)
        elif s.genannt:
            lauf.genannt(s)
        elif s.art == "scan":
            if not lauf.scan_am_platz(s):
                rest.add(s.kennung)
        elif not (s.art == "fund" and lauf.am_platz(s)):
            rest.add(s.kennung)

    batches: dict[tuple, list[Sichtung]] = defaultdict(list)
    for s in neue:
        batches[(s.aufnahme or s.kennung)].append(s)
    for batch in sorted(batches.values(), key=lambda b: min(map(_folge, b))):
        offen_hier = [s for s in batch if s.kennung in rest]
        # Was die Lage derselben Gruppe zuschreibt, folgt der früheren Entscheidung
        offen_hier = [s for s in offen_hier
                      if not (s.art == "fund" and s.gruppe in lauf.gruppen and lauf.am_platz(s))]
        for s in list(offen_hier):  # Regel 12
            if s.art != "scan" and umfeld.wartet(s):
                lauf.warte(s, lauf.gleiche(s))
                offen_hier.remove(s)
        offen_hier = [s for s in offen_hier if not lauf.im_kasten(s)]
        offen_hier = lauf.reihenfolge(batch, offen_hier)
        for s in offen_hier:
            if s.art == "fund" and s.gruppe in lauf.gruppen and lauf.am_platz(s):
                continue
            lauf.in_der_wohnung(s)

    lauf.wartende_unlesbare(neue)

    for frage in lauf.fragen.values():  # In diesem Lauf entstandene Fragen sind auch offen
        offen.setdefault(frage.kennung, frage.sichtung)
    lauf.offene_pruefen(offen, antworten)
    # Neue und schon offene Fragen in derselben Folge, sonst sähe ein zweiter Lauf anders aus
    fragen = dict(sorted(lauf.fragen.items(), key=lambda f: _folge(f[1].sichtung)))
    return Ergebnis(lauf.zeilen, lauf.zuordnung, fragen, lauf.wartend), lauf.buecher
