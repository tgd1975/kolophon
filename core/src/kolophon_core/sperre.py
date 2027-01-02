"""Was mit einem vorgemerkten Buch geschehen darf.

`verkaufsfreigabe` ist die eine Stelle, die entscheidet, ob ein Exemplar in eine
Verkaufsliste oder ein Paket darf. `pruefe_ereignis` ist die eine Regel, nach der Server und
Pipeline ein Ereignis zu einem gesperrten Buch abweisen.
"""
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass, field, replace
from datetime import datetime

from .besondere import Art, Grund, art_der_vormerkung
from .ereignisse import AppEreignis, Ereignisart, Rahmen, je_exemplar
from .hinweise import gruende_von_hand
from .korrekturen import Angabe, Ereignis, aktueller_stand, einmalig
from .status import GESPERRT_BIS_ZUR_ENTSCHEIDUNG, Status
from .vormerkung import (
    Entscheidung, Entscheidungsart, deckt, entscheidung_aus, unentschieden,
)


PRUEFUNG_AUSSTEHT = "Einordnung steht aus"
WELCHES_OFFEN = "Vorgemerkt: Welches Buch gemeint ist, ist noch offen"
# Was ein Mensch in diesen Feldern ändert, ändert nichts daran, was über das Buch bekannt ist
_NICHT_AM_BUCH = frozenset(
    {"entscheidung", "vorgemerkt", "status", "standort", "paket", "angenommen", "freigegeben"})
# Was erst nach der Freigabe entsteht, wenn man das Buch dafür in der Hand hat: Das erste hebt
# sie nicht auf, nur etwas anderes als davor
_ERSTES_HEBT_NICHTS_AUF = frozenset({"isbn_gescannt", "ausgabe"})


@dataclass(frozen=True)
class Sperrangaben:
    # Von Hand oder aus dem Weg. Nie der von `status_mit_sperre` in eine Freigabe zurück;
    # `ablehnungsgrund` verträgt ihn.
    status: Status
    gruende: tuple[Grund, ...]  # alle zu diesem Exemplar, `hinweise.alle_gruende`
    # `buch_einordnen` ist für dieses Exemplar gelaufen, `hinweise.pruefstand`
    geprueft: bool = field(kw_only=True)
    vorgemerkt_um: datetime | None = None  # von Hand vorgemerkt
    entscheidung: Entscheidung | None = None
    vorgemerkt_art: str = Art.UNBESTIMMT
    ankauf_gemeldet: bool = False  # ein Ankäufer hat ja oder nein gesagt
    # Auslöser von Vormerkungen, die erst mit einer Sichtung zu diesem Buch kamen und noch niemand
    # seither entschieden hat (`neu_zu_entscheiden`)
    offene: frozenset[str] = frozenset()
    # Zu diesem Buch oder einem anderen Kandidaten ist vorgemerkt, welches gemeint ist, ist offen
    zurueckgestellt: bool = False


@dataclass(frozen=True)
class Freigabe:
    darf: bool
    grund: str | None = None  # warum nicht


def verkaufsfreigabe(angaben: Sperrangaben) -> Freigabe:
    if angaben.status not in (Status.OFFEN, Status.VERKAUFEN):
        return Freigabe(False, f"Status {angaben.status}")
    if grund := sperrgrund(angaben):
        return Freigabe(False, grund)
    return Freigabe(True) if angaben.geprueft else Freigabe(False, PRUEFUNG_AUSSTEHT)


def sperrgrund(angaben: Sperrangaben) -> str | None:
    """Warum das Buch gesperrt ist, oder None."""
    entscheidung = angaben.entscheidung
    if entscheidung and entscheidung.art != Entscheidungsart.DOCH_VERKAUFEN:
        return f"Entschieden: {entscheidung.art}"
    if not _unentschieden(angaben):
        return None
    if angaben.zurueckgestellt:
        return WELCHES_OFFEN
    arten = {g.art for g in angaben.gruende if not deckt(entscheidung, g.art)}
    if arten:
        return f"Vorgemerkt ({', '.join(sorted(arten))}), noch nicht entschieden"
    return "Von Hand vorgemerkt, noch nicht entschieden"


