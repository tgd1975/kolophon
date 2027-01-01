"""Die Seite, nur für den eigenen Rechner.

Vor fremden Webseiten schützen drei Prüfungen: Der Name in `Host` muss der eigene Rechner sein,
`Origin` die eigene Seite (bei Änderungen Pflicht), und alles außer `/start` braucht den Keks mit
dem Zufallswert dieses Starts.
"""
import re
import secrets
from functools import lru_cache
from http.cookies import SimpleCookie
from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, StreamingResponse
from pydantic import BaseModel

from .betrieb import Kamerabetrieb
from .server import NichtErreichbar, ServerFehler
from .sitzung import Sitzung, SitzungsFehler

_SEITE = Path(__file__).parent / "seite"
_SHA256 = re.compile(r"[0-9a-f]{64}")
_BILDTYPEN = ("image/jpeg", "image/png", "image/webp")
_KOPFZEILEN = {
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; "
                               "img-src 'self'; connect-src 'self'; frame-ancestors 'none'; "
                               "base-uri 'none'; form-action 'none'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
}


class _Wache:
    """Reines ASGI, damit der Bildstrom ungepuffert bleibt."""

    def __init__(self, app, *, port: int, keks: str, zufall: str):
        self._app, self._keks, self._zufall = app, keks, zufall
        self._namen = {f"127.0.0.1:{port}", f"localhost:{port}"}

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            if scope["type"] == "lifespan":
                return await self._app(scope, receive, send)
            return None  # keine WebSockets

        async def sende(nachricht):
            if nachricht["type"] == "http.response.start":
                vorhanden = {n.lower() for n, _ in nachricht["headers"]}
                nachricht["headers"] = [*nachricht["headers"], *(
                    (n.lower().encode(), w.encode()) for n, w in _KOPFZEILEN.items()
                    if n.lower().encode() not in vorhanden)]
            await send(nachricht)

        if not self._darf(Request(scope)):
            return await JSONResponse(
                {"meldung": "Nicht erlaubt. Die Adresse aus dem Programm öffnen."}, 403
            )(scope, receive, sende)
        return await self._app(scope, receive, sende)

    def _darf(self, anfrage: Request) -> bool:
        host = anfrage.headers.get("host", "")
        herkunft = anfrage.headers.get("origin")
        if host not in self._namen or (herkunft is not None and herkunft != f"http://{host}"):
            return False
        if anfrage.method not in ("GET", "HEAD") and herkunft is None:
            return False
        if anfrage.url.path == "/start":
            wert = anfrage.query_params.get("zufall", "")
        else:
            keks = SimpleCookie(anfrage.headers.get("cookie", "")).get(self._keks)
            wert = keks.value if keks else ""
        return secrets.compare_digest(wert.encode(), self._zufall.encode())


class _Start(BaseModel):
    kasten: str
    raum: str | None = None


class _Klaerung(BaseModel):
    kennung: str
    wahl: str
    exemplar: str | None = None


class _Ausgabe(BaseModel):
    exemplar: str
    ausgabe: str


def create_app(sitzung: Sitzung, betrieb: Kamerabetrieb, konfig, *, port: int, zufall: str) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    keks = f"serienscan_{port}"
    app.add_middleware(_Wache, port=port, keks=keks, zufall=zufall)
    kern, rahmen, kamera = konfig["fenster"]["kern"], konfig["fenster"]["rahmen"], konfig["kamera"]
    fenster = {"kern": [kern[0] / kamera["breite"], kern[1] / kamera["hoehe"]],
               "rahmen": [rahmen[0] / kamera["breite"], rahmen[1] / kamera["hoehe"]]}

    @app.exception_handler(SitzungsFehler)
    def eingabe(anfrage, fehler: SitzungsFehler):
        return JSONResponse({"meldung": str(fehler)}, 409)

    @app.get("/start")
    def start_der_seite():
        antwort = RedirectResponse("/", status_code=303)
        antwort.set_cookie(keks, zufall, httponly=True, samesite="strict")
        return antwort

    @app.get("/")
    def seite():
        return FileResponse(_SEITE / "index.html", media_type="text/html")

    @app.get("/favicon.ico")
    def kein_symbol():
        return Response(status_code=204)

    @app.get("/seite.js")
    def skript():
        return FileResponse(_SEITE / "seite.js", media_type="text/javascript")

    @app.get("/seite.css")
    def stil():
        return FileResponse(_SEITE / "seite.css", media_type="text/css")

    @app.get("/api/stand")
    def stand():
        return {
            **sitzung.ansicht(), "fenster": fenster,
            "spiegeln": sitzung.gemerkt("spiegeln") or 0,
            "kamera": {"laeuft": betrieb.laeuft, "fehler": betrieb.fehler, "hinweis": betrieb.hinweis,
                       "liegt": betrieb.liegt},
        }

    @app.post("/api/start")
    def start(wahl: _Start):
        sitzung.waehle(wahl.kasten, wahl.raum)
        betrieb.an()
        return {}

    @app.post("/api/fertig")
    def fertig():
        betrieb.aus()
        sitzung.fertig()
        return {}

    @app.post("/api/weiter")
    def weiter():
        sitzung.weiter()
        if sitzung.phase == "scannen":
            betrieb.an()
        return {}

    @app.post("/api/kaesten")
    def kaesten():
        """Zurück zur Wahl, mit frischem Bestand."""
        betrieb.aus()
        sitzung.zur_wahl()
        sitzung.verbinde()
        return {}

    @app.post("/api/klaeren")
    def klaeren(k: _Klaerung):
        sitzung.klaere(k.kennung, k.wahl, k.exemplar)
        return {}

    @app.post("/api/ausgabe")
    def ausgabe(a: _Ausgabe):
        sitzung.waehle_ausgabe(a.exemplar, a.ausgabe)
        return {}

    @app.post("/api/spiegeln")
    def spiegeln():
        sitzung.merke("spiegeln", ((sitzung.gemerkt("spiegeln") or 0) + 1) % 4)
        return {}

    @app.post("/api/schaerfe")
    def schaerfe():
        betrieb.neu_scharfstellen()
        return {}

    @lru_cache(maxsize=256)
    def ruecken(sha256: str) -> tuple[str, bytes]:
        return sitzung.server.bild(sha256)

    @app.get("/bild/{sha256}")
    def bild(sha256: str):
        if _SHA256.fullmatch(sha256):
            try:
                typ, inhalt = ruecken(sha256)
            except (NichtErreichbar, ServerFehler):
                pass
            else:
                if typ in _BILDTYPEN:
                    return Response(inhalt, media_type=typ)
        return Response(status_code=404)

    @app.get("/kamera")
    def kamerabild():
        return StreamingResponse(betrieb.strom(), media_type="multipart/x-mixed-replace; boundary=bild")

    return app
