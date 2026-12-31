"""Protokoll des Servers: Aufruf, Status, Dauer. Nie Werte, Köpfe, Meldungen oder Schlüssel."""
import logging
import traceback
from pathlib import Path

log = logging.getLogger("kolophon_server")


def richte_ein() -> None:
    logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(levelname)s %(message)s")
    log.setLevel(logging.INFO)


def ort(fehler: BaseException) -> str:
    """Art und Stelle eines Fehlers ohne seine Meldung."""
    stellen = traceback.extract_tb(fehler.__traceback__)
    if not stellen:
        return type(fehler).__name__
    stelle = stellen[-1]
    return f"{type(fehler).__name__} {Path(stelle.filename).name}:{stelle.lineno} {stelle.name}"
