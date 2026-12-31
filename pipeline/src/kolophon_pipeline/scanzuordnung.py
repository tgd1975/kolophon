"""Scans am Regal nennen nur den Standort: `core` sagt, welches Buch gemeint ist."""
from dataclasses import replace

from kolophon_core.ereignisse import AppEreignis, je_exemplar
from kolophon_core.scans import Scan, Scanbuch, scans_zuordnen
from kolophon_core.status import Status

from . import ids
from .auswerten import ausgabe_bestimmen, auswerten, geltende_isbn
from .exemplar import ORTSFELDER, Exemplar, ort
from .kontext import Kontext
from .schritte.dateien import abschluesse


def ist_ortsscan(x: AppEreignis) -> bool:
    return (x.art == "isbn_gescannt" and "exemplar" not in x.daten
            and isinstance(x.daten.get("isbn"), str) and isinstance(x.daten.get("standort"), dict))


def neue_kennung(ereignis: str) -> str:
    """Die Kennung des Exemplars, das ein Scan am Regal anlegt."""
    return ids.kennung("exemplar", "ereignis", ereignis)


def wartende_aufnahmen(k: Kontext, b) -> list[tuple[str | None, dict]]:
    """Je hochgeladener, noch nicht verarbeiteter Aufnahme ihr Exemplar (bei Nachfotos) und Standort."""
    bekannt = {a["aufnahme"] for a in b.aufnahmen}
    return [
        (a["exemplar"], b.standorte[a["aufnahme"]]) for a in b.aufnahmen
        if not all(b.fertig[bild] for bild in a["bilder"])
    ] + [(d.get("exemplar"), d["standort"]) for d in abschluesse(k) if d["aufnahme"] not in bekannt]


def _buecher(k: Kontext, b, ereignisse: list[AppEreignis], korrekturen: set[str],
             start: Status) -> list[Scanbuch]:
    """Die Exemplare mit dem, was ohne die offenen Scans über sie gilt."""
    bekannt = je_exemplar(ereignisse, b.regale.rahmen, b.ausgaben).je_exemplar
    ergebnis = []
    for kennung, e in b.exemplare.items():
        e.ereignisse = list(bekannt.get(kennung, ())) + e.barcodes
        auswerten(b, e, korrekturen, k.konfig.schwellen, start)
        ergebnis.append(Scanbuch(
            kennung, geltende_isbn(b, e), e.isbn_gescannt is not None, e.standort,
            e.wahl.abfrage == "offen" or e.wahl_offen))
    return ergebnis


def _getroffen(k: Kontext, scans: list[AppEreignis]) -> dict[str, str]:
    """Was frühere Läufe zugeordnet haben, aus Silber."""
    bisher = {z["ereignis"]: z["exemplar"] for z in k.tabellen.lesen("korrekturen")
              if z["feld"] == "isbn_gescannt"}
    angelegt = {e["exemplar"] for e in k.tabellen.lesen("exemplare")}
    for x in scans:
        if x.kennung not in bisher and neue_kennung(x.kennung) in angelegt:
            bisher[x.kennung] = neue_kennung(x.kennung)
    return bisher


def zuordnen(k: Kontext, b, ereignisse: list[AppEreignis], korrekturen: set[str], start: Status,
             hole, waehle) -> list[AppEreignis]:
    """Die Ereignisse, die zugeordneten Scans mit ihrem Exemplar; offene bleiben, wie sie sind."""
    scans = [x for x in ereignisse if ist_ortsscan(x)]
    if not scans:
        return ereignisse

    buecher = _buecher(
        k, b, [x for x in ereignisse if not ist_ortsscan(x)], korrekturen, start)
    ziele = scans_zuordnen(
        [Scan(x.kennung, x.zeitpunkt, x.daten["isbn"], x.daten["standort"]) for x in scans],
        buecher, [standort for _, standort in wartende_aufnahmen(k, b)], _getroffen(k, scans), neue_kennung)

    ergebnis = []
    for x in sorted(ereignisse, key=lambda x: (x.zeitpunkt, x.kennung)):
        ziel = ziele.get(x.kennung) if ist_ortsscan(x) else None
        if ziel is None:
            ergebnis.append(x)
            continue
        isbn, standort = x.daten["isbn"], x.daten["standort"]
        e = b.exemplare.get(ziel)
        if ziel == neue_kennung(x.kennung):
            if e is None:  # Sonst hat ihn schon ein Nachscan gefüllt
                e = b.exemplare[ziel] = Exemplar(ziel)
            e.zeit = max(filter(None, (e.zeit, x.zeitpunkt)))
            e.orte.append((x.zeitpunkt, x.kennung, ort(*(standort.get(n) for n in ORTSFELDER))))
        elif e is None:
            ergebnis.append(x)  # Das Buch von damals fehlt gerade: nicht neu zuordnen
            continue
        ergebnis.append(replace(x, daten={"exemplar": ziel, "isbn": isbn}))
        b.ortsscans[x.kennung] = ziel
        if any(c.zeitpunkt >= x.zeitpunkt for c in e.barcodes):
            continue  # Ein späterer Barcode vom Buch selbst gilt, die Ausgabe steht schon
        ausgabe_bestimmen(k, e, isbn, hole, waehle)
        for z in e.wahl.kandidaten:
            b.ausgaben[z["ausgabe"]] = z
    return ergebnis
