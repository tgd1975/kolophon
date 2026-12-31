"""Was mit einem vorgemerkten Buch geschehen darf.

`verkaufsfreigabe` ist die eine Stelle, die entscheidet, ob ein Exemplar in eine
Verkaufsliste oder ein Paket darf.
"""
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime

from .besondere import Art, Hinweis, art_der_vormerkung
from .ereignisse import Ereignisart
from .korrekturen import Angabe
from .status import GESPERRT_BIS_ZUR_ENTSCHEIDUNG, Status
from .vormerkung import Entscheidung, Entscheidungsart, deckt, unentschieden


# Damit geht nichts in ein Paket. „Zurückgehalten“ fehlt absichtlich: Bis zum nächsten Lauf
# zeigt `verkauf` das auch für ein eben freigegebenes Buch; darüber entscheidet die Sperre.
_NICHT_IM_VERKAUF = frozenset(
    {Status.ANTIQUARIAT, Status.SPENDEN, Status.ENTNOMMEN, Status.ABGEGEBEN, Status.VORHANDEN}
)


@dataclass(frozen=True)
class Sperrangaben:
    # Von Hand oder aus dem Weg. Nie der von `status_mit_sperre` in eine Freigabe zurück;
    # `ablehnungsgrund` verträgt ihn.
    status: Status
    hinweise: tuple[Hinweis, ...]  # alle zu diesem Exemplar, `hinweise.alle_hinweise`
    vorgemerkt_um: datetime | None = None  # von Hand vorgemerkt
    entscheidung: Entscheidung | None = None
    vorgemerkt_art: str = Art.UNBESTIMMT
    ankauf_gemeldet: bool = False  # ein Ankäufer hat ja oder nein gesagt


@dataclass(frozen=True)
class Freigabe:
    darf: bool
    grund: str | None = None  # warum nicht


def verkaufsfreigabe(angaben: Sperrangaben) -> Freigabe:
    if angaben.status not in (Status.OFFEN, Status.VERKAUFEN):
        return Freigabe(False, f"Status {angaben.status}")
    entscheidung = angaben.entscheidung
    if entscheidung and entscheidung.art != Entscheidungsart.DOCH_VERKAUFEN:
        return Freigabe(False, f"Entschieden: {entscheidung.art}")
    if not _unentschieden(angaben):
        return Freigabe(True)
    arten = {h.art for h in angaben.hinweise if not deckt(entscheidung, h.art)}
    if arten:
        return Freigabe(False, f"Vorgemerkt ({', '.join(sorted(arten))}), noch nicht entschieden")
    return Freigabe(False, "Von Hand vorgemerkt, noch nicht entschieden")


def gesperrt(angaben: Sperrangaben) -> bool:
    """In keiner ISBN-Liste, keinem Paket, ohne Verkaufsweg, solange das gilt."""
    entscheidung = angaben.entscheidung
    if entscheidung and entscheidung.art != Entscheidungsart.DOCH_VERKAUFEN:
        return True
    return _unentschieden(angaben)


def status_mit_sperre(angaben: Sperrangaben) -> Status:
    """Der anzuzeigende Status: ein vorgemerktes Buch ohne Entscheidung ist zurückgehalten.

    Entnommen und abgegeben bleiben. Das Ergebnis nie wieder als `Sperrangaben.status`
    hineingeben, sonst gibt keine Entscheidung das Buch mehr frei.
    """
    haelt = (GESPERRT_BIS_ZUR_ENTSCHEIDUNG - {Status.ABGEGEBEN}) | {Status.OFFEN}
    if angaben.status in haelt and _unentschieden(angaben):
        return Status.ZURUECKGEHALTEN
    return angaben.status


def ablehnungsgrund(art: str, daten: Mapping, angaben: Sperrangaben) -> str | None:
    """Für den Server: "vorgemerkt", wenn er dieses Ereignis abweisen muss, sonst None.

    `art` und `daten` wie im Ereignis des Vertrags, `angaben` zum betroffenen Exemplar.
    """
    art = Ereignisart(art)
    if art == Ereignisart.PAKET_ZUGEORDNET and daten["paket"] is not None:
        # Aus einem Paket herausnehmen geht immer
        nein = gesperrt(angaben) or angaben.status in _NICHT_IM_VERKAUF
    elif art == Ereignisart.ANKAUF_GEMELDET:
        # Auch für schon Verschicktes meldet sich der Ankäufer noch
        nein = gesperrt(angaben) or angaben.status in _NICHT_IM_VERKAUF - {Status.ABGEGEBEN}
    elif art == Ereignisart.STATUS_GEAENDERT and daten["status"] == Status.VERKAUFEN:
        nein = gesperrt(angaben)
    elif art == Ereignisart.STATUS_GEAENDERT and daten["status"] in GESPERRT_BIS_ZUR_ENTSCHEIDUNG:
        nein = _unentschieden(angaben)
    else:
        nein = False
    return "vorgemerkt" if nein else None


def _unentschieden(angaben: Sperrangaben) -> bool:
    return unentschieden(
        {h.art for h in angaben.hinweise},
        angaben.vorgemerkt_um, angaben.vorgemerkt_art, angaben.entscheidung,
    )


def sperrangaben(
    stand: Mapping[str, Angabe], status: Status, hinweise: tuple[Hinweis, ...]
) -> Sperrangaben:
    """Aus dem Stand eines Exemplars (`korrekturen.aktueller_stand`).

    Aus dem Stand zählt nur, was ein Mensch bestätigt hat: Keine Angabe der KI hebt die
    Sperre auf.
    """
    menschlich = {feld: a for feld, a in stand.items() if a.bestaetigt}
    vorgemerkt = stand.get("vorgemerkt")  # sperrt, woher auch immer
    ankauf = menschlich.get("angenommen")
    return Sperrangaben(
        status,
        tuple(hinweise),
        vorgemerkt.zeitpunkt if vorgemerkt else None,
        _entscheidung(menschlich.get("entscheidung")),
        art_der_vormerkung(vorgemerkt.wert) if vorgemerkt else Art.UNBESTIMMT,
        ankauf is not None and isinstance(ankauf.wert, bool),
    )


def _entscheidung(angabe: Angabe | None) -> Entscheidung | None:
    """Unbekannte Werte heißen „nicht entschieden“."""
    if angabe is None:
        return None
    wert = angabe.wert if isinstance(angabe.wert, tuple) else (angabe.wert, None)
    if len(wert) != 2 or wert[0] not in tuple(Entscheidungsart):
        return None
    arten = wert[1] if isinstance(wert[1], tuple) else ()
    return Entscheidung(
        Entscheidungsart(wert[0]), angabe.zeitpunkt,
        frozenset(a for a in arten if a in tuple(Art)),
    )
