"""Jeder KI-Aufruf: gespeicherte Antworten wiederverwenden, sonst fragen, prüfen, festhalten.

Jede Antwort steht in `ki_antworten`, auch eine ungültige. Nur eine gültige gilt. Vor jedem
Aufruf wird der teuerste Fall gegen ein eigenes Tageslimit gerechnet, falls eines gesetzt ist.

Einige Aufrufe laufen gleichzeitig, jeder in einem eigenen Thread. Nur das Warten auf das Modell
geschieht dort; geprüft, gezählt und gespeichert wird im Thread des Laufs, in fester Reihenfolge.
Braucht eine Antwort lange, warten die fertigen hinter ihr. Die nächsten Fragen rücken trotzdem nach,
so viele, wie vorbereitet sind (`VORLAUF_JE_AUFRUF`).
"""
import json
import logging
import threading
from collections import Counter, deque
from collections.abc import Callable, Iterator, Mapping
from concurrent.futures import FIRST_COMPLETED, Future, wait
from dataclasses import dataclass

import kolophon_contracts as vertrag

from . import ids
from .konfiguration import Konfiguration
from .mitschrift import Mitschrift
from .modell import Anfrage, Bildmodell, ModellLehntAb, ModellNichtErreichbar
from .tabellen import Tabellen

protokoll = logging.getLogger("kolophon_pipeline")

KOSTENLIMIT = "kostenlimit"
NICHT_ERREICHBAR = "ki_nicht_erreichbar"
UNGUELTIG = "ki_antwort_ungueltig"
# So viele Fragen je gleichzeitigem Aufruf sind vorbereitet, damit hinter einer langsamen Antwort
# genug zu tun bleibt. Mehr hielte nur Bilder im Speicher
VORLAUF_JE_AUFRUF = 4
SPUELEN_AB = 10  # so viele neue Antworten, dann werden sie geschrieben
# Was frühere Prompt-Versionen noch nannten: ganze Felder (None) oder einzelne Werte einer Liste.
# Ihre Antworten bleiben gespeichert und gelten weiter, das Genannte wird überlesen
_ENTFALLEN = {
    "buch_einordnen": {"hinweise": None, "merkmale": ("sammlung", "erstausgabe_moeglich")},
    "seite_lesen": {"widmung_handschriftlich": None},
}


@dataclass(frozen=True)
class Ergebnis:
    daten: dict  # geprüft, "" ist null
    zeile: dict  # aus ki_antworten


@dataclass(frozen=True)
class Offen:
    grund: str
    endgueltig: bool = False  # kein weiterer Versuch mehr


@dataclass(frozen=True)
class Frage:
    aufgabe: str
    eingabe: str
    aufnahme: str | None
    bild: bytes | None = None
    text: str | None = None
    pruefung: Callable[[dict], bool] | None = None
    exemplar: str | None = None  # nur zum Mitschreiben

    @property
    def schluessel(self) -> tuple[str, str]:
        return self.aufgabe, self.eingabe


@dataclass(frozen=True)
class _Aufruf:
    """Ein Aufruf, der hinausgegangen und noch nicht festgehalten ist."""

    frage: Frage
    zeile: dict  # für ki_antworten, noch ohne die Antwort
    antwort: Future
    mitgeschrieben: dict | None = None  # für ki_aufrufe, noch ohne die Gedanken

    @property
    def ausgefallen(self) -> bool:
        return self.antwort.done() and isinstance(self.antwort.exception(), ModellNichtErreichbar)


def _ohne_leere(wert):
    if isinstance(wert, dict):
        return {k: _ohne_leere(v) for k, v in wert.items()}
    if isinstance(wert, list):
        return [_ohne_leere(v) for v in wert]
    return None if isinstance(wert, str) and not wert.strip() else wert


def _keine_konstante(name: str):
    raise ValueError("NaN und Infinity sind kein JSON")


def _ganz(text: str):
    """1.0 gilt laut Schema als ganze Zahl; hier wird es auch eine."""
    zahl = float(text)
    return int(zahl) if zahl.is_integer() and abs(zahl) < 2**53 else zahl


