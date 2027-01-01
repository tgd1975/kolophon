"""Nur ein Mensch merkt vor. Was Regeln und KI früher hinterlassen haben, hält nichts mehr zurück (#36)."""
import json

import pytest

from hilfen import lege_buch_ab, seite, seitenbild
from test_gold_verkauf import (
    _antwort, _besondere, _ereignis, _gelistet, _korrigieren, _regal, _scannen, _verkauf, _verpackt,
)


def test_weder_regel_noch_ki_noch_katalog_merkt_vor(welt):
    """Früher gesperrt: alt, „Erstausgabe möglich“, „Sammlung“, und jeder Titel mit nur einem Treffer."""
    titel = sorted({r["titel"] for b in welt.kasten for r in b["ruecken"] if r["titel"]})
    welt.modell.einordnungen[titel[0]] = _antwort(merkmale=["erstausgabe_moeglich", "sammlung"])
    buecher = _regal(welt)
    _korrigieren(welt, buecher[titel[1]], "druckjahr", 1790, 1)
    _scannen(welt, buecher)
    welt.lauf()
    assert not welt.zeilen("besondere")
    assert not any(z["zurueckgehalten"] for z in _verkauf(welt).values())
    # Der Verkaufsweg nutzt Merkmale und Jahr weiter: ansehen lassen, ohne Sperre
    ansehen = {buecher[titel[0]], buecher[titel[1]]}
    assert {_verkauf(welt)[x]["weg"] for x in ansehen} == {"antiquariat"}
    assert _gelistet(welt) == set(buecher.values()) - ansehen


def _alte_zeile(welt, exemplar, quelle, art, ausloeser) -> dict:
    """So standen die Gründe aus Regel und KI in `besondere`."""
    e, = (e for e in welt.zeilen("exemplare") if e["exemplar"] == exemplar)
    zeile = _verkauf(welt)[exemplar]
    return {
        "exemplar": exemplar, "quelle": quelle, "ausloeser": ausloeser, "art_des_werts": art,
        "zeitpunkt": welt.uhr(), "grund": "Ein alter Grund", "beleg": "Ein alter Beleg",
        "sicherheit": 0.6, "entscheidung": None, "entschieden": None, "notiz": None,
        **{n: zeile[n] for n in ("titel", "autoren", "raum", "kasten", "boden", "reihe", "position")},
        "ruecken_sha256": e["ruecken_sha256"],
    }


def _alt(welt, *zeilen):
    """Der Stand vor dem Update: die Zeilen in `besondere`, die Bücher in `verkauf` gesperrt."""
    schema = welt.sammlung.replace("-", "_")
    welt.speicher.einfuegen(schema, "besondere", list(zeilen))
    gesperrt = {z["exemplar"] for z in zeilen}
    welt.speicher.aendern(schema, "verkauf", [
        z | {"zurueckgehalten": True, "status": "zurueckgehalten", "weg": None}
        for n, z in _verkauf(welt).items() if n in gesperrt])


def _rohdaten(welt) -> tuple:
    dateien = welt.abzug()["dateien"]
    dateien.pop("stand.json")
    return dateien, welt.zeilen("ki_antworten"), welt.zeilen("aufnahmen"), welt.zeilen("ereignisse")


def test_alte_gruende_aus_regel_und_ki_halten_nach_dem_lauf_nichts_mehr_zurueck(welt):
    buecher = _regal(welt)
    _scannen(welt, buecher)
    welt.lauf()
    alle = set(buecher.values())
    a, b, c = [buecher[t] for t in sorted(buecher)[:3]]
    _alt(welt,
         _alte_zeile(welt, a, "regel", "historisch", "historisch/alter"),
         _alte_zeile(welt, a, "ki", "persoenlich", "persoenlich/ki"),
         _alte_zeile(welt, b, "ki", "bibliophil", "bibliophil/ki"),
         # Vom zweiten Exemplar übernommen, was am Gegenstück die KI gefunden hat
         _alte_zeile(welt, c, "regel", "bibliophil", f"bibliophil/zweitexemplar/{b}"))
    davor = _rohdaten(welt)

    welt.lauf()
    assert not welt.zeilen("besondere")
    assert not any(z["zurueckgehalten"] for z in _verkauf(welt).values())
    assert _gelistet(welt) == alle
    assert not [z for z in welt.zeilen("kennzahlen") if z["kennzahl"].startswith("besondere")]
    assert _rohdaten(welt) == davor

    stand = welt.abzug()
    stand["dateien"].pop("stand.json")
    welt.lauf()
    zweiter = welt.abzug()
    zweiter["dateien"].pop("stand.json")
    assert zweiter == stand


