"""Was Rücken, Katalog, Seiten und Einordnung über ein Exemplar sagen, und was davon vorgeht."""
from collections.abc import Iterable, Mapping
from datetime import datetime, timezone

from .ereignisse import _AUSGABE_FELDER
from .isbn import isbn13
from .korrekturen import KiAngabe
from .vergleich import lesbar, sprachkuerzel
from .vertragsfelder import _BLEIBENDE_MERKMALE, _JAHRE

SEITEN = ("impressum", "vorderseite", "rueckseite", "ruecken")  # Vorrang beim Zusammenführen
# Die Felder einer Ausgabe, die auch für das Exemplar gelten
AUSGABEFELDER = (*_AUSGABE_FELDER, "originalschreibweise", "umschrift")
# Frühere Antworten ordnen sich vor jede geltende: Sie ersetzen nichts
_FRUEHER = datetime.min.replace(tzinfo=timezone.utc)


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


def ki_angaben(
    exemplar: str,
    zeitpunkt: datetime,
    *,
    ruecken: Mapping,
    ausgabe: Mapping | None,
    seiten: Mapping,
    treffer: int | None,
    widmung_gesehen: bool = False,
    einordnung: Mapping | None = None,
    fruehere: Iterable[Mapping] = (),
) -> list[KiAngabe]:
    """Später Genanntes gilt: Rücken, gewählte Ausgabe, Seiten, Einordnung.

    `ruecken`: die Lesung vom Rücken (titel, autor, verlag, sprache, schrift). `ausgabe`: die
    gewählte, None auch dann, wenn ein Mensch die Ausgabe bestätigt hat. `seiten`: aus
    `seiten_zusammen`. `einordnung`: die geltende Antwort von `buch_einordnen`. `fruehere`:
    die übrigen Antworten; von ihnen bleiben nur die Merkmale, die keine spätere streicht.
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
    if treffer is not None:
        werte["katalogtreffer"] = treffer
    if widmung_gesehen:
        werte["widmung"] = True
    if einordnung is not None:
        if einordnung.get("gattung"):
            werte["gattung"] = einordnung["gattung"]
        werte["merkmale"] = _merkmale(einordnung)

    kennung = f"ki:{exemplar}"
    ergebnis = [
        KiAngabe(kennung, zeitpunkt, feld, tuple(wert) if isinstance(wert, list) else wert)
        for feld, wert in werte.items()
    ]
    for nummer, antwort in enumerate(fruehere):
        bleibend = tuple(m for m in _merkmale(antwort) if m in _BLEIBENDE_MERKMALE)
        if bleibend:
            ergebnis.append(KiAngabe(f"{kennung}/{nummer}", _FRUEHER, "merkmale", bleibend))
    return ergebnis


def _merkmale(antwort: Mapping) -> tuple:
    merkmale = antwort.get("merkmale")
    if not isinstance(merkmale, (list, tuple)):
        return ()
    return tuple(m for m in merkmale if isinstance(m, str))


def _jahr(wert) -> int | None:
    return wert if type(wert) is int and wert in _JAHRE else None
