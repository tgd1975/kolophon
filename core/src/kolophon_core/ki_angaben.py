"""Was Rücken, Katalog, Seiten und Einordnung über ein Exemplar sagen, und was davon vorgeht."""
from collections.abc import Iterable, Mapping
from datetime import datetime

from .ereignisse import _AUSGABE_FELDER
from .isbn import isbn13
from .korrekturen import Ereignis, KiAngabe
from .vergleich import lesbar, sprachkuerzel
from .vertragsfelder import _JAHRE, gescannte_isbn

SEITEN = ("impressum", "vorderseite", "rueckseite", "ruecken")  # Vorrang beim Zusammenführen
# Die Felder einer Ausgabe, die auch für das Exemplar gelten
AUSGABEFELDER = (*_AUSGABE_FELDER, "originalschreibweise", "umschrift")


def seiten_zusammen(gelesen: Iterable[tuple[str, Mapping]]) -> tuple[dict, str | None]:
    """Aus `(Seite, Antwort von seite_lesen)` die Angaben und die ISBN aus dem Impressum.

    Je Feld zählt der erste lesbare Wert nach dem Vorrang der Seiten; bei gleicher Seite
    gilt die Reihenfolge der Eingabe. Die ISBN aus dem Impressum sucht nur im Katalog.
    """
    rang = {seite: i for i, seite in enumerate(SEITEN)}
    ergebnis: dict = {}
    impressum_isbn = None
    for seite, d in sorted(gelesen, key=lambda x: rang.get(x[0], len(SEITEN))):
        if seite == "impressum":
            impressum_isbn = isbn13(d["isbn_text"]) or impressum_isbn
        werte = {
            "titel": lesbar(d["titel"]), "autoren": tuple(filter(lesbar, d["autoren"])),
            "verlag": lesbar(d["verlag"]), "auflage": lesbar(d["auflage"]),
            "erscheinungsjahr": _jahr(d["erscheinungsjahr"]), "druckjahr": _jahr(d["druckjahr"]),
            "sprache": sprachkuerzel(d["sprache"]) or None, "isbn": isbn13(d["isbn_text"]),
        }
        for feld, wert in werte.items():
            if wert and feld not in ergebnis:
                ergebnis[feld] = wert
    return ergebnis, impressum_isbn


def wahl_widerlegt(ausgabe: Mapping, ereignisse: Iterable[Ereignis]) -> bool:
    """Titel oder Autor von Hand berichtigt: Die gewählte Ausgabe ist die eines anderen Buchs.

    Nennt sie die gescannte ISBN, passt sie trotzdem. Hat ein Mensch eine Ausgabe bestätigt, gilt
    ohnehin diese: Was sie setzt, ist keine Berichtigung, und spätere ändern daran nichts.
    """
    ereignisse = list(ereignisse)
    felder = {e.feld for e in ereignisse}
    if "ausgabe" in felder or felder.isdisjoint(("titel", "autoren")):
        return False
    scan = gescannte_isbn(ereignisse)
    return scan is None or ausgabe.get("isbn") != scan


def ki_angaben(
    exemplar: str,
    zeitpunkt: datetime,
    *,
    ruecken: Mapping,
    ausgabe: Mapping | None,
    seiten: Mapping,
    einordnung: Mapping | None = None,
) -> list[KiAngabe]:
    """Später Genanntes gilt: Rücken, gewählte Ausgabe, Seiten, Einordnung.

    `ruecken`: die Lesung vom Rücken (titel, autor, verlag, sprache, schrift). `ausgabe`: die
    gewählte, None auch dann, wenn ein Mensch die Ausgabe bestätigt hat oder `wahl_widerlegt`.
    `seiten`: aus `seiten_zusammen`. `einordnung`: die geltende Antwort von `buch_einordnen`.
    """
    werte: dict = {}
    if ruecken.get("titel"):
        werte["titel"] = ruecken["titel"]
    if ruecken.get("autor"):
        werte["autoren"] = tuple(t.strip() for t in ruecken["autor"].split(";") if t.strip())
    for feld in ("verlag", "schrift"):
        if ruecken.get(feld):
            werte[feld] = ruecken[feld]
    if sprachkuerzel(ruecken.get("sprache")):
        werte["sprache"] = sprachkuerzel(ruecken["sprache"])
    if ausgabe is not None:
        werte["ausgabe"] = ausgabe["ausgabe"]
        for feld in AUSGABEFELDER:
            if ausgabe.get(feld) not in (None, []):
                werte[feld] = ausgabe[feld]
    werte.update(seiten)  # Die Seiten stammen vom Buch selbst
    if einordnung is not None:
        if einordnung.get("gattung"):
            werte["gattung"] = einordnung["gattung"]
        werte["merkmale"] = _merkmale(einordnung)

    kennung = f"ki:{exemplar}"
    return [
        KiAngabe(kennung, zeitpunkt, feld, tuple(wert) if isinstance(wert, list) else wert)
        for feld, wert in werte.items()
    ]


def _merkmale(antwort: Mapping) -> tuple:
    merkmale = antwort.get("merkmale")
    if not isinstance(merkmale, (list, tuple)):
        return ()
    return tuple(m for m in merkmale if isinstance(m, str))


def _jahr(wert) -> int | None:
    return wert if type(wert) is int and wert in _JAHRE else None
