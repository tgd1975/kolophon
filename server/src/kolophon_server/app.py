"""Die API. Ohne ausdrücklich genannte Art der Anmeldung entsteht keine."""
import asyncio

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException

from . import __version__
from .anmeldung import ANMELDUNGEN
from .dienste import Dienste
from .fehler import Fehler
from .rahmen import Rahmen
from .routen import ROUTER


def create_app(dienste: Dienste, *, anmeldung: str) -> FastAPI:
    if anmeldung not in ANMELDUNGEN:
        raise ValueError(f"Unbekannte Anmeldung. Möglich: {', '.join(ANMELDUNGEN)}")
    app = FastAPI(title="Kolophon", version=__version__, docs_url=None, redoc_url=None,
                  openapi_url=None, redirect_slashes=False)
    app.state.dienste = dienste
    app.state.bild_plaetze = asyncio.Semaphore(dienste.einstellungen.bilder_gleichzeitig)
    for router in ROUTER:
        app.include_router(router, prefix=dienste.einstellungen.basispfad)

    @app.exception_handler(Fehler)
    async def vertrag(request, fehler: Fehler):
        return fehler.antwort()

    @app.exception_handler(HTTPException)
    async def rahmenwerk(request, fehler: HTTPException):
        if fehler.status_code == 405:
            return Fehler("anfrage_ungueltig", status=405).antwort()
        return Fehler("nicht_gefunden").antwort()

    @app.exception_handler(RequestValidationError)
    async def pruefung(request, fehler: RequestValidationError):
        return Fehler("anfrage_ungueltig").antwort()

    app.add_middleware(Rahmen)
    return app
