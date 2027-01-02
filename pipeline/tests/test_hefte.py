"""Hefte ohne ISBN (#55): Was der Serien-Scan beim Zuordnen bestätigt, und was daraus folgt.

Gesendet werden nur `angabe_korrigiert` für Titel, Autoren, Reihe und Nummer, nie eine ISBN und nie
ein Scan. Titel und Namen sind erfunden.
"""
from test_gold_verkauf import _ereignis, _fragen, _gelistet, _korrigieren, _regal, _verkauf, _verpackt

ANGABEN = (("titel", "Die Uhr im Schrank"), ("autoren", ["Muster, Vera"]),
           ("reihe", "Reclams Universal-Bibliothek"), ("band", "99991"))


def _zeile(welt, tabelle, feld, wert) -> dict:
    zeile, = (z for z in welt.zeilen(tabelle) if z[feld] == wert)
    return zeile


def test_ein_zugeordnetes_heft_kommt_in_keine_isbn_liste_und_kein_paket(welt):
    buecher = _regal(welt)
    x = buecher[sorted(buecher)[0]]
    gefragt, kataloge = len(_fragen(welt)), len(welt.zeilen("katalogantworten"))
    for feld, wert in ANGABEN:
        _korrigieren(welt, x, feld, wert, 1)
    welt.lauf()

    e = _zeile(welt, "exemplare", "exemplar", x)
    assert (e["isbn_gescannt"], e["bestaetigt"]) == (None, True)
    ausgabe = _zeile(welt, "ausgaben", "ausgabe", e["ausgabe"])
    assert (ausgabe["quelle"], ausgabe["titel"], ausgabe["autoren"], ausgabe["reihe"], ausgabe["band"]) == (
        "hand", "Die Uhr im Schrank", ["Muster, Vera"], "Reclams Universal-Bibliothek", "99991")
    assert not _verkauf(welt)[x]["isbn_aus_scan"]
    assert x not in _gelistet(welt) and x not in _verpackt(welt)
    # Die Kataloge fragt niemand noch einmal; die Einordnung für den Verkaufsweg schon
    assert len(welt.zeilen("katalogantworten")) == kataloge
    assert len(_fragen(welt)) == gefragt + 1

    # Auch zum Verkaufen vorgesehen steht es in keiner ISBN-Liste: Ihm fehlt der Scan
    _ereignis(welt, "status_geaendert", {"exemplar": x, "status": "verkaufen"}, 2)
    welt.lauf()
    assert x not in _gelistet(welt) and x not in _verpackt(welt)