def gesperrt(angaben: Sperrangaben) -> bool:
    """In keiner ISBN-Liste, keinem Paket, ohne Verkaufsweg, solange das gilt."""
    return sperrgrund(angaben) is not None


def status_mit_sperre(angaben: Sperrangaben) -> Status:
    """Der anzuzeigende Status: ein vorgemerktes Buch ohne Entscheidung ist zurückgehalten.

    Entnommen und abgegeben bleiben. Das Ergebnis nie wieder als `Sperrangaben.status`
    hineingeben, sonst gibt keine Entscheidung das Buch mehr frei.
    """
    haelt = (GESPERRT_BIS_ZUR_ENTSCHEIDUNG - {Status.ABGEGEBEN}) | {Status.OFFEN}
    if angaben.status in haelt and _unentschieden(angaben):
        return Status.ZURUECKGEHALTEN
    return angaben.status


def geltende_entscheidung(angaben: Sperrangaben) -> Entscheidungsart | None:
    """Die Entscheidung zum Buch, erst wenn kein Grund mehr offen ist."""
    if angaben.entscheidung is None or _unentschieden(angaben):
        return None
    return angaben.entscheidung.art


def urteil_zum_grund(grund: Grund, angaben: Sperrangaben) -> Entscheidung | None:
    """Die Entscheidung, wenn sie diesen Grund trägt: was bei ihm in `besondere` steht."""
    entscheidung = angaben.entscheidung
    if grund.ausloeser in angaben.offene or not deckt(entscheidung, grund.art):
        return None
    # Wer danach noch einmal vormerkt, hat noch etwas gesehen
    if grund.quelle == "hand" and grund.zeitpunkt >= entscheidung.zeitpunkt:
        return None
    return entscheidung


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


