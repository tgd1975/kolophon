from fastapi import APIRouter, Depends, Request

from .. import regale
from ..anmeldung import Zugang, zugang

router = APIRouter()


@router.get("/v1/shelves")
def regalplan(request: Request, wer: Zugang = Depends(zugang)):
    return regale.antwort(request.app.state.dienste, wer.sammlung.kennung)
