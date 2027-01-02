"""Ob ein Standort in dem Kasten liegt, den ein Scan oder eine Aufnahme nennt.

Zu welchem Exemplar ein Scan am Regal gehört, entscheidet `umstellen`.
"""
from collections.abc import Mapping


def im_kasten(ort: Mapping, genannt: Mapping) -> bool:
    """Ein fehlender Raum passt zu jedem."""
    return ort.get("kasten") == genannt.get("kasten") and (
        not genannt.get("raum") or not ort.get("raum") or ort["raum"] == genannt["raum"])
