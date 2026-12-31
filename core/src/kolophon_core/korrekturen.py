"""Aktueller Stand eines Exemplars aus KI-Angaben und Ereignissen (Entscheidung 0005)."""
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime

Wert = str | int | float | bool | tuple | None


def _mit_zeitzone(zeitpunkt: datetime) -> None:
    if zeitpunkt.utcoffset() is None:
        raise ValueError("Zeitpunkte brauchen eine Zeitzone")


@dataclass(frozen=True)
class Ereignis:
    """Eine Änderung durch einen Menschen. Sie gilt als bestätigt."""

    kennung: str
    geraet: str
    zeitpunkt: datetime
    feld: str
    wert: Wert
    empfangen: datetime | None = None  # beim Server, Spalte `ereignisse.empfangen`

    def __post_init__(self):
        _mit_zeitzone(self.zeitpunkt)
        if self.empfangen is not None:
            _mit_zeitzone(self.empfangen)


@dataclass(frozen=True)
class KiAngabe:
    kennung: str
    zeitpunkt: datetime
    feld: str
    wert: Wert

    def __post_init__(self):
        _mit_zeitzone(self.zeitpunkt)


@dataclass(frozen=True)
class Angabe:
    """Was derzeit für ein Feld gilt und woher es kommt."""

    wert: Wert
    bestaetigt: bool
    zeitpunkt: datetime
    kennung: str


def einmalig(eintraege: Iterable, schluessel=lambda e: e.kennung) -> list:
    """Jeden Schlüssel einmal, nach Zeitpunkt und Kennung geordnet."""
    je_schluessel = {}
    for eintrag in sorted(eintraege, key=lambda e: (e.zeitpunkt, e.kennung, repr(e))):
        je_schluessel.setdefault(schluessel(eintrag), eintrag)
    return list(je_schluessel.values())


def aktueller_stand(
    ki_angaben: Iterable[KiAngabe], ereignisse: Iterable[Ereignis]
) -> dict[str, Angabe]:
    """Je Feld die jüngste Änderung; Bestätigtes schlägt die KI, auch wenn sie später kommt.

    Alle Eingaben gehören zu einem Exemplar. Den Status liefert `status.status_verlauf`,
    weil dort nicht jeder Wechsel erlaubt ist.
    """
    stand: dict[str, Angabe] = {}
    for bestaetigt, eintraege in ((False, ki_angaben), (True, ereignisse)):
        # Eine KI-Antwort oder eine bestätigte Ausgabe liefert mehrere Felder
        for e in einmalig(eintraege, lambda e: (e.kennung, e.feld)):
            stand[e.feld] = Angabe(e.wert, bestaetigt, e.zeitpunkt, e.kennung)
    return stand
