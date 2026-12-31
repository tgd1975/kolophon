"""„Noch nicht verarbeitet“ (contracts/): die eine Stelle, an der der Server das weiß."""
from types import SimpleNamespace

import pytest

import daten

from kolophon_server.speicher import Ereignis
from kolophon_server.verkauf import ausstehend

E1, E2, E3 = (daten.kennung(n) for n in ("e1", "e2", "e3"))
B = daten.kennung("foto")


def ereignis(art, **werte):
    return daten.ereignis(art, **werte)


@pytest.mark.parametrize("art, werte, haelt", [
    ("vorgemerkt", {"exemplar": E1, "art_des_werts": "selten", "grund": None}, True),
    ("entscheidung_besonders", {"exemplar": E1, "entscheidung": "behalten"}, True),
    ("entscheidung_besonders", {"exemplar": E1, "entscheidung": "familie"}, True),
    ("entscheidung_besonders", {"exemplar": E1, "entscheidung": "antiquariat"}, True),
    ("entscheidung_besonders", {"exemplar": E1, "entscheidung": "archiv_bibliothek"}, True),
    ("entscheidung_besonders",
     {"exemplar": E1, "entscheidung": "doch_verkaufen", "arten": ["selten"]}, False),
    ("status_geaendert", {"exemplar": E1, "status": "verkaufen"}, False),
    ("status_geaendert", {"exemplar": E1, "status": "spenden"}, True),
    ("status_geaendert", {"exemplar": E1, "status": "abgegeben"}, True),
    ("ankauf_gemeldet", {"exemplar": E1, "angenommen": True}, True),
    ("paket_zugeordnet", {"exemplar": E1, "paket": "P1"}, False),
    ("angabe_korrigiert", {"exemplar": E1, "feld": "titel", "wert": "x"}, False),
    ("isbn_gescannt", {"exemplar": E1, "isbn": "9783000000010"}, False),
])
def test_welche_ereignisse(art, werte, haelt):
    assert ausstehend.haelt_zurueck(ereignis(art, **werte)) is haelt


def lies(welt, *ereignisse):
    for e in ereignisse:
        welt.speicher.ereignis_anlegen("probe-a", Ereignis(e["kennung"], e, daten.ZEIT))
    return ausstehend.lies(welt.dienste, "probe-a")


def zeile(exemplar, bilder=()):
    return {"exemplar": exemplar, "bilder": list(bilder)}


def test_exemplar_und_bild(welt):
    offen = lies(
        welt, ereignis("status_geaendert", exemplar=E1, status="spenden"),
        ereignis("vorgemerkt", bild=B, art_des_werts="selten", grund=None))
    assert offen.betrifft(zeile(E1))
    assert offen.betrifft(zeile(E2, [daten.kennung("anderes"), B]))
    assert not offen.betrifft(zeile(E3, [daten.kennung("anderes")]))


def test_verarbeitetes_zaehlt_nicht(welt):
    erstes = ereignis("vorgemerkt", exemplar=E1, art_des_werts="selten", grund=None)
    zweites = ereignis("ankauf_gemeldet", exemplar=E2, angenommen=False)
    welt.tabellen.schreibe("probe-a", "verarbeitet", {"ereignis": erstes["kennung"]})
    offen = lies(welt, erstes, zweites)
    assert not offen.betrifft(zeile(E1)) and offen.betrifft(zeile(E2))


def test_ereignisse_vor_der_tabelle(welt, monkeypatch):
    """Sonst fiele ein Ereignis durch, das zwischen beiden Abfragen angenommen wird."""
    reihenfolge = []
    echt = welt.speicher.ereignisse
    monkeypatch.setattr(welt.speicher, "ereignisse",
                        lambda *a: reihenfolge.append("speicher") or echt(*a))
    nachfotos = welt.speicher.nachfotos
    monkeypatch.setattr(welt.speicher, "nachfotos",
                        lambda *a: reihenfolge.append("nachfotos") or nachfotos(*a))
    welt.tabellen.vor_jedem_lesen = reihenfolge.append
    ausstehend.lies(welt.dienste, "probe-a")
    assert reihenfolge == ["speicher", "nachfotos", "verarbeitet"]


def test_je_sammlung(welt):
    e = ereignis("vorgemerkt", exemplar=E1, art_des_werts="selten", grund=None)
    lies(welt, e)
    andere = ausstehend.lies(SimpleNamespace(speicher=welt.speicher, tabellen=welt.tabellen),
                             "probe-b")
    assert not andere.betrifft(zeile(E1))
