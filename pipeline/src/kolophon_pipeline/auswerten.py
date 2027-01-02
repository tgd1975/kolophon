"""Aus Lesung, Katalog, Seiten und Ereignissen: was über ein Exemplar gilt."""
from dataclasses import replace

from kolophon_core.hinweise import gruende_von_hand
from kolophon_core.ki_angaben import AUSGABEFELDER, ki_angaben, wahl_widerlegt
from kolophon_core.korrekturen import KiAngabe, aktueller_stand
from kolophon_core.sperre import sperrangaben
from kolophon_core.status import Status, status_verlauf
from kolophon_core.vergleich import sprachkuerzel
from kolophon_core.vertragsfelder import buch_aus_angaben, gescannte_isbn
from kolophon_core.zusammenfuehren import erkennung_nach_katalog

from . import ausgaben
from .exemplar import Exemplar
from .kontext import Kontext

# Was `angabe_korrigiert` an einer Ausgabe ändern kann
_AUSGABE_KORRIGIERBAR = frozenset(AUSGABEFELDER) - {"themen", "orte", "reihe_baende",
                                                    "originalschreibweise", "umschrift"}


def ausgabe_bestimmen(k: Kontext, e: Exemplar, isbn: str | None, hole, waehle) -> None:
    """`isbn`: die gescannte. Sonst sucht die aus dem Impressum, sie zählt aber nicht als Scan."""
    autor = "; ".join(e.seiten.get("autoren", ())) or e.gelesen.get("autor")
    autor = autor.split(";")[0].strip() if autor else None
    sprache = e.seiten.get("sprache") or sprachkuerzel(e.gelesen.get("sprache")) or None
    offen: list[str] = []
    fehlend: list[tuple] = []

    def holen(quelle, suche):
        e.nachgeschlagen.add((quelle, suche))
        if (treffer := hole(quelle, suche)) is None:
            fehlend.append((quelle, suche))
        return treffer

    def fragen(eingabe: str, text: str, anzahl: int):
        e.fragen["ausgabe_waehlen", eingabe] = text
        antwort = waehle(e, eingabe, text, anzahl)
        if antwort is None:
            offen.append(eingabe)
        return antwort

    angaben = dict(
        titel=e.seiten.get("titel") or e.gelesen.get("titel"), autor=autor,
        verlag=e.seiten.get("verlag") or e.gelesen.get("verlag"), sprache=sprache,
        isbn=isbn or e.impressum_isbn, grenzen=k.konfig.ki["aufgaben"]["ausgabe_waehlen"],
        isbn_herkunft="gescannten ISBN" if isbn else "ISBN aus dem Impressum")
    e.wahl = ausgaben.bestimmen(
        k.kataloge, holen, fragen, **angaben,
        jahr=e.seiten.get("erscheinungsjahr"), auflage=e.seiten.get("auflage"))
    e.wahl_offen = any(not k.ki.einmal_aufgegeben("ausgabe_waehlen", x) for x in offen)
    e.abfrage_aufgegeben = bool(fehlend) and all(k.kataloge.aufgegeben(q, s) for q, s in fehlend)
    e.wahl_aufgegeben = e.wahl_offen and all(
        k.ki.versuche("ausgabe_waehlen", x) >= k.konfig.ki["versuche_bis_aufgegeben"] for x in offen)


def _gewaehlt(e: Exemplar) -> dict | None:
    return None if e.wahl.gewaehlt is None else e.wahl.kandidaten[e.wahl.gewaehlt]


def _widerlegt(e: Exemplar) -> bool:
    """Eine Ausgabe ist gewählt, und eine Berichtigung verwirft sie."""
    ausgabe = _gewaehlt(e)
    return ausgabe is not None and wahl_widerlegt(ausgabe, e.ereignisse)


def verworfene_isbn(e: Exemplar) -> str | None:
    """Die der widerlegten Ausgabe, solange niemand die ISBN von Hand nennt. Sie sagt nichts über das
    Buch, zählt aber beim Schutz vorgemerkter Bücher: Vielleicht war nur ein Tippfehler berichtigt."""
    if not _widerlegt(e) or any(x.feld == "isbn" for x in e.ereignisse):
        return None
    return _gewaehlt(e).get("isbn")


