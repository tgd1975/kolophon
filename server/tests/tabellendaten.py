"""Erfundene Zeilen, wie sie die Pipeline schreiben würde."""
import json

from daten import ZEIT, kennung


def verkauf(name="e1", **anders):
    return {
        "exemplar": kennung(name), "titel": f"Erfundener Titel {name}",
        "autoren": ["Autorin Erfunden"], "kasten": "K01", "boden": "B1", "reihe": 1, "position": 1,
        "status": "verkaufen", "weg": "verkaufen", "begruendung": "Regel 1",
        "isbn": "9783000000010", "isbn_aus_scan": True, "zurueckgehalten": False,
    } | anders


def listeneintrag(name="e1", liste=1, platz=1, **anders):
    return {
        "liste": liste, "platz": platz, "weg": "verkaufen", "exemplar": kennung(name),
        "isbn": "9783000000010", "titel": f"Erfundener Titel {name}", "kasten": "K01",
        "boden": "B1", "reihe": 1, "position": platz,
    } | anders


def grund(name="e1", quelle="regel", art="selten", **anders):
    return {
        "exemplar": kennung(name), "quelle": quelle, "ausloeser": f"{quelle}-{art}",
        "art_des_werts": art, "zeitpunkt": ZEIT, "grund": "Ein Grund", "beleg": "Ein Beleg",
        "sicherheit": 0.5, "kasten": "K01", "boden": "B1", "reihe": 1, "position": 1,
        "autoren": ["Autorin Erfunden"], "titel": f"Erfundener Titel {name}",
    } | anders


def meldung(nummer, art="boden", geloescht=False):
    inhalt = {"aufnahme": kennung("aufnahme"), "kasten": "K01", "boden": "B1", "buecher": 2,
              "unsicher": 0, "unlesbar": 0}
    return {
        "nummer": nummer, "art": art, "kennung": kennung(f"meldung{nummer}"),
        "geloescht": geloescht, "daten": None if geloescht else json.dumps(inhalt),
        "zeitpunkt": ZEIT,
    }


def aenderung(nummer, geloescht=False):
    inhalt = {
        "ausgabe": kennung("ausgabe"), "autoren": [], "uebersetzer": [], "illustratoren": [],
        "titel": "Erfunden", "originaltitel": None, "originalsprache": None, "reihe": None,
        "band": None, "verlag": None, "auflage": None, "erscheinungsjahr": None,
        "druckjahr": None, "isbn": None, "sprache": "de", "originalschreibweise": None,
        "umschrift": None, "quelle": "hand", "katalognummer": None,
    }
    return {
        "nummer": nummer, "art": "ausgabe", "kennung": kennung("ausgabe"), "geloescht": geloescht,
        "daten": None if geloescht else json.dumps(inhalt), "zeitpunkt": ZEIT,
    }


def fuelle(welt, sammlung="probe-a"):
    t = welt.tabellen
    t.schreibe(sammlung, "verkauf", verkauf("e1"), verkauf(
        "gesperrt", zurueckgehalten=True, weg=None, status="zurueckgehalten", position=2))
    t.schreibe(sammlung, "isbn_listen", listeneintrag("e1"))
    t.schreibe(sammlung, "besondere", grund("gesperrt"))
    t.schreibe(sammlung, "kennzahlen",
               {"kennzahl": "je_schritt", "gruppe": "erfasst", "wert": 2.0},
               {"kennzahl": "uebrig_je_kasten", "gruppe": "K01", "wert": 2.0},
               {"kennzahl": "besondere", "gruppe": "selten", "wert": 1.0})
    t.schreibe(sammlung, "rueckmeldungen", meldung(1))
    t.schreibe(sammlung, "aenderungen", aenderung(1))
    welt.stand(sammlung, letzte_rueckmeldung=1, letzte_aenderung=1)
