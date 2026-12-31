"""Alle Lesevorgänge einer Anfrage teilen sich eine Frist. Die App gibt nach 30 s auf, und eine
Anfrage liest mehrere Tabellen."""
import time
from contextlib import contextmanager
from contextvars import ContextVar

# Je Anfrage eine Liste für das Ende der Frist; dieselbe auch in den Fäden der Anfrage
_ANFRAGE: ContextVar[list | None] = ContextVar("anfrage", default=None)


@contextmanager
def je_anfrage():
    marke = _ANFRAGE.set([])
    try:
        yield
    finally:
        _ANFRAGE.reset(marke)


def rest(sekunden: float) -> float:
    """Was von `sekunden` für die laufende Anfrage bleibt; das erste Lesen startet die Uhr.
    Außerhalb einer Anfrage gelten sie je Lesen."""
    anfrage = _ANFRAGE.get()
    if anfrage is None:
        return sekunden
    if not anfrage:
        anfrage.append(time.monotonic() + sekunden)
    return anfrage[0] - time.monotonic()
