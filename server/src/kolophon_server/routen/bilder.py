from fastapi import APIRouter, Depends, Request, Response

from .. import eingabe
from ..anmeldung import Zugang, zugang
from ..fehler import Fehler

router = APIRouter()


@router.get("/v1/images/{hash}")
def bild(request: Request, wer: Zugang = Depends(zugang)):
    summe = request.path_params["hash"]
    groesse = request.query_params.get("groesse", "gross")
    gefunden = None
    if eingabe.SHA256.fullmatch(summe) and groesse in ("klein", "gross", "original"):
        gefunden = request.app.state.dienste.ablage.lies_bild(wer.sammlung.kennung, summe, groesse)
    if gefunden is None:
        raise Fehler("nicht_gefunden")
    inhalt, typ = gefunden
    return Response(inhalt, media_type=typ, headers={"X-Content-Type-Options": "nosniff"})
