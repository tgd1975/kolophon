"""Aus Lesung, Katalog, Seiten und Ereignissen: was über ein Exemplar gilt."""
from kolophon_core.hinweise import gruende_von_hand
from kolophon_core.korrekturen import KiAngabe, aktueller_stand
from kolophon_core.sperre import sperrangaben
from kolophon_core.status import Status, status_verlauf
from kolophon_core.vergleich import sprachkuerzel
from kolophon_core.vertragsfelder import gescannte_isbn
from kolophon_core.zusammenfuehren import erkennung_nach_katalog

from . import ausgaben
from .exemplar import Exemplar
from .kontext import Kontext

# Was `angabe_korrigiert` an einer Ausgabe ändern kann
_AUSGABE_KORRIGIERBAR = frozenset(ausgaben.FELDER) - {"themen", "orte", "reihe_baende",
                                                      "originalschreibweise", "umschrift"}


def ausgabe_bestimmen(k: Kontext, e: Exemplar, isbn: str | None, hole, waehle) -> None:
    """`isbn`: die gescannte. Sonst sucht die aus dem Impressum, sie zählt aber nicht als Scan."""
    autor = "; ".join(e.seiten.get("autoren", ())) or e.gelesen.get("autor")
    autor = autor.split(";")[0].strip() if autor else None
    sprache = e.seiten.get("sprache") or sprachkuerzel(e.gelesen.get("sprache")) or None
    offen: list[str] = []

    def fragen(eingabe: str, text: str, anzahl: int):
        antwort = waehle(e, eingabe, text, anzahl)
        if antwort is None:
            offen.append(eingabe)
        return antwort

    e.wahl = ausgaben.bestimmen(
        k.kataloge, hole, fragen,
        titel=e.seiten.get("titel") or e.gelesen.get("titel"), autor=autor,
        verlag=e.seiten.get("verlag") or e.gelesen.get("verlag"), sprache=sprache,
        isbn=isbn or e.impressum_isbn,
        isbn_herkunft="gescannten ISBN" if isbn else "ISBN aus dem Impressum")
    e.wahl_offen = any(not k.ki.einmal_aufgegeben("ausgabe_waehlen", x) for x in offen)


def _ki_angaben(e: Exemplar, bestaetigte_ausgabe: bool) -> list[KiAngabe]:
    """Was Lesung, Katalog und Seiten sagen; später Genanntes gilt.

    Hat ein Mensch die Ausgabe bestätigt, sagt die Wahl der KI nichts mehr.
    """
    werte: dict = {}
    gelesen = e.gelesen
    if gelesen.get("titel"):
        werte["titel"] = gelesen["titel"]
    if gelesen.get("autor"):
        werte["autoren"] = tuple(t.strip() for t in gelesen["autor"].split(";") if t.strip())
    for feld in ("verlag", "schrift"):
        if gelesen.get(feld):
            werte[feld] = gelesen[feld]
    if sprachkuerzel(gelesen.get("sprache")):
        werte["sprache"] = sprachkuerzel(gelesen["sprache"])
    if e.wahl.gewaehlt is not None and not bestaetigte_ausgabe:
        gewaehlt = e.wahl.kandidaten[e.wahl.gewaehlt]
        werte["ausgabe"] = gewaehlt["ausgabe"]
        for feld in ausgaben.FELDER:
            if gewaehlt[feld] not in (None, []):
                werte[feld] = tuple(gewaehlt[feld]) if isinstance(gewaehlt[feld], list) else gewaehlt[feld]
    werte.update(e.seiten)  # Die Seiten stammen vom Buch selbst
    if e.wahl.treffer is not None:
        werte["katalogtreffer"] = e.wahl.treffer
    return [KiAngabe(f"ki:{e.kennung}", e.zeit, feld, wert) for feld, wert in werte.items()]


def auswerten(b, e: Exemplar, korrekturen: set[str], schwellen, start: Status) -> None:
    bestaetigte_ausgabe = any(x.feld == "ausgabe" for x in e.ereignisse)
    e.stand = aktueller_stand(_ki_angaben(e, bestaetigte_ausgabe), e.ereignisse)
    e.zeit = max([e.zeit, *(x.zeitpunkt for x in e.ereignisse)])
    gewaehlt = None if e.wahl.gewaehlt is None else e.wahl.kandidaten[e.wahl.gewaehlt]["ausgabe"]
    bestaetigte = e.menschlich("ausgabe")
    basis = bestaetigte or gewaehlt
    e.ausgabe = basis
    korrigiert = {
        feld for feld, a in e.stand.items()
        if a.bestaetigt and a.kennung in korrekturen and feld in _AUSGABE_KORRIGIERBAR
    }
    if korrigiert:
        grundlage = b.ausgaben.get(basis, {})
        werte = {}
        for feld in ausgaben.FELDER:
            angabe = e.stand.get(feld)
            # Bei bestätigter Ausgabe kommt Unbestätigtes aus ihr, nicht aus der Lesung
            aus_stand = angabe is not None and (angabe.bestaetigt or not bestaetigte)
            wert = angabe.wert if aus_stand else grundlage.get(feld)
            werte[feld] = list(wert) if isinstance(wert, tuple) else wert
        eigene = ausgaben.von_hand(e.kennung, werte)
        b.ausgaben[eigene["ausgabe"]] = eigene
        e.ausgabe = eigene["ausgabe"]
    # Eine Freigabe ohne Ausgabe heißt nur „gesehen“ und bestätigt nichts
    e.bestaetigt = bool(bestaetigte or korrigiert or bestaetigte_ausgabe)

    if e.ruecken is not None:
        eindeutig = gewaehlt is not None and len(e.wahl.kandidaten) == 1
        e.erkennung = str(erkennung_nach_katalog(e.ruecken, eindeutig, schwellen))
    elif gewaehlt is not None and gescannte_isbn(e.ereignisse):
        e.erkennung = "sicher"  # Der Barcode entscheidet
    elif e.wert("titel") or e.wert("autoren"):
        e.erkennung = "unsicher"

    e.verlauf = status_verlauf(e.ereignisse, start)
    e.angaben = sperrangaben(
        e.stand, e.verlauf.status, gruende_von_hand(e.ereignisse),
        geprueft=False,  # Die Prüfung auf besondere Bücher kommt mit Gold Verkauf
    )


def geltende_isbn(b, e: Exemplar) -> str | None:
    """Die ISBN, wie sie gilt: korrigiert, sonst die der bestätigten, sonst die der KI."""
    angabe = e.stand.get("isbn")
    if angabe and angabe.bestaetigt:
        return angabe.wert
    if e.menschlich("ausgabe"):
        return b.ausgaben.get(e.ausgabe, {}).get("isbn")
    return e.wert("isbn")
