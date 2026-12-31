"""Was mit einem vorgemerkten Buch geschehen darf.

`verkaufsfreigabe` ist die eine Stelle, die entscheidet, ob ein Exemplar in eine
Verkaufsliste oder ein Paket darf. `pruefe_ereignis` ist die eine Regel, nach der Server und
Pipeline ein Ereignis zu einem gesperrten Buch abweisen.
"""
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime

from .besondere import Art, Hinweis, art_der_vormerkung
from .ereignisse import AppEreignis, Ereignisart, Rahmen, je_exemplar
from .korrekturen import Angabe, aktueller_stand
from .status import GESPERRT_BIS_ZUR_ENTSCHEIDUNG, Status
from .vormerkung import Entscheidung, Entscheidungsart, deckt, unentschieden


PRUEFUNG_AUSSTEHT = "Prüfung auf besondere Bücher steht aus"


@dataclass(frozen=True)
class Sperrangaben:
    # Von Hand oder aus dem Weg. Nie der von `status_mit_sperre` in eine Freigabe zurück;
    # `ablehnungsgrund` verträgt ihn.
    status: Status
    hinweise: tuple[Hinweis, ...]  # alle zu diesem Exemplar, `hinweise.alle_hinweise`
    # Regeln, Reihen und `buch_einordnen` sind für dieses Exemplar gelaufen
    geprueft: bool = field(kw_only=True)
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
        return Freigabe(True) if angaben.geprueft else Freigabe(False, PRUEFUNG_AUSSTEHT)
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
    """Der Ablehnungsgrund "vorgemerkt", wenn das Ereignis abgewiesen werden muss, sonst None.

    Nur gesperrte Bücher werden abgewiesen (contracts/). `art` und `daten` wie im Ereignis
    des Vertrags, `angaben` zum betroffenen Exemplar.
    """
    art = Ereignisart(art)
    verkauf = (
        # Aus einem Paket herausnehmen geht immer
        art == Ereignisart.PAKET_ZUGEORDNET and daten["paket"] is not None
        or art == Ereignisart.ANKAUF_GEMELDET
        or art == Ereignisart.STATUS_GEAENDERT and daten["status"] == Status.VERKAUFEN
    )
    if verkauf:
        nein = gesperrt(angaben)
    elif art == Ereignisart.STATUS_GEAENDERT and daten["status"] in GESPERRT_BIS_ZUR_ENTSCHEIDUNG:
        nein = _unentschieden(angaben)
    else:
        nein = False
    return "vorgemerkt" if nein else None


@dataclass(frozen=True)
class Grund:
    """Eine Zeile aus `besondere`."""

    art: str  # `art_des_werts`
    zeitpunkt: datetime
    quelle: str  # regel, ki, hand


def pruefe_ereignis(
    neu: AppEreignis,
    gruende: Iterable[Grund],
    ereignisse: Iterable[AppEreignis],
    *,
    bilder: Collection[str],
    verarbeitet: Collection[str] = (),
) -> str | None:
    """Darf `neu` angenommen werden? None: ja, sonst der Ablehnungsgrund ("vorgemerkt").

    `neu` ist gegen contracts/ geprüft. `gruende`: die Zeilen in `besondere` zu seinem
    Exemplar. `ereignisse`: angenommene Ereignisse, auch unverarbeitete; fremde und andere
    Arten stören nicht. `bilder`: `verkauf.bilder` des Exemplars. `verarbeitet`: Kennungen
    aus der Tabelle; eine verarbeitete Vormerkung zu einem Bild steht schon in `gruende`.
    """
    exemplar = neu.daten.get("exemplar")
    if exemplar is None:
        return None
    ereignisse = list(ereignisse)
    if any(e.zeitpunkt.utcoffset() is None for e in ereignisse):
        # Sonst fiele die Vormerkung als fehlerhaft weg und das Buch wäre frei
        raise ValueError("Ereignis ohne Zeitzone")
    zaehlen = [
        e for e in ereignisse
        if e.art == Ereignisart.ENTSCHEIDUNG_BESONDERS
        or e.art == Ereignisart.VORGEMERKT
        and (e.daten.get("exemplar") or e.kennung not in verarbeitet)
    ]
    # Welches Buch ein Punkt meint, weiß erst die Pipeline: bis dahin jedes auf dem Bild
    ueberall = {bild: (Rahmen(exemplar, 0, 0, 1, 1),) for bild in bilder}
    eigene = je_exemplar(zaehlen, ueberall, {}).je_exemplar.get(exemplar, ())

    gruende = list(gruende)
    marken = [(e.zeitpunkt, art_der_vormerkung(e.wert)) for e in eigene if e.feld == "vorgemerkt"]
    arten = [g.art for g in gruende] + [art for _, art in marken]
    marken += [(g.zeitpunkt, g.art) for g in gruende if g.quelle == "hand"]
    um, art = max(marken, default=(None, Art.UNBESTIMMT))
    entscheidung = _entscheidung(aktueller_stand((), eigene).get("entscheidung"))
    angaben = Sperrangaben(
        Status.OFFEN,  # der Status ändert an der Sperre nichts
        # Von den Hinweisen zählt für die Sperre nur die Art
        tuple(Hinweis(art_der_vormerkung((a,)), "Grund", "besondere", 1.0) for a in arten),
        um, entscheidung, art,
        geprueft=False,  # auch das nicht: Eine Zuordnung zum Paket wirkt später
    )
    return ablehnungsgrund(neu.art, neu.daten, angaben)


def _unentschieden(angaben: Sperrangaben) -> bool:
    return unentschieden(
        {h.art for h in angaben.hinweise},
        angaben.vorgemerkt_um, angaben.vorgemerkt_art, angaben.entscheidung,
    )


def sperrangaben(
    stand: Mapping[str, Angabe], status: Status, hinweise: tuple[Hinweis, ...], *, geprueft: bool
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
        geprueft=geprueft,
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
