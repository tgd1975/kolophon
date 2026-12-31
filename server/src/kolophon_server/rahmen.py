"""Äußere Schicht: eine Protokollzeile je Aufruf, und kein Fehler erreicht den Webserver."""
import time
import uuid

from starlette.requests import ClientDisconnect

from . import protokoll
from .fehler import Fehler
from .tabellen import frist

_METHODEN = ("GET", "POST", "PUT", "DELETE", "PATCH", "HEAD", "OPTIONS")


class Rahmen:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        beginn = time.monotonic()
        status = None

        async def senden(nachricht):
            nonlocal status
            if nachricht["type"] == "http.response.start":
                status = nachricht["status"]
            await send(nachricht)

        try:
            with frist.je_anfrage():
                await self.app(scope, receive, senden)
        except ClientDisconnect:
            status = "abgebrochen"  # niemand wartet mehr auf eine Antwort, und nichts ist kaputt
        except Exception as fehler:
            antwort = _antwort(fehler)
            if status is None:
                await antwort(scope, receive, senden)
        finally:
            # Die Vorlage der Route statt des Pfads: Im Pfad stehen Kennungen
            route = getattr(scope.get("route"), "path", "-")
            methode = scope["method"] if scope["method"] in _METHODEN else "-"
            protokoll.log.info("%s %s %s %d ms", methode, route, status,
                               (time.monotonic() - beginn) * 1000)


def _antwort(fehler: Exception):
    # psycopg.OperationalError heißt wie andere Verbindungsfehler: später noch einmal
    if isinstance(fehler, OSError) or type(fehler).__name__ == "OperationalError":
        protokoll.log.error("nicht bereit: %s", protokoll.ort(fehler))
        return Fehler("nicht_bereit").antwort()
    vorgang = str(uuid.uuid4())
    protokoll.log.error("Vorgang %s: %s", vorgang, protokoll.ort(fehler))
    return Fehler("intern", vorgang=vorgang).antwort()
