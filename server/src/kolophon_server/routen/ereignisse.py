from fastapi import APIRouter, Depends, Request
from fastapi.concurrency import run_in_threadpool

from .. import eingabe, ereignisse
from ..anmeldung import Zugang, zugang

router = APIRouter()


@router.post("/v1/events")
async def senden(request: Request, wer: Zugang = Depends(zugang)):
    dienste = request.app.state.dienste
    koerper = eingabe.lies_json(await eingabe.lies_koerper(
        request, dienste.grenzen.json_bytes, dienste.einstellungen))
    # Nur die Hülle: Jedes Ereignis wird einzeln geprüft, ein fehlerhaftes hält keines auf
    huelle = koerper
    if isinstance(koerper, dict) and isinstance(koerper.get("ereignisse"), list):
        huelle = {**koerper, "ereignisse": [None] * len(koerper["ereignisse"])}
    eingabe.pruefe_anfrage("api/EreignisStapel", huelle)
    ergebnisse = await run_in_threadpool(
        ereignisse.nimm_an, dienste, wer, koerper["ereignisse"])
    return {"ergebnisse": ergebnisse}
