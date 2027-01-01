"""Nur ein Mensch merkt vor. Was Regeln und KI früher hinterlassen haben, hält nichts mehr zurück (#36)."""
import json

import pytest

from hilfen import lege_buch_ab, seite, seitenbild
from test_gold_verkauf import (
    _antwort, _besondere, _doch, _ereignis, _gelistet, _korrigieren, _regal, _scannen, _verkauf, _verpackt,
)
from test_zweitexemplar import _scan_am_regal, _titel


def test_weder_regel_noch_ki_noch_katalog_merkt_vor(welt):
    """Früher gesperrt: alte Bücher und jeder Titel mit nur einem Treffer."""
    titel = sorted({r["titel"] for b in welt.kasten for r in b["ruecken"] if r["titel"]})
    buecher = _regal(welt)
    _korrigieren(welt, buecher[titel[0]], "druckjahr", 1790, 1)
    _scannen(welt, buecher)
    welt.lauf()
    assert not welt.zeilen("besondere")
    assert not any(z["zurueckgehalten"] for z in _verkauf(welt).values())
    # Der Verkaufsweg nutzt das Jahr weiter: ansehen lassen, ohne Sperre
    alt = buecher[titel[0]]
    assert _verkauf(welt)[alt]["weg"] == "antiquariat"
    assert _gelistet(welt) == set(buecher.values()) - {alt}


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


def test_gruende_von_menschen_bleiben_auch_zu_unbekannten_exemplaren(welt):
    """„Verschwindet nie“ gilt auch für Exemplare, die der Lauf nicht kennt."""
    buecher = _regal(welt)
    vorlage = _alte_zeile(welt, sorted(buecher.values())[0], "ki", "persoenlich", "persoenlich/ki")
    fort, zweites = "00000000-0000-4000-8000-0000000000f1", "00000000-0000-4000-8000-0000000000f2"
    von_hand = vorlage | {"exemplar": fort, "quelle": "hand", "ausloeser": "eine-vormerkung"}
    uebernommen = vorlage | {
        "exemplar": zweites, "quelle": "regel", "ausloeser": f"persoenlich/zweitexemplar/{fort}"}
    welt.speicher.einfuegen(welt.sammlung.replace("-", "_"), "besondere",
                            [von_hand, uebernommen, vorlage | {"exemplar": zweites}])
    for _ in range(2):
        welt.lauf()
        assert sorted(welt.zeilen("besondere"), key=lambda z: z["exemplar"]) == [von_hand, uebernommen]


def test_ein_alter_grund_der_ki_geht_die_vormerkung_am_selben_buch_bleibt(welt):
    buecher = _regal(welt)
    x = buecher[sorted(buecher)[0]]
    _scannen(welt, buecher)
    _ereignis(welt, "vorgemerkt", {"exemplar": x, "art_des_werts": "persoenlich", "grund": None}, 1)
    welt.lauf()
    (von_hand,) = _besondere(welt, x)
    _alt(welt, _alte_zeile(welt, x, "ki", "persoenlich", "persoenlich/ki"),
         _alte_zeile(welt, x, "ki", "bibliophil", "bibliophil/ki"))

    welt.lauf()
    assert _besondere(welt, x) == [von_hand]
    assert _verkauf(welt)[x]["zurueckgehalten"] and x not in _gelistet(welt)
    # Die alten Arten sind fort: Die Freigabe nennt nur noch die von Hand
    _doch(welt, x, 2, "persoenlich")
    welt.lauf()
    assert x in _gelistet(welt)


def test_das_zweite_bleibt_gesperrt_wenn_das_ohne_angabe_vorgemerkte_freigegeben_ist(welt):
    titel = _titel(welt)
    a = _regal(welt)[titel]
    _ereignis(welt, "vorgemerkt", {"exemplar": a, "art_des_werts": "unbestimmt", "grund": None}, 0)
    b = _scan_am_regal(welt, titel, 1)
    (grund,) = _besondere(welt, b)
    assert (grund["quelle"], grund["art_des_werts"]) == ("regel", "unbestimmt")

    _doch(welt, a, 2, "unbestimmt")
    welt.lauf()
    welt.lauf()
    assert not _verkauf(welt)[a]["zurueckgehalten"]
    assert _besondere(welt, b) == [grund] and _verkauf(welt)[b]["zurueckgehalten"]


def test_das_zweite_bleibt_gesperrt_auch_wenn_das_gegenstueck_nur_entschieden_war(welt):
    """Am Gegenstück steht kein Grund, an dem sich „unbestimmt“ festhalten könnte."""
    titel = _titel(welt)
    a = _regal(welt)[titel]
    _ereignis(welt, "entscheidung_besonders", {"exemplar": a, "entscheidung": "behalten"}, 0)
    b = _scan_am_regal(welt, titel, 1)
    welt.lauf()
    (grund,) = _besondere(welt, b)
    assert grund["art_des_werts"] == "unbestimmt" and not _besondere(welt, a)

    _doch(welt, a, 2)
    welt.lauf()
    assert not _verkauf(welt)[a]["zurueckgehalten"]
    assert _besondere(welt, b) == [grund] and _verkauf(welt)[b]["zurueckgehalten"]


