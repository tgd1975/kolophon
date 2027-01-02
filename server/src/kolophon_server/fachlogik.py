"""Der einzige Weg zu den Regeln aus core/. Hier steht keine eigene Regel."""
from kolophon_core.besondere import Grund
from kolophon_core.ereignisse import AppEreignis
from kolophon_core.isbn import isbn13
from kolophon_core.regalplan import REGAL_ARTEN
from kolophon_core.regalplan import ablehnungsgrund as _plan_ablehnung
from kolophon_core.regalplan import regalplan as _regalplan
from kolophon_core.sperre import pruefe_ereignis
from kolophon_core.status import Status, passt_zum_zweck

from . import zeit


def isbn_gueltig(isbn: str) -> bool:
    return isbn13(isbn) == isbn


def status_passt_zum_zweck(status: str, zweck: str) -> bool:
    return passt_zum_zweck(Status(status), zweck)


def regalplan(angenommene: list[dict]) -> list[dict]:
    """Die geltenden Regale in der Form der Antwort."""
    zeitpunkte = {e["kennung"]: e["zeitpunkt"] for e in angenommene}  # wie gesendet
    return [dict(r.daten) | {"zeitpunkt": zeitpunkte[r.ereignis.kennung], "kaesten": list(r.kaesten)}
            for r in _regalplan(map(_app_ereignis, angenommene))]


def plan_ablehnung(ereignis: dict, angenommene: list[dict]) -> str | None:
    """None heißt annehmen."""
    return _plan_ablehnung(_app_ereignis(ereignis), map(_app_ereignis, angenommene))


def ablehnungsgrund(ereignis: dict, *, gruende: list[dict], angenommene: list[dict],
                    bilder: list[str], verarbeitet) -> str | None:
    """None heißt annehmen. `gruende` sind Zeilen aus `besondere` zum Exemplar,
    `angenommene` alle angenommenen Ereignisse, `bilder` die aus `verkauf.bilder`."""
    return pruefe_ereignis(
        _app_ereignis(ereignis), [_grund(zeile) for zeile in gruende],
        [_app_ereignis(e) for e in angenommene], bilder=bilder, verarbeitet=verarbeitet)


def _app_ereignis(e: dict) -> AppEreignis:
    return AppEreignis(kennung=e["kennung"], geraet=e["geraet"],
                       zeitpunkt=zeit.lies(e["zeitpunkt"]), art=e["art"], daten=e["daten"])


def _grund(zeile: dict) -> Grund:
    return Grund(
        art=zeile["art_des_werts"], zeitpunkt=zeit.lies(zeile["zeitpunkt"]),
        quelle=zeile["quelle"], ausloeser=zeile["ausloeser"], grund=zeile["grund"],
        beleg=zeile["beleg"], sicherheit=zeile["sicherheit"])
