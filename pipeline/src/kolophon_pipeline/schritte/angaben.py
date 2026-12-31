"""Werte in der Form, die die API verlangt: null statt leer, höchstens 500 Zeichen."""
import re

_SPRACHE = re.compile(r"[a-z]{2,3}")
_SCHRIFT = re.compile(r"[A-Z][a-z]{3}")


def text(wert, hoechstens: int = 500) -> str | None:
    return wert.strip()[:hoechstens].strip() or None if isinstance(wert, str) else None


def texte(werte) -> list[str]:
    return [t for t in map(text, werte or ()) if t]


def sprache(wert) -> str | None:
    return wert if isinstance(wert, str) and _SPRACHE.fullmatch(wert) else None


def schrift(wert) -> str | None:
    return wert if isinstance(wert, str) and _SCHRIFT.fullmatch(wert) else None


def standort(ort: dict) -> dict:
    return {
        "raum": text(ort.get("raum")), "kasten": ort["kasten"], "boden": ort.get("boden"),
        "reihe": ort.get("reihe"), "position": ort.get("position"),
    }
