"""Der einzige Weg zu den Regeln aus core/. Hier steht keine eigene Regel."""
from kolophon_core.besondere import Grund
from kolophon_core.ereignisse import REGAL_ARTEN, AppEreignis
from kolophon_core.isbn import isbn13
from kolophon_core.regalplan import regalplan as _regalplan
from kolophon_core.regalplan import stimmig as plan_stimmig
from kolophon_core.regalplan import vergebene_kennungen
from kolophon_core.sperre import pruefe_ereignis
from kolophon_core.status import Status, passt_zum_zweck

from . import zeit


def isbn_gueltig(isbn: str) -> bool:
    return isbn13(isbn) == isbn


def status_passt_zum_zweck(status: str, zweck: str) -> bool:
    return passt_zum_zweck(Status(status), zweck)


def regalplan(angenommene: list[dict]) -> dict:
    """Der geltende Plan und alle je vergebenen Kennungen, in der Form der Antwort."""
    zeitpunkte = {e["kennung"]: e["zeitpunkt"] for e in angenommene}  # wie gesendet
    ereignisse = [_app_ereignis(e) for e in angenommene]
    return {
        "regale": [dict(r.daten) | {"zeitpunkt": zeitpunkte[r.ereignis.kennung], "kaesten": list(r.kaesten)}
                   for r in _regalplan(ereignisse)],
        "vergeben": [{"kasten": kasten, "boeden": list(boeden)}
                     for kasten, boeden in vergebene_kennungen(ereignisse).items()],
    }


def ablehnungsgrund(ereignis: dict, *, gruende: list[dict], angenommene: list[dict],
                    bilder: list[str], verarbeitet, zurueckgehalten: bool = False) -> str | None:
    """None heißt annehmen. `gruende` sind Zeilen aus `besondere` zum Exemplar,
    `angenommene` alle angenommenen Ereignisse, `bilder` die aus `verkauf.bilder`,
    `zurueckgehalten` das aus `verkauf`."""
    return pruefe_ereignis(
        _app_ereignis(ereignis), [_grund(zeile) for zeile in gruende],
        [_app_ereignis(e) for e in angenommene], bilder=bilder, verarbeitet=verarbeitet,
        zurueckgehalten=zurueckgehalten)


def _app_ereignis(e: dict) -> AppEreignis:
    return AppEreignis(kennung=e["kennung"], geraet=e["geraet"],
                       zeitpunkt=zeit.lies(e["zeitpunkt"]), art=e["art"], daten=e["daten"])


def _grund(zeile: dict) -> Grund:
    return Grund(
        art=zeile["art_des_werts"], zeitpunkt=zeit.lies(zeile["zeitpunkt"]),
        quelle=zeile["quelle"], ausloeser=zeile["ausloeser"], grund=zeile["grund"],
        beleg=zeile["beleg"], sicherheit=zeile["sicherheit"])
