"""Was alle Kataloge gemeinsam haben: die Anfrage und ein Satz in den Spalten von `ausgaben`."""
import re
import unicodedata
from dataclasses import dataclass, replace
from typing import Protocol

from kolophon_core.isbn import isbn13
from kolophon_core.umschrift import umschrift_deutsch
from kolophon_core.vergleich import lesbar, sprachkuerzel

_KYRILLISCH = re.compile("[\u0400-\u052f]")
_SPRACHE = re.compile(r"[a-z]{2,3}")
_JAHR = re.compile(r"(?<!\d)(1\d{3}|20\d{2}|2100)(?!\d)")

TEXTE = ("titel", "originaltitel", "reihe", "band", "verlag", "auflage")
LISTEN = ("autoren", "uebersetzer", "illustratoren", "themen", "orte")
# Was ein Satz über die Spalten von `ausgaben` hinaus tragen darf: die Bandzählung eines
# mehrbändigen Werks (`band` ist die Nummer in der Reihe, dort gehört sie nicht hinein) und Untertitel
NUR_FUER_DIE_WAHL = ("bandzaehlung", "teiltitel", "untertitel")
# Auch das ist keine Spalte: `ausstattung` trägt unter `einband`, `umfang` und `masse` die Angaben im
# Wortlaut des Katalogs. Die Rückmeldungen leiten daraus ab, woran man eine Ausgabe erkennt.
NICHT_IN_DER_TABELLE = (*NUR_FUER_DIE_WAHL, "ausstattung")


# Was eine Suche nach Titel und Autor einengt. Jeder Katalog nimmt davon, was er kann; kann er nichts
# davon, ist seine Adresse dieselbe wie ohne. Ein weiteres Merkmal ist ein Feld hier und ein Name mehr.
_ENGT_EIN = ("jahr", "verlag")


@dataclass(frozen=True)
class Suche:
    titel: str | None = None
    autor: str | None = None
    isbn: str | None = None
    jahr: int | None = None  # das gelesene Erscheinungsjahr
    verlag: str | None = None  # nur die Wörter, die ihn benennen (`core`, `verlag_suchworte`)
    ueberall: bool = False  # den Verlag in allen Feldern suchen, wo es ein eigenes Verlagsfeld gibt

    @property
    def eingeengt(self) -> bool:
        return any(getattr(self, name) for name in _ENGT_EIN)

    def ohne_einengung(self) -> "Suche":
        return replace(self, **dict.fromkeys(_ENGT_EIN), ueberall=False)


class Katalog(Protocol):
    name: str

    def url(self, suche: Suche, treffer: int) -> str: ...

    def lies(self, antwort: str) -> list[dict]:
        """Sätze aus `satz`. Wirft ValueError bei einer unbrauchbaren Antwort."""

    def weitere(self, antwort: str, hoechstens: int) -> bool:
        """Nennt eine Antwort, die `lies` liest, mehr Treffer, als davon genommen werden?"""


def suchtext(wert: str | None) -> str:
    """Als Wert in einer Abfrage: ohne Anführungs- und Steuerzeichen, begrenzt."""
    ohne = "".join(z for z in wert or "" if z not in '"\\' and unicodedata.category(z)[0] != "C")
    return " ".join(ohne.split())[:200]


def nach_verlag(suche: Suche, verlagsindex: str, alle_felder: str) -> str:
    """Bedingungen für DNB und K10plus, je Wort eine: Als feste Folge fände „Hoffmann Campe“ nichts.

    Ein Kürzel wie „dtv“ wird gleich in allen Feldern gesucht, im Verlagsfeld steht es selten.
    """
    worte = suchtext(suche.verlag).split()
    kuerzel = len(worte) == 1 and len(worte[0]) <= 3
    index = alle_felder if suche.ueberall or kuerzel else verlagsindex
    return "".join(f' and {index}="{wort}"' for wort in worte)


def text(wert: object, hoechstens: int = 500) -> str | None:
    if not isinstance(wert, str):
        return None
    # DNB klammert Artikel mit unsichtbaren Zeichen
    # Einzelne Surrogate lassen sich nicht speichern
    sauber = "".join(z for z in wert if unicodedata.category(z) not in ("Cc", "Cs") or z in "\n\t")
    return lesbar(" ".join(sauber.split())[:hoechstens].strip())


def jahr(wert: object) -> int | None:
    treffer = _JAHR.search(str(wert)) if wert is not None else None
    return int(treffer[1]) if treffer and 1000 <= int(treffer[1]) <= 2100 else None


def sprache(wert: object) -> str | None:
    kurz = sprachkuerzel(wert) if isinstance(wert, str) else ""
    return kurz if _SPRACHE.fullmatch(kurz) and kurz not in ("und", "mul", "zxx") else None


def satz(quelle: str, katalognummer: object, **felder) -> dict:
    """Ein Katalogtreffer, gekürzt und geprüft. Was nicht passt, bleibt leer."""
    ergebnis = {name: text(felder.get(name)) for name in TEXTE}
    for name in LISTEN:
        werte = (text(w) for w in felder.get(name) or ())
        ergebnis[name] = list(dict.fromkeys(w for w in werte if w))[:100]
    ergebnis["erscheinungsjahr"] = jahr(felder.get("erscheinungsjahr"))
    ergebnis["druckjahr"] = jahr(felder.get("druckjahr"))
    ergebnis["isbn"] = next(filter(None, (isbn13(str(i)) for i in felder.get("isbns") or ())), None)
    ergebnis["sprache"] = sprache(felder.get("sprache"))
    ergebnis["originalsprache"] = sprache(felder.get("originalsprache"))
    kyrillisch = ergebnis["titel"] and _KYRILLISCH.search(ergebnis["titel"])
    ergebnis["originalschreibweise"] = ergebnis["titel"] if kyrillisch else None
    ergebnis["umschrift"] = umschrift_deutsch(ergebnis["titel"])[:500] if kyrillisch else None
    ergebnis["reihe_baende"] = None
    ergebnis["quelle"] = quelle
    ergebnis["katalognummer"] = text(str(katalognummer)) if katalognummer else None
    return ergebnis


def xml(antwort: str):
    """Ohne Dokumenttyp: Eigene Entitäten aus dem Netz werden nicht aufgelöst."""
    from xml.etree import ElementTree

    if "<!DOCTYPE" in antwort or "<!ENTITY" in antwort:
        raise ValueError("Dokumenttyp in der Antwort")
    try:
        return ElementTree.fromstring(antwort)
    except ElementTree.ParseError:
        raise ValueError("kein XML") from None


def ausstattung(**stellen) -> dict:
    """Zum Anhängen an einen Satz: die Angaben je Art, ohne leere; ohne jede Angabe nichts."""
    da = {name: [t for w in werte if (t := text(w))][:20] for name, werte in stellen.items()}
    da = {name: werte for name, werte in da.items() if werte}
    return {"ausstattung": da} if da else {}


def weitere_sru(antwort: str, treffer: str, hoechstens: int) -> bool:
    """`treffer`: das Element je Satz, wie `lies` es zählt."""
    try:
        wurzel = xml(antwort)
    except ValueError:
        return False
    anzahl = (wurzel.findtext("{http://www.loc.gov/zing/srw/}numberOfRecords") or "").strip()
    genommen = min(sum(1 for _ in wurzel.iter(treffer)), hoechstens)
    # Länger ist Unsinn, und sehr lange Ziffernfolgen wandelt Python nicht um
    return anzahl.isdecimal() and len(anzahl) <= 15 and int(anzahl) > genommen
