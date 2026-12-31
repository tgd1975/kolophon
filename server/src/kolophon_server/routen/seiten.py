from fastapi import APIRouter, Depends, Request

from .. import eingabe, seiten
from ..anmeldung import Zugang, zugang

router = APIRouter()


def _seite(request: Request, wer: Zugang, tabelle: str, letzte: str) -> dict:
    nach = eingabe.zahl(request, "since", vorgabe=0, mindestens=0, hoechstens=2**63 - 1)
    limit = eingabe.zahl(request, "limit", vorgabe=100, mindestens=1, hoechstens=500)
    return seiten.seite(request.app.state.dienste, wer.sammlung.kennung, tabelle, letzte,
                        nach, limit)


@router.get("/v1/results")
def rueckmeldungen(request: Request, wer: Zugang = Depends(zugang)):
    return _seite(request, wer, "rueckmeldungen", "letzte_rueckmeldung")


@router.get("/v1/changes")
def aenderungen(request: Request, wer: Zugang = Depends(zugang)):
    return _seite(request, wer, "aenderungen", "letzte_aenderung")
