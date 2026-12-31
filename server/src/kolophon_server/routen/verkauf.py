from fastapi import APIRouter, Depends, Request

from .. import eingabe
from ..anmeldung import Zugang, zugang
from ..fehler import Fehler
from ..verkauf import besondere, kennzahlen, listen, vorschlaege

router = APIRouter(prefix="/v1/verkauf")


def verkaufssammlung(wer: Zugang = Depends(zugang)) -> str:
    if wer.sammlung.zweck != "aufloesen":
        raise Fehler("nicht_verfuegbar")
    return wer.sammlung.kennung


@router.get("/vorschlaege")
def verkaufs_vorschlaege(request: Request, sammlung: str = Depends(verkaufssammlung)):
    limit = eingabe.zahl(request, "limit", vorgabe=100, mindestens=1, hoechstens=500)
    return vorschlaege.antwort(
        request.app.state.dienste, sammlung, request.query_params.get("ab"), limit)


@router.get("/listen")
def isbn_listen(request: Request, sammlung: str = Depends(verkaufssammlung)):
    return listen.antwort(request.app.state.dienste, sammlung)


@router.get("/besondere")
def besondere_buecher(request: Request, sammlung: str = Depends(verkaufssammlung)):
    return besondere.antwort(request.app.state.dienste, sammlung)


@router.get("/kennzahlen")
def kennzahlen_lesen(request: Request, sammlung: str = Depends(verkaufssammlung)):
    return kennzahlen.antwort(request.app.state.dienste, sammlung)
