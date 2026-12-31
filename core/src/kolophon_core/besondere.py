"""Hinweise auf besondere Bücher (Entscheidung 0013). Ein Geldwert kommt nie vor."""
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from enum import StrEnum

from .buch import Buch
from .schwellen import Schwellen
from .vergleich import suchformen, vergleichsform


class Art(StrEnum):
    PERSOENLICH = "persoenlich"
    BIBLIOPHIL = "bibliophil"
    HISTORISCH = "historisch"
    REGIONAL = "regional_thematisch"
    SELTEN = "selten"
    ZUSAMMENHANG = "zusammenhang"
    GELD = "geld"


_ZAHL = r"\d(?:[\d.,']*\d)?(?:\s*(?:[-–]|bis)\s*\d(?:[\d.,']*\d)?)?(?:,[-–])?"
_WAEHRUNG = r"(?:€|\$|£|₽|(?:EUR|USD|CHF|GBP|RUB|Euro|Dollar|Franken|Schilling|Mark)(?![^\W\d_]))"
_GELDWERT = re.compile(
    rf"{_WAEHRUNG}\s*{_ZAHL}|{_ZAHL}\s*{_WAEHRUNG}", re.IGNORECASE
)


@dataclass(frozen=True)
class Hinweis:
    """Grund und Beleg sind Pflicht; eine Punktzahl allein reicht nicht.

    Geldbeträge werden gestrichen, auch aus Vorschlägen der KI. Der Hinweis selbst bleibt,
    damit das Buch gesperrt ist.
    """

    art: Art
    grund: str
    beleg: str
    sicherheit: float

    def __post_init__(self):
        object.__setattr__(self, "art", Art(self.art))
        for feld in ("grund", "beleg"):
            text = _GELDWERT.sub("[Betrag entfernt]", getattr(self, feld)).strip()
            if not text:
                raise ValueError(f"Hinweis ohne {feld}")
            object.__setattr__(self, feld, text)
        if not 0 <= self.sicherheit <= 1:
            raise ValueError("sicherheit muss zwischen 0 und 1 liegen")


# Liste in der Konfiguration: Art, Grund und die Felder des Buchs, die durchsucht werden
_LISTEN = {
    "themen": (Art.REGIONAL, "Eigenes Thema", ("titel", "themen")),
    "orte": (Art.REGIONAL, "Eigener Ort", ("titel", "themen", "orte")),
    "namen": (Art.REGIONAL, "Eigener Name", ("titel", "themen", "autoren")),
    "autoren": (Art.REGIONAL, "Gesuchter Autor", ("autoren",)),
    "illustratoren": (Art.BIBLIOPHIL, "Bekannter Illustrator", ("illustratoren",)),
    "verlage": (Art.HISTORISCH, "Gesuchter Verlag", ("verlag",)),
}


@dataclass(frozen=True)
class Merkmalregel:
    art: Art
    merkmale: tuple[str, ...]
    grund: str
    sicherheit: float


@dataclass(frozen=True)
class BesondereRegeln:
    merkmale: Mapping[str, str]  # Bezeichnungen für den Beleg
    merkmalregeln: tuple[Merkmalregel, ...]
    jahr_vor: str  # Name einer Schwelle
    sicherheit_alter: float
    hoechstens_treffer: str  # Name einer Schwelle
    sicherheit_selten: float
    sicherheit_reihe: float
    listen: Mapping[str, tuple[str, ...]]


def besondere_regeln_lesen(daten: Mapping, eigene: Mapping | None = None) -> BesondereRegeln:
    """`daten` aus config/besondere.toml, `eigene` aus der Datei unter data/, falls vorhanden."""
    listen: dict[str, tuple[str, ...]] = {name: () for name in _LISTEN}
    for quelle in (daten, eigene or {}):
        for name, werte in quelle.get("listen", {}).items():
            if name not in _LISTEN:
                raise ValueError(f"unbekannte Liste: {name}")
            listen[name] = tuple(dict.fromkeys(listen[name] + tuple(werte)))
    return BesondereRegeln(
        merkmale=dict(daten["merkmale"]),
        merkmalregeln=tuple(
            Merkmalregel(Art(r["art"]), tuple(r["merkmale"]), r["grund"], r["sicherheit"])
            for r in daten["merkmalregel"]
        ),
        jahr_vor=daten["alter"]["jahr_vor"],
        sicherheit_alter=daten["alter"]["sicherheit"],
        hoechstens_treffer=daten["selten"]["hoechstens_treffer"],
        sicherheit_selten=daten["selten"]["sicherheit"],
        sicherheit_reihe=daten["reihe"]["sicherheit"],
        listen=listen,
    )