def test_ausnahme_ein_freigegebenes_zweites_exemplar_wird_wieder_gesperrt(welt):
    """Am Gegenstück hält nur noch die Entscheidung zu einem alten Grund der KI: Dessen Art ist nicht
    mehr bekannt, und die alte Freigabe am zweiten deckt „unbestimmt“ nicht (contracts/)."""
    titel = _titel(welt)
    a = _regal(welt)[titel]
    b = _scan_am_regal(welt, titel, 1)
    _alt(welt, _alte_zeile(welt, a, "ki", "persoenlich", "persoenlich/ki"),
         _alte_zeile(welt, b, "regel", "persoenlich", f"persoenlich/zweitexemplar/{a}"))
    _ereignis(welt, "entscheidung_besonders", {"exemplar": a, "entscheidung": "behalten"}, 2)
    _doch(welt, b, 3, "persoenlich")

    welt.lauf()
    (grund,) = _besondere(welt, b)
    assert (grund["ausloeser"], grund["entscheidung"]) == (f"unbestimmt/zweitexemplar/{a}", None)
    assert _verkauf(welt)[b]["zurueckgehalten"]


def _wie_von_frueher(welt, frueher: dict) -> None:
    """Ersetzt die gespeicherten Antworten durch solche früherer Prompts: `{Aufgabe: (Version, mehr)}`.

    Erst entfernen: Die Prompt-Version gehört zum Schlüssel, sonst blieben die heutigen daneben.
    """
    schema = welt.sammlung.replace("-", "_")
    heutige = [z for z in welt.zeilen("ki_antworten") if z["aufgabe"] in frueher]
    assert {z["aufgabe"] for z in heutige} == set(frueher)
    welt.speicher.loeschen(schema, "ki_antworten", heutige)
    welt.speicher.aendern(schema, "ki_antworten", [
        z | {"prompt_version": frueher[z["aufgabe"]][0],
             "rohantwort": json.dumps(json.loads(z["rohantwort"]) | frueher[z["aufgabe"]][1])}
        for z in heutige])


def test_alte_gespeicherte_antworten_gelten_weiter(welt):
    """Frühere Prompts nannten `hinweise` und `widmung_handschriftlich`: nicht noch einmal fragen."""
    welt.lege_ab()
    lege_buch_ab(welt, [("vorderseite", seitenbild("alte Antwort"), seite(titel="Von früher"))])
    welt.lauf()
    _wie_von_frueher(welt, {
        "buch_einordnen": ("3", {"hinweise": [{
            "art": "selten", "grund": "Kleine Auflage", "beleg": "am Rücken", "sicherheit": 0.9}]}),
        "seite_lesen": ("2", {"widmung_handschriftlich": True})})
    aufrufe = len(welt.modell.aufrufe)
    davor = {t: welt.zeilen(t) for t in ("ki_antworten", "exemplare", "verkauf")}

    welt.lauf()
    assert len(welt.modell.aufrufe) == aufrufe
    assert {t: welt.zeilen(t) for t in davor} == davor
    assert not welt.zeilen("besondere")


def test_sammlung_und_erstausgabe_in_alten_antworten_wirken_nicht_mehr(welt):
    """Die Antwort gilt weiter, die beiden Merkmale werden überlesen: Das Buch geht den gewöhnlichen Weg."""
    buecher = _regal(welt)
    _wie_von_frueher(welt, {"buch_einordnen": ("3", {"merkmale": ["sammlung", "erstausgabe_moeglich"]})})
    aufrufe = len(welt.modell.aufrufe)
    gespeichert = welt.zeilen("ki_antworten")

    _scannen(welt, buecher)
    welt.lauf()
    assert len(welt.modell.aufrufe) == aufrufe and welt.zeilen("ki_antworten") == gespeichert
    assert all(e["merkmale"] == [] for e in welt.zeilen("exemplare"))
    assert {_verkauf(welt)[x]["weg"] for x in buecher.values()} == {"verkaufen"}
    assert _gelistet(welt) == set(buecher.values())


def test_eine_neue_antwort_darf_nicht_mehr_nennen(welt):
    """Überlesen wird nur in Gespeichertem: Was das Modell jetzt antwortet, prüft das Schema streng."""
    titel = sorted({r["titel"] for b in welt.kasten for r in b["ruecken"] if r["titel"]})[0]
    andere = sorted({r["titel"] for b in welt.kasten for r in b["ruecken"] if r["titel"]})[1]
    welt.modell.einordnungen[titel] = _antwort() | {"hinweise": []}
    welt.modell.einordnungen[andere] = _antwort(merkmale=["sammlung"])
    welt.lege_ab()
    welt.lauf()
    for unbekannt in ('"hinweise"', '"sammlung"'):
        assert {z["gueltig"] for z in welt.zeilen("ki_antworten")
                if z["aufgabe"] == "buch_einordnen" and unbekannt in (z["rohantwort"] or "")} == {False}
