"""Jeder KI-Aufruf: gespeicherte Antworten wiederverwenden, sonst fragen, prüfen, festhalten.

Jede Antwort steht in `ki_antworten`, auch eine ungültige. Nur eine gültige gilt. Vor jedem
Aufruf wird der teuerste Fall gegen ein eigenes Tageslimit gerechnet, falls eines gesetzt ist.
"""
import json
import logging
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass

import kolophon_contracts as vertrag

from . import ids
from .konfiguration import Konfiguration
from .modell import Anfrage, Bildmodell, ModellLehntAb, ModellNichtErreichbar
from .tabellen import Tabellen

protokoll = logging.getLogger("kolophon_pipeline")

KOSTENLIMIT = "kostenlimit"
NICHT_ERREICHBAR = "ki_nicht_erreichbar"
UNGUELTIG = "ki_antwort_ungueltig"
# Was frühere Prompt-Versionen noch nannten. Ihre Antworten bleiben gespeichert und gelten weiter
_ENTFALLEN = {"buch_einordnen": ("hinweise",), "seite_lesen": ("widmung_handschriftlich",)}


@dataclass(frozen=True)
class Ergebnis:
    daten: dict  # geprüft, "" ist null
    zeile: dict  # aus ki_antworten


@dataclass(frozen=True)
class Offen:
    grund: str
    endgueltig: bool = False  # kein weiterer Versuch mehr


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
             entfallen: tuple[str, ...] = ()) -> dict | None:
    """Die Antwort, wenn sie zum Schema und zu `pruefung` passt, sonst None.

    `entfallen`: Felder, die das Schema nicht mehr kennt und die überlesen werden.
    """
    try:
        daten = json.loads(inhalt or "", parse_constant=_keine_konstante, parse_float=_ganz)
        # Einzelne Surrogate lassen sich nicht speichern
        json.dumps(daten, ensure_ascii=False).encode()
    except (ValueError, RecursionError):
        return None
    if entfallen and isinstance(daten, dict):
        daten = {n: w for n, w in daten.items() if n not in entfallen}
    if not vertrag.ist_gueltig(f"ki/{aufgabe}", daten):
        return None
    if pruefung is not None and not pruefung(daten):
        return None
    if aufgabe == "buchruecken_finden":
        daten = _gestutzt(daten)
    return _ohne_leere(daten)


