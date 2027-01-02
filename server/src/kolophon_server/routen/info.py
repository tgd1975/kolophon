from dataclasses import asdict

from fastapi import APIRouter, Depends, Request

from .. import __version__
from ..anmeldung import Zugang, zugang

router = APIRouter()


@router.get("/v1/info")
def info(request: Request, wer: Zugang = Depends(zugang)):
    dienste = request.app.state.dienste
    faehigkeiten = ["captures", "results", "changes", "events", "images", "shelves"]
    if wer.sammlung.zweck == "aufloesen":
        faehigkeiten.append("verkauf")
    return {
        "backend": dienste.einstellungen.backend,
        "version": __version__,
        "api": "v1",
        "mindestversion_app": dienste.einstellungen.mindestversion_app,
        "faehigkeiten": faehigkeiten,
        "sammlung": asdict(wer.sammlung),
        **dienste.ablage.stand(wer.sammlung.kennung),
        "grenzen": asdict(dienste.grenzen),
    }