def angaben_der_ki(e: Exemplar, einordnung: dict | None = None) -> list[KiAngabe]:
    """Was Lesung, Katalog, Seiten und Einordnung sagen (`core`).

    Hat ein Mensch die Ausgabe bestätigt oder Titel oder Autor berichtigt (`wahl_widerlegt`),
    sagt die Wahl der KI nichts mehr.
    """
    bestaetigt = any(x.feld == "ausgabe" for x in e.ereignisse)
    gewaehlt = None if bestaetigt or _widerlegt(e) else _gewaehlt(e)
    return ki_angaben(
        e.kennung, e.zeit, ruecken=e.gelesen, ausgabe=gewaehlt, seiten=e.seiten,
        einordnung=einordnung)


def auswerten(b, e: Exemplar, korrekturen: set[str], schwellen, start: Status) -> None:
    bestaetigte_ausgabe = any(x.feld == "ausgabe" for x in e.ereignisse)
    ki = angaben_der_ki(e)
    e.stand = aktueller_stand(ki, e.ereignisse)
    e.zeit = max([e.zeit, *(x.zeitpunkt for x in e.ereignisse)])
    gewaehlt = None if e.wahl.gewaehlt is None else e.wahl.kandidaten[e.wahl.gewaehlt]["ausgabe"]
    bestaetigte = e.menschlich("ausgabe")
    widerlegt = _widerlegt(e)
    basis = bestaetigte or (None if widerlegt else gewaehlt)
    e.ausgabe = basis
    korrigiert = {
        feld for feld, a in e.stand.items()
        if a.bestaetigt and a.kennung in korrekturen and feld in _AUSGABE_KORRIGIERBAR
    }
    if korrigiert:
        grundlage = b.ausgaben.get(basis, {})
        werte = {}
        for feld in AUSGABEFELDER:
            angabe = e.stand.get(feld)
            # Bei bestätigter Ausgabe kommt Unbestätigtes aus ihr, nicht aus der Lesung
            aus_stand = angabe is not None and (angabe.bestaetigt or not bestaetigte)
            wert = angabe.wert if aus_stand else grundlage.get(feld)
            werte[feld] = list(wert) if isinstance(wert, tuple) else wert
        # Mit der Wahl fällt nicht der Scan
        isbn = e.stand.get("isbn")
        if widerlegt and e.isbn_gescannt and not (isbn and isbn.bestaetigt):
            werte["isbn"] = e.isbn_gescannt
        eigene = ausgaben.von_hand(e.kennung, werte)
        b.ausgaben[eigene["ausgabe"]] = eigene
        e.ausgabe = eigene["ausgabe"]
    # Eine Freigabe ohne Ausgabe heißt nur „gesehen“ und bestätigt nichts
    e.bestaetigt = bool(bestaetigte or korrigiert or bestaetigte_ausgabe)

    if e.ruecken is not None:
        # Was erst eine lockere Suche fand, ersetzt keine zweite Lesung. Ein zusammengelegter Eintrag
        # sagt nichts über Sätze, die der Katalog nur zählt: Dann braucht es die gescannte ISBN
        eindeutig = gewaehlt is not None and len(e.wahl.kandidaten) == 1 and not e.wahl.locker and (
            not (e.wahl.weitere and e.wahl.zusammengelegt)
            or e.isbn_gescannt is not None and e.wahl.kandidaten[0]["isbn"] == e.isbn_gescannt)
        e.erkennung = str(erkennung_nach_katalog(e.ruecken, eindeutig, schwellen))
    elif gewaehlt is not None and gescannte_isbn(e.ereignisse) and not e.wahl.locker:
        e.erkennung = "sicher"  # Der Barcode entscheidet
    elif e.wert("titel") or e.wert("autoren"):
        e.erkennung = "unsicher"

    e.verlauf = status_verlauf(e.ereignisse, start)
    e.angaben = replace(sperrangaben(
        e.stand, e.verlauf.status, gruende_von_hand(e.ereignisse),
        geprueft=False,  # Ob es eingeordnet ist, sagt `bewerten`
    ), offene=e.offene, zurueckgestellt=e.zurueckgestellt)
    e.buch = buch_aus_angaben(e.kennung, ki, e.ereignisse)


def geltende_isbn(b, e: Exemplar) -> str | None:
    """Die ISBN, wie sie gilt: korrigiert, sonst die der bestätigten, sonst die der KI."""
    angabe = e.stand.get("isbn")
    if angabe and angabe.bestaetigt:
        return angabe.wert
    if e.menschlich("ausgabe"):
        return b.ausgaben.get(e.ausgabe, {}).get("isbn")
    return e.wert("isbn")
