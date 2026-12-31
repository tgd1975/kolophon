from fastapi import APIRouter, Depends, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse

from .. import aufnahmen, eingabe
from ..anmeldung import Zugang, zugang
from ..fehler import Fehler

router = APIRouter()


def _aufnahme(request: Request) -> str:
    wert = request.path_params["aufnahme"]
    if not eingabe.UUID.fullmatch(wert):
        raise Fehler("nicht_gefunden")
    return wert


async def _koerper(request: Request, schema: str) -> dict:
    dienste = request.app.state.dienste
    koerper = eingabe.lies_json(await eingabe.lies_koerper(
        request, dienste.grenzen.json_bytes, dienste.einstellungen))
    eingabe.pruefe_anfrage(schema, koerper)
    return koerper


@router.post("/v1/captures")
async def anlegen(request: Request, wer: Zugang = Depends(zugang)):
    koerper = await _koerper(request, "api/AufnahmeAnlegen")
    status, stand = await run_in_threadpool(
        aufnahmen.anlegen, request.app.state.dienste, wer, koerper)
    return JSONResponse(stand, status_code=status)


@router.get("/v1/captures/{aufnahme}")
def stand(request: Request, wer: Zugang = Depends(zugang)):
    dienste = request.app.state.dienste
    return aufnahmen.stand(dienste, wer, aufnahmen.finde(dienste, wer, _aufnahme(request)))


@router.put("/v1/captures/{aufnahme}/bilder/{bild}")
async def bild_hochladen(request: Request, wer: Zugang = Depends(zugang)):
    dienste = request.app.state.dienste
    aufnahme = _aufnahme(request)
    bild = request.path_params["bild"]
    if not eingabe.UUID.fullmatch(bild):
        raise Fehler("anfrage_ungueltig", feld="bild")
    summe = request.headers.get("X-Kolophon-SHA256", "")
    if not eingabe.SHA256.fullmatch(summe):
        raise Fehler("anfrage_ungueltig", feld="X-Kolophon-SHA256")
    # Erst wenn ein Platz frei ist, wird gelesen: So liegen nur wenige Bilder im Speicher
    async with request.app.state.bild_plaetze:
        daten = await eingabe.lies_koerper(
            request, dienste.grenzen.bild_bytes, dienste.einstellungen)
        status = await run_in_threadpool(
            aufnahmen.speichere_bild, dienste, wer, aufnahme, bild, summe, daten)
    return JSONResponse({"bild": bild, "sha256": summe}, status_code=status)


@router.post("/v1/captures/{aufnahme}/abschluss")
async def abschliessen(request: Request, wer: Zugang = Depends(zugang)):
    aufnahme = _aufnahme(request)
    koerper = await _koerper(request, "api/AufnahmeAbschluss")
    return await run_in_threadpool(
        aufnahmen.abschliessen, request.app.state.dienste, wer, aufnahme, koerper)
