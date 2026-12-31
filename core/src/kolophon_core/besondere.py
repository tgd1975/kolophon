"""Hinweise auf besondere Bücher (Entscheidung 0013). Ein Geldwert kommt nie vor."""
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, fields
from datetime import datetime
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
    UNBESTIMMT = "unbestimmt"  # von Hand vorgemerkt ohne Angabe


def art_der_vormerkung(wert) -> Art:
    """Aus dem Wert des Felds "vorgemerkt": (art_des_werts, grund)."""
    art = wert[0] if isinstance(wert, tuple) and wert else None
    return Art(art) if art in tuple(Art) else Art.UNBESTIMMT


@dataclass(frozen=True)
class Hinweis:
    """Grund und Beleg sind Pflicht; eine Punktzahl allein reicht nicht."""

    art: Art
    grund: str
    beleg: str
    sicherheit: float
    regel: str = ""  # feste Kennung, damit ein neuer Text keinen zweiten Grund ergibt

    def __post_init__(self):
        object.__setattr__(self, "art", Art(self.art))
        for feld in ("grund", "beleg"):
            text = getattr(self, feld).strip()
            if not text:
                raise ValueError(f"Hinweis ohne {feld}")
            object.__setattr__(self, feld, text)
        if not 0 <= self.sicherheit <= 1:
            raise ValueError("sicherheit muss zwischen 0 und 1 liegen")


@dataclass(frozen=True)
class Grund:
    """Eine Zeile aus `besondere`, ohne Buch und Entscheidung. Sie verschwindet nie."""

    art: str  # `art_des_werts`
    zeitpunkt: datetime  # der Eingabe, aus der der Grund zuerst folgte
    quelle: str  # regel, ki, hand
    ausloeser: str  # mit Exemplar und Quelle der Schlüssel der Zeile
    grund: str | None = None
    beleg: str | None = None
    sicherheit: float | None = None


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
    kennung: str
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


class EigeneListenFehler(ValueError):
    """Die eigenen Listen sind unbrauchbar. Die Meldung nennt bekannte Namen, nie, was in der Datei steht."""


def _nur_listen(quelle: Mapping, fehler: type[ValueError]) -> Iterable[tuple[str, list[str]]]:
    listen = quelle.get("listen", {})
    if not isinstance(listen, Mapping):
        raise fehler("listen ist kein Abschnitt")
    for name, werte in listen.items():
        if name not in _LISTEN:
            # Auch ein unbekannter Name kann privat sein: Er bleibt aus der Meldung
            raise fehler(f"unbekannte Liste, erlaubt sind: {', '.join(_LISTEN)}")
        if not (isinstance(werte, (list, tuple)) and all(isinstance(w, str) and w.strip() for w in werte)):
            raise fehler(f"{name} ist keine Liste nicht leerer Texte")
        yield name, werte


def besondere_regeln_lesen(daten: Mapping, eigene: Mapping | None = None) -> BesondereRegeln:
    """`daten` aus config/besondere.toml, `eigene` aus der Datei unter data/, falls vorhanden."""
    # Sonst wirkte eine Liste ohne „[listen]“ oder unter falschem Namen einfach nicht
    for name in eigene or {}:
        if name != "listen":
            raise EigeneListenFehler("unbekannter Abschnitt, erlaubt ist nur listen")
    listen: dict[str, tuple[str, ...]] = {name: () for name in _LISTEN}
    for quelle, fehler in ((daten, ValueError), (eigene or {}, EigeneListenFehler)):
        for name, werte in _nur_listen(quelle, fehler):
            listen[name] = tuple(dict.fromkeys(listen[name] + tuple(werte)))
    unbekannt = {m for r in daten["merkmalregel"] for m in r["merkmale"]} - set(daten["merkmale"])
    if unbekannt:
        raise ValueError(f"unbekannte Merkmale: {sorted(unbekannt)}")
    kennungen = [r["kennung"] for r in daten["merkmalregel"]]
    if len(set(kennungen)) < len(kennungen) or not all(kennungen):
        raise ValueError(f"Kennungen der Regeln fehlen oder sind doppelt: {kennungen}")
    schwellen = {f.name for f in fields(Schwellen)}
    for name in (daten["alter"]["jahr_vor"], daten["selten"]["hoechstens_treffer"]):
        if name not in schwellen:
            raise ValueError(f"unbekannte Schwelle: {name}")
    return BesondereRegeln(
        merkmale=dict(daten["merkmale"]),
        merkmalregeln=tuple(
            Merkmalregel(r["kennung"], Art(r["art"]), tuple(r["merkmale"]), r["grund"], r["sicherheit"])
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
                                    regel.sicherheit, regel.kennung))
    grenze = int(schwellen.wert(regeln.jahr_vor))
    if buch.jahr is not None and buch.jahr < grenze:
        hinweise.append(Hinweis(Art.HISTORISCH, f"Erschienen vor {grenze}",
                                f"Jahr: {buch.jahr}", regeln.sicherheit_alter, "alter"))
    hoechstens = schwellen.wert(regeln.hoechstens_treffer)
    if buch.katalogtreffer is not None and buch.katalogtreffer <= hoechstens:
        hinweise.append(Hinweis(
            Art.SELTEN, "Wenige oder keine Treffer in den Katalogen, auch ein Lesefehler möglich",
            f"Katalogtreffer: {buch.katalogtreffer}", regeln.sicherheit_selten, "selten",
        ))
    hinweise.extend(_aus_listen(buch, regeln))
    return tuple(hinweise)


def _aus_listen(buch: Buch, regeln: BesondereRegeln) -> Iterable[Hinweis]:
    formen: dict[str, frozenset[str]] = {}
    for name, eintraege in regeln.listen.items():
        art, grund, felder = _LISTEN[name]
        texte = []
        for feld in felder:
            wert = getattr(buch, feld)
            texte += [(feld, t) for t in (wert if isinstance(wert, tuple) else (wert,)) if t]
        for eintrag in eintraege:
            gesucht = suchformen(eintrag)
            for feld, text in texte:
                if text not in formen:
                    formen[text] = suchformen(text, buch.sprache)
                # Ganze Wörter, in Originalschrift oder Umschrift
                if any(f" {g} " in f" {form} " for g in gesucht for form in formen[text]):
                    # Eine Übereinstimmung in einer eigenen Liste ist sicher
                    yield Hinweis(art, f"{grund}: {eintrag}", f"{feld.capitalize()}: {text}", 1.0,
                                  f"{name}/{eintrag}")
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
        nummern = {
            int(b.band) for b in baende
            if len(b.band) <= 4 and b.band.isascii() and b.band.isdigit()
        }
        # Erst die Anzahl: Die Gesamtzahl kommt aus einem Katalog und kann riesig sein
        if len(nummern) >= gesamt and nummern >= set(range(1, gesamt + 1)):
            for buch in baende:
                hinweise[buch.exemplar] = Hinweis(
                    Art.ZUSAMMENHANG, "Vollständige Reihe",
                    f"Alle {gesamt} Bände vorhanden: {buch.reihe}", regeln.sicherheit_reihe, "reihe",
                )
    return hinweise