def besondere_hinweise(
    buch: Buch, regeln: BesondereRegeln, schwellen: Schwellen
) -> tuple[Hinweis, ...]:
    """Hinweise zu einem Buch. Reihen brauchen den ganzen Bestand: `reihen_hinweise`."""
    hinweise = []
    for regel in regeln.merkmalregeln:
        if treffer := [regeln.merkmale.get(m, m) for m in regel.merkmale if m in buch.merkmale]:
            hinweise.append(Hinweis(regel.art, regel.grund, f"Merkmal: {', '.join(treffer)}",
                                    regel.sicherheit))
    grenze = int(schwellen.wert(regeln.jahr_vor))
    if buch.jahr is not None and buch.jahr < grenze:
        hinweise.append(Hinweis(Art.HISTORISCH, f"Erschienen vor {grenze}",
                                f"Jahr: {buch.jahr}", regeln.sicherheit_alter))
    hoechstens = schwellen.wert(regeln.hoechstens_treffer)
    if buch.katalogtreffer is not None and buch.katalogtreffer <= hoechstens:
        hinweise.append(Hinweis(
            Art.SELTEN, "Wenige oder keine Treffer in den Katalogen, auch ein Lesefehler möglich",
            f"Katalogtreffer: {buch.katalogtreffer}", regeln.sicherheit_selten,
        ))
    hinweise.extend(_aus_listen(buch, regeln))
    return tuple(hinweise)


def _aus_listen(buch: Buch, regeln: BesondereRegeln) -> Iterable[Hinweis]:
    for name, eintraege in regeln.listen.items():
        art, grund, felder = _LISTEN[name]
        texte = []
        for feld in felder:
            wert = getattr(buch, feld)
            texte += [(feld, t) for t in (wert if isinstance(wert, tuple) else (wert,)) if t]
        for eintrag in eintraege:
            gesucht = suchformen(eintrag)
            for feld, text in texte:
                # Ganze Wörter, in Originalschrift oder Umschrift
                if any(f" {g} " in f" {form} " for g in gesucht
                       for form in suchformen(text, buch.sprache)):
                    # Eine Übereinstimmung in einer eigenen Liste ist sicher
                    yield Hinweis(art, f"{grund}: {eintrag}", f"{feld.capitalize()}: {text}", 1.0)
                    break


def reihen_hinweise(buecher: Iterable[Buch], regeln: BesondereRegeln) -> dict[str, Hinweis]:
    """Vollständige Reihen eines Bestands, je Exemplar.

    Ohne bekannte Gesamtzahl gilt eine Reihe nicht als vollständig. Sonst würde jede
    Taschenbuchreihe eines Verlags zum Zusammenhang.
    """
    reihen: dict[tuple, list[Buch]] = {}
    for buch in buecher:
        if buch.reihe and buch.band and buch.reihe_baende and buch.reihe_baende > 1:
            schluessel = (vergleichsform(buch.reihe, buch.sprache), buch.reihe_baende)
            reihen.setdefault(schluessel, []).append(buch)
    hinweise = {}
    for (_, gesamt), baende in reihen.items():
        # Nur reine Ziffern zählen; „II“ oder „2a“ wird nicht gedeutet
        nummern = {int(b.band) for b in baende if b.band.isascii() and b.band.isdigit()}
        if nummern >= set(range(1, gesamt + 1)):
            for buch in baende:
                hinweise[buch.exemplar] = Hinweis(
                    Art.ZUSAMMENHANG, "Vollständige Reihe",
                    f"Alle {gesamt} Bände vorhanden: {buch.reihe}", regeln.sicherheit_reihe,
                )
    return hinweise