@pytest.mark.parametrize("entscheidung", ["behalten", "familie", "antiquariat"])
def test_eine_entscheidung_zu_einem_alten_grund_gilt_weiter(welt, entscheidung):
    buecher = _regal(welt)
    titel = sorted(buecher)[0]
    x = buecher[titel]
    _scannen(welt, buecher)
    welt.lauf()
    _alt(welt, _alte_zeile(welt, x, "ki", "persoenlich", "persoenlich/ki"))
    _ereignis(welt, "entscheidung_besonders", {"exemplar": x, "entscheidung": entscheidung}, 1)
    welt.lauf()
    zeile = _verkauf(welt)[x]
    assert not _besondere(welt, x)
    assert x not in _gelistet(welt) and x not in _verpackt(welt)
    erwartet = "antiquariat" if entscheidung == "antiquariat" else "entnommen"
    assert (zeile["status"], zeile["weg"], zeile["zurueckgehalten"]) == (erwartet, None, True)

    # Ohne Gründe genügt danach ein „Doch verkaufen“
    _ereignis(welt, "entscheidung_besonders",
              {"exemplar": x, "entscheidung": "doch_verkaufen", "arten": []}, 2)
    welt.lauf()
    assert x in _gelistet(welt)


def test_alte_gespeicherte_antworten_gelten_weiter(welt):
    """Frühere Prompts nannten `hinweise` und `widmung_handschriftlich`: nicht noch einmal fragen."""
    welt.lege_ab()
    lege_buch_ab(welt, [("vorderseite", seitenbild("alte Antwort"), seite(titel="Von früher"))])
    welt.lauf()
    mehr = {"buch_einordnen": ("3", {"hinweise": [{
                "art": "selten", "grund": "Kleine Auflage", "beleg": "am Rücken", "sicherheit": 0.9}]}),
            "seite_lesen": ("2", {"widmung_handschriftlich": True})}
    alt = [z | {"prompt_version": mehr[z["aufgabe"]][0],
                "rohantwort": json.dumps(json.loads(z["rohantwort"]) | mehr[z["aufgabe"]][1])}
           for z in welt.zeilen("ki_antworten") if z["aufgabe"] in mehr]
    assert {z["aufgabe"] for z in alt} == set(mehr)
    welt.speicher.aendern(welt.sammlung.replace("-", "_"), "ki_antworten", alt)
    aufrufe = len(welt.modell.aufrufe)
    davor = {t: welt.zeilen(t) for t in ("ki_antworten", "exemplare", "verkauf")}

    welt.lauf()
    assert len(welt.modell.aufrufe) == aufrufe
    assert {t: welt.zeilen(t) for t in davor} == davor
    assert not welt.zeilen("besondere")


def test_eine_neue_antwort_darf_nicht_mehr_nennen(welt):
    """Überlesen wird nur in Gespeichertem: Was das Modell jetzt antwortet, prüft das Schema streng."""
    titel = sorted({r["titel"] for b in welt.kasten for r in b["ruecken"] if r["titel"]})[0]
    welt.modell.einordnungen[titel] = _antwort() | {"hinweise": []}
    welt.lege_ab()
    welt.lauf()
    assert {z["gueltig"] for z in welt.zeilen("ki_antworten")
            if z["aufgabe"] == "buch_einordnen" and '"hinweise"' in (z["rohantwort"] or "")} == {False}
