"""Kennungen, die aus dem Inhalt folgen: Ein zweiter Lauf erzeugt dieselben."""
import hashlib
import json
import uuid

_RAUM = uuid.uuid5(uuid.NAMESPACE_URL, "https://kolophon.invalid/pipeline")


def kennung(*teile: object) -> str:
    return str(uuid.uuid5(_RAUM, kanonisch([str(t) for t in teile])))


def kanonisch(wert: object) -> str:
    """JSON in genau einer Schreibweise, zum Vergleichen und für Prüfsummen."""
    return json.dumps(wert, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def sha256(daten: bytes | str) -> str:
    return hashlib.sha256(daten.encode() if isinstance(daten, str) else daten).hexdigest()