def _gestutzt(daten: dict) -> dict:
    """Ragt ein Rahmen über den Bildrand, endet er dort. Wie weit er darf, sagt die Prüfung."""
    for fund in daten["buchruecken"]:
        r = fund["rahmen"]
        for anfang, laenge in (("x", "breite"), ("y", "hoehe")):
            if r[anfang] + r[laenge] > 1 + 1e-9:
                r[laenge] = 1 - r[anfang]
    return daten


def auslesen(aufgabe: str, inhalt: str | None, pruefung: Callable[[dict], bool] | None = None,
             entfallen: Mapping | None = None) -> dict | None:
    """Die Antwort, wenn sie zum Schema und zu `pruefung` passt, sonst None.

    `entfallen`: was das Schema nicht mehr kennt und überlesen wird, wie `_ENTFALLEN`.
    """
    try:
        daten = json.loads(inhalt or "", parse_constant=_keine_konstante, parse_float=_ganz)
        # Einzelne Surrogate lassen sich nicht speichern
        json.dumps(daten, ensure_ascii=False).encode()
    except (ValueError, RecursionError):
        return None
    if isinstance(daten, dict):
        for feld, werte in (entfallen or {}).items():
            if werte is None:
                daten.pop(feld, None)
            elif isinstance(daten.get(feld), list):
                daten[feld] = [w for w in daten[feld] if w not in werte]
    if not vertrag.ist_gueltig(f"ki/{aufgabe}", daten):
        return None
    if pruefung is not None and not pruefung(daten):
        return None
    if aufgabe == "buchruecken_finden":
        daten = _gestutzt(daten)
    return _ohne_leere(daten)