class KiDienst:
    def __init__(self, tabellen: Tabellen, modell: Bildmodell | None, konfig: Konfiguration,
                 uhr: Callable, *, neu: bool = False):
        self.tabellen, self.modell, self.konfig, self.uhr, self.neu = tabellen, modell, konfig, uhr, neu
        self._puffer: list[dict] = []
        self._zeilen: dict[tuple[str, str], list[dict]] | None = None
        self._ausgefallen = False
        # Je Aufgabe: Eingaben, die abgelehnt wurden, bevor es eine brauchbare Antwort gab
        self._abgelehnt: dict[str, set[str]] = {}
        # Die Schemaprüfung ist teuer und jede Antwort wird in einem Lauf oft gebraucht
        self._ausgelesen: dict[tuple[str, str], dict | None] = {}

    def _lies(self, aufgabe: str, inhalt: str | None) -> dict | None:
        schluessel = (aufgabe, inhalt or "")
        if schluessel not in self._ausgelesen:
            # Nur Gespeichertes darf mehr nennen; eine neue Antwort prüft `frage` streng
            self._ausgelesen[schluessel] = auslesen(aufgabe, inhalt, entfallen=_ENTFALLEN.get(aufgabe, ()))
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

    def eingaben(self, aufgabe: str, laenge: int) -> dict[str, list[str]]:
        """Die gefragten Eingaben einer Aufgabe, nach ihren ersten `laenge` Zeichen."""
        je: dict[str, list[str]] = {}
        for name, eingabe in sorted(self._je_eingabe()):
            if name == aufgabe:
                je.setdefault(eingabe[:laenge], []).append(eingabe)
        return je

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
        da = self.gespeichert(aufgabe, eingabe)
        # Ein neuer Prompt oder ein neues Modell kostet erst, wenn es mit `neu` verlangt wird
        if da is not None and (not self.neu or self._ist_aktuell(da.zeile)):
            return da
        modell, version = self.konfig.ki["modell"], self.konfig.prompts[aufgabe].version
        while True:
            bisher = [z for z in self._je_eingabe().get((aufgabe, eingabe), ()) if self._ist_aktuell(z)]
            if self.aufgegeben(aufgabe, eingabe):
                return Offen(UNGUELTIG, endgueltig=True)
            if self.modell is None or self._ausgefallen or self._angehalten(aufgabe, eingabe):
                return Offen(NICHT_ERREICHBAR)
            reserve = self.teuerster_aufruf(aufgabe)
            if self.ausgegeben_heute() + reserve > self.konfig.ki["tageslimit_usd"]:
                return Offen(KOSTENLIMIT)
            versuch = max((z["versuch"] for z in bisher), default=0) + 1
            anfrage = Anfrage(
                aufgabe=aufgabe, modell=modell, prompt=self.konfig.prompts[aufgabe].text,
                schema=vertrag.schema(f"ki/{aufgabe}"),
                ausgabe_token_hoechstens=self.konfig.ki["aufgaben"][aufgabe]["ausgabe_token_hoechstens"],
                bild=bild, text=text, nachdenken=self.konfig.prompts[aufgabe].nachdenken,
            )
            zeile = {
                "ki_antwort": ids.kennung("ki", aufgabe, eingabe, modell, version, versuch),
                "aufgabe": aufgabe, "eingabe": eingabe, "aufnahme": aufnahme, "modell": modell,
                "prompt_version": version, "versuch": versuch,
            }
            try:
                antwort = self.modell.frage(anfrage)
            except ModellNichtErreichbar as fehler:
                self._ausgefallen = True
                # Status oder Art des Fehlers, nie Inhalte: 401 und 402 beheben sich nicht von selbst
                protokoll.warning("KI nicht erreichbar, der Rest wartet: %s", fehler)
                self._festhalten(zeile, None, False, kosten=reserve if fehler.abgerechnet else 0.0)
                return Offen(NICHT_ERREICHBAR)
            except ModellLehntAb:
                if not self._je_brauchbar(aufgabe):
                    # Vielleicht passt die Form der Anfrage nicht: kein Foto deswegen aufgeben
                    self._abgelehnt.setdefault(aufgabe, set()).add(eingabe)
                    self._festhalten(zeile, None, False, kosten=0.0)
                    return Offen(NICHT_ERREICHBAR)
                self._festhalten(zeile, "", False, kosten=0.0)
                continue
            if antwort.abgeschnitten:
                protokoll.warning("%s: Antwort an der Grenze von %s Ausgabe-Token abgeschnitten",
                                  aufgabe, anfrage.ausgabe_token_hoechstens)
            gueltig = auslesen(aufgabe, antwort.inhalt, pruefung) is not None
            if antwort.eingabe_token is None or antwort.ausgabe_token is None:
                kosten = reserve
            else:
                kosten = self._kosten(antwort.eingabe_token, antwort.ausgabe_token)
            zeile = self._festhalten(
                zeile, (antwort.inhalt or "").encode("utf-8", "replace").decode(), gueltig, kosten=kosten,
                eingabe_token=antwort.eingabe_token, ausgabe_token=antwort.ausgabe_token,
            )
            if gueltig:
                return Ergebnis(self._lies(aufgabe, antwort.inhalt), zeile)

    def _festhalten(self, zeile: dict, inhalt: str | None, gueltig: bool, *, kosten: float,
                    eingabe_token: int | None = None, ausgabe_token: int | None = None) -> dict:
        zeile = dict(zeile, zeitpunkt=self.uhr(), rohantwort=inhalt, gueltig=gueltig,
                     kosten_usd=kosten, eingabe_token=eingabe_token, ausgabe_token=ausgabe_token)
        self._je_eingabe().setdefault((zeile["aufgabe"], zeile["eingabe"]), []).append(zeile)
        self._puffer.append(zeile)
        return zeile

    def spuelen(self) -> None:
        """Schreibt die neuen Antworten. Die Schritte rufen das auch nach einem Fehler auf."""
        if self._puffer:
            self.tabellen.anhaengen("ki_antworten", self._puffer)
            self._puffer = []
