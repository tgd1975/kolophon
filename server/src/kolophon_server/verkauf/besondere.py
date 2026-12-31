"""Besondere Bücher: je Exemplar alle Gründe, auch die schon entschiedenen."""
from ..dienste import Dienste
from ..tabellen import lesen
from . import leere_zuerst, standort

_GRUND = ("art_des_werts", "grund", "beleg", "quelle", "sicherheit")


def antwort(dienste: Dienste, sammlung: str) -> dict:
    stand = dienste.ablage.stand(sammlung)["stand"]
    if stand is None:
        return {"stand": None, "buecher": []}
    je_exemplar: dict[str, list] = {}
    zeilen = lesen.besondere(dienste.tabellen, sammlung)
    for zeile in sorted(zeilen, key=lambda z: (z["zeitpunkt"], z["quelle"], z["ausloeser"])):
        je_exemplar.setdefault(zeile["exemplar"], []).append(zeile)
    reihenfolge = sorted(je_exemplar.values(), key=lambda g: leere_zuerst(
        *(g[0][f] for f in ("kasten", "boden", "position", "exemplar"))))
    return {"stand": stand, "buecher": [_buch(gruende) for gruende in reihenfolge]}


def _buch(gruende: list[dict]) -> dict:
    erster = gruende[0]
    return {
        "exemplar": erster["exemplar"], "standort": standort(erster),
        "autoren": erster["autoren"], "titel": erster["titel"],
        "ruecken_bild": erster["ruecken_sha256"],
        "gruende": [{f: g[f] for f in _GRUND} for g in gruende],
        **_entscheidung(gruende),
    }


def _entscheidung(gruende: list[dict]) -> dict:
    """Leer, solange ein Grund unentschieden ist. Sonst zählt, was sperrt, vor dem Jüngsten."""
    if not all(g["entscheidung"] for g in gruende):
        return {"entscheidung": None, "entschieden": None, "notiz": None}
    letzter = max(gruende, key=lambda g: (g["entscheidung"] != "doch_verkaufen",
                                          g["entschieden"] or ""))
    return {f: letzter[f] for f in ("entscheidung", "entschieden", "notiz")}