class KiDienst:
    def __init__(self, tabellen: Tabellen, modell: Bildmodell | None, konfig: Konfiguration,
                 uhr: Callable, *, neu: bool = False, mitschrift: Mitschrift | None = None):
        self.tabellen, self.modell, self.konfig, self.uhr, self.neu = tabellen, modell, konfig, uhr, neu
        self._mitschrift = mitschrift
        self._puffer: list[dict] = []
        self._zeilen: dict[tuple[str, str], list[dict]] | None = None
        self._ausgefallen = False
        self._laufend: dict[tuple[str, str], _Aufruf] = {}
        # Je Aufgabe: Eingaben, die abgelehnt wurden, bevor es eine brauchbare Antwort gab
        self._abgelehnt: dict[str, set[str]] = {}
        # Die Schemaprüfung ist teuer und jede Antwort wird in einem Lauf oft gebraucht
        self._ausgelesen: dict[tuple[str, str], dict | None] = {}

    def _lies(self, aufgabe: str, inhalt: str | None) -> dict | None:
        schluessel = (aufgabe, inhalt or "")
        if schluessel not in self._ausgelesen:
            # Nur Gespeichertes darf mehr nennen; eine neue Antwort prüft `frage` streng
            self._ausgelesen[schluessel] = auslesen(aufgabe, inhalt, entfallen=_ENTFALLEN.get(aufgabe))
        return self._ausgelesen[schluessel]

    # --- Gespeichertes ---

    def _je_eingabe(self) -> dict[tuple[str, str], list[dict]]:
        if self._zeilen is None:
            self._zeilen = {}
            for z in self.tabellen.lesen("ki_antworten"):
                self._zeilen.setdefault((z["aufgabe"], z["eingabe"]), []).append(z)
        return self._zeilen

    def _ist_aktuell(self, z: dict) -> bool:
        return (z["modell"] == self.konfig.ki["modell"]
                and z["prompt_version"] == self.konfig.prompts[z["aufgabe"]].version)

    def alle(self, aufgabe: str, eingabe: str) -> list[Ergebnis]:
        """Alle gültigen Antworten zu einer Eingabe, die älteste zuerst."""
        zeilen = sorted(self._je_eingabe().get((aufgabe, eingabe), ()),
                        key=lambda z: (z["zeitpunkt"], z["versuch"], z["ki_antwort"]))
        ergebnisse = []
        for z in zeilen:
            if z["gueltig"] and (daten := self._lies(aufgabe, z["rohantwort"])) is not None:
                ergebnisse.append(Ergebnis(daten, z))
        return ergebnisse

    def gespeichert(self, aufgabe: str, eingabe: str) -> Ergebnis | None:
        """Die jüngste Antwort mit aktuellem Modell und Prompt, sonst die jüngste überhaupt."""
        alle = self.alle(aufgabe, eingabe)
        aktuell = [e for e in alle if self._ist_aktuell(e.zeile)]
        return (aktuell or alle or [None])[-1]

    def aufgegeben(self, aufgabe: str, eingabe: str) -> bool:
        """So viele Antworten passten nicht, dass nicht mehr gefragt wird."""
        unbrauchbar = sum(
            1 for z in self._je_eingabe().get((aufgabe, eingabe), ())
            # Ein Ausfall zählt nicht, nur eine Antwort, die nicht passt
            if self._ist_aktuell(z) and not z["gueltig"] and z["rohantwort"] is not None
        )
        return unbrauchbar >= self.konfig.ki["ungueltige_antworten_hoechstens"]

    def einmal_aufgegeben(self, aufgabe: str, eingabe: str) -> bool:
        """Wie `aufgegeben`, mit irgendeinem Modell und Prompt."""
        unbrauchbar = Counter(
            (z["modell"], z["prompt_version"])
            for z in self._je_eingabe().get((aufgabe, eingabe), ())
            if not z["gueltig"] and z["rohantwort"] is not None
        )
        return any(n >= self.konfig.ki["ungueltige_antworten_hoechstens"] for n in unbrauchbar.values())

    def _je_brauchbar(self, aufgabe: str) -> bool:
        """Ob es mit diesem Modell und Prompt schon eine gültige Antwort zur Aufgabe gab."""
        return any(
            z["gueltig"] and self._ist_aktuell(z)
            for (name, _), zeilen in self._je_eingabe().items() if name == aufgabe for z in zeilen
        )

    def _angehalten(self, aufgabe: str, eingabe: str) -> bool:
        """Solange nichts Brauchbares kam: je Eingabe ein Versuch, nach zwei abgelehnten keiner mehr."""
        abgelehnt = self._abgelehnt.get(aufgabe)
        if not abgelehnt or self._je_brauchbar(aufgabe):
            return False
        return eingabe in abgelehnt or len(abgelehnt) >= self.konfig.ki["abgelehnte_eingaben_bis_halt"]

    def blieb_ohne_antwort(self, aufgabe: str, eingabe: str) -> bool:
        """Der jüngste Versuch mit diesem Modell und Prompt endete abgelehnt oder mit einem Ausfall.

        Solche Eingaben stellen die Schritte hinten an: Sonst hielten zwei dauerhaft abgelehnte
        vorne in der Reihe in jedem Lauf alle anderen auf.
        """
        zeilen = [z for z in self._je_eingabe().get((aufgabe, eingabe), ()) if self._ist_aktuell(z)]
        if not zeilen:
            return False
        letzte = max(zeilen, key=lambda z: (z["versuch"], z["zeitpunkt"]))
        return not letzte["gueltig"] and letzte["rohantwort"] is None

    def versuche(self, aufgabe: str, eingabe: str) -> int:
        return max((z["versuch"] for z in self._je_eingabe().get((aufgabe, eingabe), ())), default=0)

    # --- Fragen ---

    def ausgegeben_heute(self) -> float:
        heute = self.uhr().date()
        return sum(
            z["kosten_usd"] or 0.0
            for zeilen in self._je_eingabe().values() for z in zeilen
            if z["zeitpunkt"].date() == heute
        )

    def _kosten(self, eingabe_token: int, ausgabe_token: int) -> float:
        return (eingabe_token * self.konfig.ki["preis_eingabe_usd_je_million"]
                + ausgabe_token * self.konfig.ki["preis_ausgabe_usd_je_million"]) / 1_000_000

    def teuerster_aufruf(self, aufgabe: str) -> float:
        grenzen = self.konfig.ki["aufgaben"][aufgabe]
        return self._kosten(grenzen["eingabe_token_hoechstens"], grenzen["ausgabe_token_hoechstens"])

    def frage(self, aufgabe: str, eingabe: str, aufnahme: str | None, *, bild: bytes | None = None,
              text: str | None = None, pruefung=None) -> Ergebnis | Offen:
        """Eine einzelne Frage; viele auf einmal stellt `der_reihe_nach`."""
        return self._beantworte(Frage(aufgabe, eingabe, aufnahme, bild, text, pruefung))

    def der_reihe_nach(self, reihe: deque, frage_zu: Callable) -> Iterator[tuple]:
        """Zu jedem Ding aus `reihe` `(ding, antwort)`, in dieser Reihenfolge.

        `frage_zu(ding)` nennt die `Frage` oder None, dann ist auch die Antwort None. Während die
        vorderste Antwort aussteht, laufen die nächsten Aufrufe schon, und für jeden fertigen
        beginnt der nächste. Ausgewertet und festgehalten wird trotzdem einer nach dem anderen.
        Wer die Antworten abholt, darf vorne in `reihe` etwas nachlegen. Es kommt nach allem dran,
        was schon vorbereitet ist; wie viel das ist, hängt nicht vom Tempo des Modells ab.
        """
        gleichzeitig = self.konfig.ki["gleichzeitige_aufrufe"]
        vorlauf = gleichzeitig * VORLAUF_JE_AUFRUF if gleichzeitig > 1 else 1
        vorbereitet: deque[tuple] = deque()
        fragen = 0  # so viele davon haben eine Frage, nur die zählen zum Vorlauf
        zu_beginnen: deque[Frage] = deque()
        while True:
            while reihe and fragen < vorlauf:
                ding = reihe.popleft()
                vorbereitet.append((ding, frage := frage_zu(ding)))
                if frage is not None:
                    fragen += 1
                    zu_beginnen.append(frage)
                self._nachruecken(zu_beginnen)
            self._nachruecken(zu_beginnen)
            if not vorbereitet:
                return
            ding, frage = vorbereitet.popleft()
            if frage is None:
                yield ding, None
                continue
            fragen -= 1
            if zu_beginnen and zu_beginnen[0] is frage:
                zu_beginnen.popleft()
            yield ding, self._beantworte(frage, zu_beginnen)

    def erledigt(self, aufgabe: str, eingabe: str) -> Ergebnis | None:
        """Die gespeicherte Antwort, wenn sie genügt und niemand mehr gefragt werden muss."""
        da = self.gespeichert(aufgabe, eingabe)
        # Ein neuer Prompt oder ein neues Modell kostet erst, wenn es mit `neu` verlangt wird
        return da if da is not None and (not self.neu or self._ist_aktuell(da.zeile)) else None

    def _beantworte(self, f: Frage, zu_beginnen: deque[Frage] | None = None) -> Ergebnis | Offen:
        """`zu_beginnen`: was nachrückt, sobald beim Warten ein Platz frei wird."""
        while True:
            if f.schluessel not in self._laufend:
                if (da := self.erledigt(f.aufgabe, f.eingabe)) is not None:
                    return da
                # Den Platz einer unbrauchbaren Antwort hat vielleicht schon eine andere Frage
                while len(offen := self._ausstehend()) >= self.konfig.ki["gleichzeitige_aufrufe"]:
                    wait(offen, return_when=FIRST_COMPLETED)
                if (hindernis := self._hindernis(f, warten=True)) is not None:
                    return hindernis
                self._beginne(f)
            antwort = self._laufend[f.schluessel].antwort
            while not antwort.done():
                # Wird einer erst nach dem Nachrücken fertig, kehrt `wait` sofort zurück, und sein Platz füllt sich
                fertig = {a.antwort for a in self._laufend.values() if a.antwort.done()}
                self._nachruecken(zu_beginnen)
                wait({antwort} | {a.antwort for a in self._laufend.values()} - fertig,
                     return_when=FIRST_COMPLETED)
            if (ergebnis := self._abholen(f.schluessel)) is not None:
                return ergebnis

    def _ausstehend(self) -> list[Future]:
        """Die Aufrufe, auf deren Antwort noch zu warten ist. Nur sie belegen einen Platz."""
        return [a.antwort for a in self._laufend.values() if not a.antwort.done()]

    def _nachruecken(self, zu_beginnen: deque[Frage] | None) -> None:
        """Beginnt der Reihe nach, bis alle Plätze belegt sind."""
        while zu_beginnen and self._vorab(zu_beginnen[0]):
            zu_beginnen.popleft()

    def _vorab(self, f: Frage) -> bool:
        """Beginnt den Aufruf, bevor er an der Reihe ist. False: Das geht gerade nicht."""
        if (f.schluessel in self._laufend
                or self.erledigt(f.aufgabe, f.eingabe) is not None
                or self.aufgegeben(f.aufgabe, f.eingabe)):
            return True  # Es gibt nichts zu beginnen
        if (len(self._ausstehend()) >= self.konfig.ki["gleichzeitige_aufrufe"]
                # Passt die Form der Anfrage nicht, soll das ein Aufruf zeigen, nicht mehrere
                or not self._je_brauchbar(f.aufgabe)
                or self._hindernis(f, warten=False) is not None):
            return False
        self._beginne(f)
        return True

    def _hindernis(self, f: Frage, *, warten: bool) -> Offen | None:
        """Warum diese Frage jetzt nicht hinausgeht. `warten`: bis klar ist, was die laufenden kosten."""
        if self.aufgegeben(f.aufgabe, f.eingabe):
            return Offen(UNGUELTIG, endgueltig=True)
        while True:
            if (self.modell is None or self._ausgefallen or self._angehalten(f.aufgabe, f.eingabe)
                    or any(a.ausgefallen for a in self._laufend.values())):
                return Offen(NICHT_ERREICHBAR)
            laufende = sum(self._kosten_von(a) for a in self._laufend.values())
            if (self.ausgegeben_heute() + laufende + self.teuerster_aufruf(f.aufgabe)
                    <= self.konfig.ki["tageslimit_usd"]):
                return None
            # Meist kosten die laufenden weniger als ihre Reserve
            if not (warten and (ausstehend := self._ausstehend())):
                return Offen(KOSTENLIMIT)
            wait(ausstehend, return_when=FIRST_COMPLETED)

    def _kosten_von(self, aufruf: _Aufruf) -> float:
        """Was ein Aufruf gekostet hat; die Reserve, solange er läuft oder es niemand weiß."""
        reserve = self.teuerster_aufruf(aufruf.frage.aufgabe)
        if not aufruf.antwort.done():
            return reserve
        if (fehler := aufruf.antwort.exception()) is not None:
            return reserve if getattr(fehler, "abgerechnet", False) else 0.0
        antwort = aufruf.antwort.result()
        if antwort.eingabe_token is None or antwort.ausgabe_token is None:
            return reserve
        return self._kosten(antwort.eingabe_token, antwort.ausgabe_token)

    def _beginne(self, f: Frage) -> None:
        """Nur der Aufruf selbst läuft nebenher, alles andere bleibt in diesem Thread."""
        aufgabe, modell, prompt = f.aufgabe, self.konfig.ki["modell"], self.konfig.prompts[f.aufgabe]
        bisher = [z for z in self._je_eingabe().get(f.schluessel, ()) if self._ist_aktuell(z)]
        versuch = max((z["versuch"] for z in bisher), default=0) + 1
        anfrage = Anfrage(
            aufgabe=aufgabe, modell=modell, prompt=prompt.text, schema=vertrag.schema(f"ki/{aufgabe}"),
            ausgabe_token_hoechstens=self.konfig.ki["aufgaben"][aufgabe]["ausgabe_token_hoechstens"],
            bild=f.bild, text=f.text, nachdenken=prompt.nachdenken,
        )
        zeile = {
            "ki_antwort": ids.kennung("ki", aufgabe, f.eingabe, modell, prompt.version, versuch),
            "aufgabe": aufgabe, "eingabe": f.eingabe, "aufnahme": f.aufnahme, "modell": modell,
            "prompt_version": prompt.version, "versuch": versuch,
        }
        mitgeschrieben = self._mitschrift.gefragt(zeile, anfrage, f.exemplar) if self._mitschrift else None
        antwort: Future = Future()

        def aufrufen():
            try:
                antwort.set_result(self.modell.frage(anfrage))
            except BaseException as fehler:  # `_abholen` wirft ihn im Thread des Laufs
                antwort.set_exception(fehler)

        # daemon: Nach Strg+C wartet das Programm nicht auf offene Aufrufe
        threading.Thread(target=aufrufen, name=f"ki-{aufgabe}", daemon=True).start()
        # Erst jetzt: Auf einen Thread, der nicht startet, wartete der Lauf sonst für immer
        self._laufend[f.schluessel] = _Aufruf(f, zeile, antwort, mitgeschrieben)

    def _abholen(self, schluessel: tuple[str, str]) -> Ergebnis | Offen | None:
        """Wartet auf den Aufruf und hält ihn fest. None: unbrauchbar, vielleicht noch einmal fragen."""
        aufruf = self._laufend[schluessel]
        wait([aufruf.antwort])
        del self._laufend[schluessel]
        f, kosten = aufruf.frage, self._kosten_von(aufruf)
        try:
            antwort = aufruf.antwort.result()
        except ModellNichtErreichbar as fehler:
            if not self._ausgefallen:
                # Status oder Art des Fehlers, nie Inhalte: 401 und 402 beheben sich nicht von selbst
                protokoll.warning("KI nicht erreichbar, der Rest wartet: %s", fehler)
            self._ausgefallen = True
            self._festhalten(aufruf, None, False, kosten=kosten)
            return Offen(NICHT_ERREICHBAR)
        except ModellLehntAb:
            if not self._je_brauchbar(f.aufgabe):
                # Vielleicht passt die Form der Anfrage nicht: kein Foto deswegen aufgeben
                self._abgelehnt.setdefault(f.aufgabe, set()).add(f.eingabe)
                self._festhalten(aufruf, None, False, kosten=0.0)
                return Offen(NICHT_ERREICHBAR)
            self._festhalten(aufruf, "", False, kosten=0.0)
            return None
        if antwort.abgeschnitten:
            protokoll.warning("%s: Antwort an der Grenze von %s Ausgabe-Token abgeschnitten", f.aufgabe,
                              self.konfig.ki["aufgaben"][f.aufgabe]["ausgabe_token_hoechstens"])
        gueltig = auslesen(f.aufgabe, antwort.inhalt, f.pruefung) is not None
        zeile = self._festhalten(
            aufruf, (antwort.inhalt or "").encode("utf-8", "replace").decode(), gueltig,
            kosten=kosten, eingabe_token=antwort.eingabe_token, ausgabe_token=antwort.ausgabe_token,
            gedanken=antwort.gedanken,
        )
        return Ergebnis(self._lies(f.aufgabe, antwort.inhalt), zeile) if gueltig else None

    def beenden(self, *, warten: bool) -> None:
        """Hält nach einem Abbruch fest, was schon unterwegs war: Es ist bezahlt.

        Ohne `warten` nur, was schon da ist.
        """
        try:
            for schluessel, aufruf in list(self._laufend.items()):
                if not (warten or aufruf.antwort.done()):
                    continue
                try:
                    self._abholen(schluessel)
                except Exception as fehler:  # Der Lauf endet schon mit einem Fehler
                    protokoll.warning("Aufruf %s ohne Ergebnis: %s", aufruf.frage.aufgabe,
                                      type(fehler).__name__)
        finally:
            self.spuelen(alles=True)

    def _festhalten(self, aufruf: _Aufruf, inhalt: str | None, gueltig: bool, *, kosten: float,
                    eingabe_token: int | None = None, ausgabe_token: int | None = None,
                    gedanken: str | None = None) -> dict:
        zeile = dict(aufruf.zeile, zeitpunkt=self.uhr(), rohantwort=inhalt, gueltig=gueltig,
                     kosten_usd=kosten, eingabe_token=eingabe_token, ausgabe_token=ausgabe_token)
        self._je_eingabe().setdefault((zeile["aufgabe"], zeile["eingabe"]), []).append(zeile)
        self._puffer.append(zeile)
        if aufruf.mitgeschrieben:
            self._mitschrift.beendet(aufruf.mitgeschrieben, gedanken)
        if len(self._puffer) >= SPUELEN_AB:
            self.spuelen()
        return zeile

    def spuelen(self, *, alles: bool = False) -> None:
        """Schreibt die neuen Antworten, die Mitschrift erst gebündelt oder mit `alles`.

        Die Schritte rufen das auch nach einem Fehler auf.
        """
        if self._puffer:
            self.tabellen.anhaengen("ki_antworten", self._puffer)
            self._puffer = []
        # Erst danach: Eine bezahlte Antwort geht vor
        if self._mitschrift:
            self._mitschrift.spuelen(alles=alles)