def pruefe_ereignis(
    neu: AppEreignis,
    gruende: Iterable[Grund],
    ereignisse: Iterable[AppEreignis],
    *,
    bilder: Collection[str],
    verarbeitet: Collection[str] = (),
    zurueckgehalten: bool = False,
) -> str | None:
    """Darf `neu` angenommen werden? None: ja, sonst der Ablehnungsgrund ("vorgemerkt").

    `neu` ist gegen contracts/ geprüft. `gruende`: die Zeilen in `besondere` zu seinem
    Exemplar. `ereignisse`: alle angenommenen Ereignisse, die verarbeiteten eingeschlossen.
    `besondere` allein genügt nicht: Die Entscheidungen kommen nur von hier. Fremde
    Exemplare und andere Arten stören nicht. `bilder`: `verkauf.bilder` des Exemplars.
    `verarbeitet`: Kennungen aus der Tabelle; eine verarbeitete Vormerkung zu einem Bild
    steht schon in `gruende`. `zurueckgehalten`: `verkauf.zurueckgehalten` des Exemplars.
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

    angaben = sperrangaben(
        aktueller_stand((), eigene),
        Status.OFFEN,  # der Status ändert an der Sperre nichts
        (*gruende, *gruende_von_hand(eigene)),
        geprueft=False,  # auch das nicht: Eine Zuordnung zum Paket wirkt später
    )
    # Zurückgehalten, ohne dass Gründe und Entscheidungen es erklären (Regeln 8 und 9 unter
    # „Umgestellt oder doppelt“): Das weiß nur die Pipeline. Steht noch eine Entscheidung aus,
    # ist `verkauf` dagegen einfach noch nicht so weit.
    if zurueckgehalten and not gesperrt(angaben) and not any(
            e.art == Ereignisart.ENTSCHEIDUNG_BESONDERS and e.kennung not in verarbeitet
            and e.daten.get("exemplar") == exemplar for e in zaehlen):
        angaben = replace(angaben, zurueckgestellt=True)
    return ablehnungsgrund(neu.art, neu.daten, angaben)


def angaben_geaendert(ereignisse: Iterable[Ereignis]) -> datetime | None:
    """Wann ein Mensch zuletzt etwas über das Buch gesagt hat, das eine Freigabe aufhebt.

    Eine Korrektur, die etwas erstmals oder anders nennt; ein Scan oder eine bestätigte Ausgabe,
    die vom vorigen Scan oder der vorigen Ausgabe abweicht. „Davor“ ist nach `zeitpunkt` und nur,
    was ein Mensch gesagt hat: Was die KI las oder der Katalog nannte, zählt nicht.
    """
    eigene = einmalig(ereignisse, lambda e: (e.kennung, e.feld))
    ausgaben = {e.kennung for e in eigene if e.feld == "ausgabe"}
    bisher: dict[str, object] = {}
    um = None
    for e in eigene:
        if e.feld in _NICHT_AM_BUCH:
            continue
        neu, anders = e.feld not in bisher, e.feld in bisher and bisher[e.feld] != e.wert
        bisher[e.feld] = e.wert
        # Von einer Ausgabe zählt, welche es ist; ihre Angaben sind damit bekannt
        if e.kennung in ausgaben and e.feld != "ausgabe":
            continue
        if anders or neu and e.feld not in _ERSTES_HEBT_NICHTS_AUF:
            um = e.zeitpunkt
    return um


def will_doch_verkaufen(stand: Mapping[str, Angabe], *, seit: datetime | None) -> bool:
    """Ein Mensch hat zu diesem Exemplar `doch_verkaufen` entschieden, zuletzt und jünger als
    `seit`, die letzte Änderung der Angaben."""
    urteil = stand.get("entscheidung")
    if urteil is None or not urteil.bestaetigt or seit is not None and urteil.zeitpunkt <= seit:
        return False
    entscheidung = entscheidung_aus(urteil.wert, urteil.zeitpunkt)
    return entscheidung is not None and entscheidung.art == Entscheidungsart.DOCH_VERKAUFEN


def neu_zu_entscheiden(
    ereignisse: Iterable[Ereignis], vorgemerkt: Mapping[str, datetime]
) -> frozenset[str]:
    """Die Auslöser aus `vorgemerkt`, zu denen seit dem Zuordnen niemand entschieden hat.

    `vorgemerkt`: je Auslöser, wann die Sichtung zugeordnet wurde. „Seither“ heißt beim Server
    angekommen und am Gerät getroffen: Was ohne Verbindung davor entschieden wurde, kannte die
    Vormerkung bei diesem Buch nicht.
    """
    urteile = [
        e for e in ereignisse
        if e.feld == "entscheidung" and entscheidung_aus(e.wert, e.zeitpunkt)]
    return frozenset(
        ausloeser for ausloeser, um in vorgemerkt.items()
        if not any(e.zeitpunkt > um and (e.empfangen or e.zeitpunkt) > um for e in urteile))


def _unentschieden(angaben: Sperrangaben) -> bool:
    if angaben.offene or angaben.zurueckgestellt:
        return True
    return unentschieden(
        {g.art for g in angaben.gruende},
        angaben.vorgemerkt_um, angaben.vorgemerkt_art, angaben.entscheidung,
    )


def sperrangaben(
    stand: Mapping[str, Angabe], status: Status, gruende: tuple[Grund, ...], *, geprueft: bool
) -> Sperrangaben:
    """Aus dem Stand eines Exemplars (`korrekturen.aktueller_stand`) und seinen Gründen.

    Aus dem Stand hebt nur die Sperre auf, was ein Mensch bestätigt hat. Eine Vormerkung von
    Hand zählt auch dann, wenn nur noch ihre Zeile in `besondere` das Exemplar nennt.
    """
    menschlich = {feld: a for feld, a in stand.items() if a.bestaetigt}
    marken = [(g.zeitpunkt, g.art) for g in gruende if g.quelle == "hand"]
    if vorgemerkt := stand.get("vorgemerkt"):  # sperrt, woher auch immer
        marken.append((vorgemerkt.zeitpunkt, art_der_vormerkung(vorgemerkt.wert)))
    um, art = max(marken, default=(None, Art.UNBESTIMMT))
    urteil = menschlich.get("entscheidung")
    ankauf = menschlich.get("angenommen")
    return Sperrangaben(
        status,
        tuple(gruende),
        um,
        entscheidung_aus(urteil.wert, urteil.zeitpunkt) if urteil else None,
        art,
        ankauf is not None and isinstance(ankauf.wert, bool),
        geprueft=geprueft,
    )
