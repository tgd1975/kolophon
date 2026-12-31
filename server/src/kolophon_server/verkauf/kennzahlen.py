"""Kennzahlen: die Zeilen der Pipeline in die Form der API bringen."""
from ..dienste import Dienste
from ..tabellen import lesen

_SCHRITTE = ("erfasst", "offen", "zurueckgehalten", "verkaufen", "antiquariat", "spenden",
             "entnommen", "abgegeben")


def antwort(dienste: Dienste, sammlung: str) -> dict:
    stand = dienste.ablage.stand(sammlung)["stand"]
    werte: dict[str, dict] = {}
    for z in lesen.kennzahlen(dienste.tabellen, sammlung) if stand is not None else []:
        werte.setdefault(z["kennzahl"], {})[z["gruppe"]] = z["wert"]

    def gruppen(name: str) -> dict:
        return werte.get(name, {})

    def anzahl(name: str, gruppe: str) -> int:
        return int(gruppen(name).get(gruppe) or 0)

    gescannt, angenommen = gruppen("ankauf_gescannt"), gruppen("ankauf_angenommen")
    schritte = sorted(gruppen("je_schritt"), key=lambda s: (
        _SCHRITTE.index(s) if s in _SCHRITTE else len(_SCHRITTE), s))
    return {
        "stand": stand,
        "uebrig_je_kasten": [{"kasten": k, "anzahl": anzahl("uebrig_je_kasten", k)}
                             for k in sorted(gruppen("uebrig_je_kasten"))],
        "je_schritt": [{"schritt": s, "anzahl": anzahl("je_schritt", s)} for s in schritte],
        "ankaufsquote": [
            _quote(g, anzahl("ankauf_gescannt", g), anzahl("ankauf_angenommen", g))
            for g in sorted({*gescannt, *angenommen})],
        "besondere": [
            {"art_des_werts": a, "anzahl": anzahl("besondere", a),
             "offen": anzahl("besondere_offen", a)}
            for a in sorted({*gruppen("besondere"), *gruppen("besondere_offen")})],
        "offene_pruefungen": int(sum(w or 0 for w in gruppen("offene_pruefungen").values())),
        "ki_kosten_usd": sum(w or 0 for w in gruppen("ki_kosten_usd").values()),
        "trefferquote": [{"sprache": s, "quote": q}
                         for s, q in sorted(gruppen("trefferquote").items())],
    }


def _quote(gruppe: str, gescannt: int, angenommen: int) -> dict:
    return {"gruppe": gruppe, "gescannt": gescannt, "angenommen": angenommen,
            "quote": min(angenommen / gescannt, 1.0) if gescannt else None}
