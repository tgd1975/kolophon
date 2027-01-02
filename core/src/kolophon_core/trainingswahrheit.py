"""Welche Antwort für ein Beispiel richtig ist und worauf das beruht (docs/konzept.md, „Lernen aus den
Zwillingen“). Was nur die KI behauptet, gilt nie.
"""
import hashlib
import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from .suchfassungen import derselbe_titel, nachname, titelform
from .vergleich import vergleichsform

# Keine Kataloge: am Buch gelesen oder von Hand eingegeben
_KEIN_KATALOG = ("lesung", "hand")
# So lang ist ein Wert mindestens, wenn er gekürzt in der Auswahl stehen kann (config/ki.toml)
_GEKUERZT_AB = 40


@dataclass(frozen=True)
class Wahrheit:
    titel: str
    autoren: tuple[str, ...]
    herkunft: str  # mensch, scan oder katalog
    ausgabe: Mapping | None  # die Ausgabe, wenn auch sie feststeht

    @property
    def werk(self) -> str:
        """Gleich für alle Exemplare und Ausgaben eines Werks, soweit Titel und Autor gleich lauten."""
        name = vergleichsform(nachname(self.autoren[0]) or "") if self.autoren else ""
        return f"{titelform(self.titel)}|{name}"


def _juengste(korrekturen: Iterable[Mapping], feld: str):
    zeilen = [z for z in korrekturen if z["feld"] == feld]
    if not zeilen:
        return None
    wert = max(zeilen, key=lambda z: (z["zeitpunkt"], z["ereignis"]))["wert"]
    return None if wert is None else json.loads(wert)


def _meint(lesung: Mapping, titel: str | None, autoren: Iterable[str]) -> bool:
    namen = lesung.get("autoren")
    autor = "; ".join(namen) if namen else lesung.get("autor")
    return derselbe_titel(lesung.get("titel"), autor, titel, autoren)


def wahrheit(exemplar: Mapping, ausgabe: Mapping | None, korrekturen: Iterable[Mapping],
             lesungen: Iterable[Mapping]) -> Wahrheit | None:
    """`ausgabe`: die Zeile, die für das Exemplar gilt; `lesungen`: brauchbare Antworten zu seinen Bildern."""
    if not ausgabe or not titelform(ausgabe["titel"]):
        return None
    korrekturen = list(korrekturen)
    titel, autoren = ausgabe["titel"], tuple(ausgabe["autoren"])
    bestaetigt = _juengste(korrekturen, "ausgabe")
    vom_katalog = ausgabe["quelle"] not in _KEIN_KATALOG
    if bestaetigt or _juengste(korrekturen, "titel"):
        # Nach einer Berichtigung steht die Ausgabe nicht mehr fest, auch wenn der Titel stimmt
        fest = ausgabe if bestaetigt == ausgabe["ausgabe"] else None
        return Wahrheit(titel, autoren, "mensch", fest)
    isbn = exemplar["isbn_gescannt"]
    if isbn and isbn == ausgabe["isbn"] and vom_katalog:
        return Wahrheit(titel, autoren, "scan", ausgabe)
    # Lesung und Katalog wissen nichts voneinander: Nennen beide Titel und Autor, ist es dieses Werk
    if exemplar["erkennung"] == "sicher" and vom_katalog and any(
            (x.get("autor") or x.get("autoren")) and _meint(x, titel, autoren) for x in lesungen):
        return Wahrheit(titel, autoren, "katalog", None)
    return None


def stimmt(lesung: Mapping, w: Wahrheit) -> bool:
    """Nennt die Lesung dieses Werk? Ein fehlender Untertitel ist kein Fehler: Er steht oft nicht da."""
    return _meint(lesung, w.titel, w.autoren)


def _gleich(eintrag, wert) -> bool:
    if isinstance(eintrag, list):
        return len(eintrag) <= len(wert or ()) and all(map(_gleich, eintrag, wert or ()))
    gekuerzt = isinstance(eintrag, str) and isinstance(wert, str) and len(eintrag) >= _GEKUERZT_AB
    return wert.startswith(eintrag) if gekuerzt else eintrag == wert


def _selbes_werk(titel: str | None, w: Wahrheit) -> bool:
    kurz, ganz = titelform(titel), titelform(w.titel)
    return ganz.startswith(kurz) if len(titel or "") >= _GEKUERZT_AB else kurz == ganz


def platz(text: str, w: Wahrheit) -> tuple[bool, int | None]:
    """Ob feststeht, welcher Platz der Auswahl richtig ist, und welcher; None: keine davon."""
    try:
        liste = json.loads(text)["ausgaben"]
    except (ValueError, KeyError, TypeError):
        return False, None
    if w.ausgabe is None:
        return False, None
    isbn = w.ausgabe["isbn"]
    if isbn and len(mit := [i for i, z in enumerate(liste) if z.get("isbn") == isbn]) == 1:
        return True, mit[0]
    felder = ("titel", "autoren", "verlag", "auflage", "erscheinungsjahr", "isbn")
    genau = [i for i, z in enumerate(liste) if all(_gleich(z.get(f), w.ausgabe[f]) for f in felder)]
    if len(genau) == 1:
        return True, genau[0]
    # Steht dasselbe Werk in der Liste, ist nicht sicher, ob eine andere Zeile dieselbe Ausgabe meint
    if genau or any(_selbes_werk(z.get("titel"), w) for z in liste):
        return False, None
    return True, None


def im_pruefteil(schluessel: str, anteil: float) -> bool:
    """Fest und ohne Liste: Derselbe Schlüssel kommt immer auf dieselbe Seite."""
    zahl = int.from_bytes(hashlib.sha256(f"pruefteil:{schluessel}".encode()).digest()[:8])
    return zahl < anteil * 2**64
