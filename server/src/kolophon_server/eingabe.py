"""Körper und Abfragewerte lesen: Grenzen schon beim Lesen, dann gegen den Vertrag."""
import asyncio
import json
import math
import re

import kolophon_contracts as vertrag

from .einstellungen import Einstellungen
from .fehler import Fehler

UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
SHA256 = re.compile(r"[0-9a-f]{64}")
_HOECHSTE_TIEFE = 32


async def lies_koerper(request, grenze: int, zeiten: Einstellungen = Einstellungen()) -> bytes:
    """Bricht ab, sobald es zu viel wird oder zu lange dauert, ohne den Rest zu lesen.

    `zeiten`: aus den Einstellungen. Jedes Stück und der ganze Körper haben eine Frist, sonst hielte
    eine stockende Verbindung ihren Platz für immer. 503: Die App versucht es später noch einmal.
    """
    laenge = request.headers.get("content-length", "")
    if laenge.isdecimal() and int(laenge) > grenze:
        raise Fehler("zu_gross")
    uhr = asyncio.get_running_loop().time
    ende = uhr() + zeiten.upload_sekunden
    strom = request.stream()
    teile, groesse = [], 0
    while True:
        try:
            stueck = await asyncio.wait_for(
                anext(strom), min(zeiten.upload_stueck_sekunden, ende - uhr()))
        except StopAsyncIteration:
            return b"".join(teile)
        except TimeoutError:
            raise Fehler("nicht_bereit") from None
        groesse += len(stueck)
        if groesse > grenze:
            raise Fehler("zu_gross")
        teile.append(stueck)


def lies_json(daten: bytes):
    def keine_zahl(_):
        raise ValueError("NaN und Infinity sind kein JSON")

    def endlich(text):
        zahl = float(text)
        return zahl if math.isfinite(zahl) else keine_zahl(text)  # etwa 1e999

    try:
        wert = json.loads(daten.decode("utf-8"), parse_constant=keine_zahl, parse_float=endlich)
    except (ValueError, RecursionError):
        raise Fehler("anfrage_ungueltig") from None
    ebene = [wert]
    for _ in range(_HOECHSTE_TIEFE):
        ebene = [kind for w in ebene if isinstance(w, (dict, list))
                 for kind in (w.values() if isinstance(w, dict) else w)]
        if not ebene:
            return wert
    raise Fehler("anfrage_ungueltig")


def zeichen_in_ordnung(wert) -> bool:
    """Ohne Nullzeichen und halbe Ersatzzeichen: Beides lässt sich nicht speichern."""
    if isinstance(wert, str):
        return not any(z == "\x00" or "\ud800" <= z <= "\udfff" for z in wert)
    if isinstance(wert, dict):
        return all(map(zeichen_in_ordnung, wert)) and all(map(zeichen_in_ordnung, wert.values()))
    if isinstance(wert, list):
        return all(map(zeichen_in_ordnung, wert))
    return True


def pruefe_anfrage(name: str, wert) -> None:
    """422 mit dem Namen des Felds, nie mit seinem Wert."""
    if not zeichen_in_ordnung(wert):
        raise Fehler("anfrage_ungueltig")
    fehler = next(vertrag.validator(name).iter_errors(wert), None)
    if fehler is None:
        return
    if fehler.validator == "required":
        feld = next((f for f in fehler.validator_value if f not in fehler.instance), None)
    else:
        namen = [t for t in fehler.absolute_path if isinstance(t, str)]
        feld = namen[-1] if namen else None
    raise Fehler("anfrage_ungueltig", **({"feld": feld} if feld else {}))


def zahl(request, name: str, *, vorgabe: int, mindestens: int, hoechstens: int) -> int:
    text = request.query_params.get(name)
    if text is None:
        return vorgabe
    if not re.fullmatch(r"[0-9]{1,19}", text) or not mindestens <= int(text) <= hoechstens:
        raise Fehler("anfrage_ungueltig", feld=name)
    return int(text)
