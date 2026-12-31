"""Vorgemerkte Bücher: gemeldet, gesperrt und erst nach einer Entscheidung frei."""
import json

from kolophon_pipeline import ids
from kolophon_pipeline.vorbereiten import fuer_modell


def _regal(welt):
    welt.lege_ab()
    welt.lauf()
    return sorted((e for e in welt.zeilen("exemplare") if e["gelesen_titel"]),
                  key=lambda e: (e["gelesen_titel"], e["exemplar"]))


def _letzte(welt, tabelle, art, kennung):
    zeilen = [z for z in welt.zeilen(tabelle) if (z["art"], z["kennung"]) == (art, kennung)]
    z = max(zeilen, key=lambda z: z["nummer"])
    return None if z["geloescht"] else json.loads(z["daten"])


def _exemplar(welt, kennung):
    return _letzte(welt, "aenderungen", "exemplar", kennung)


def _vormerken(welt, zeit="2026-11-02T10:00:00Z", **ziel):
    return welt.ereignis("vorgemerkt", ziel | {"art_des_werts": "persoenlich", "grund": None}, zeit=zeit)


def test_offene_vormerkung_wird_gemeldet_und_nach_erledigung_geloescht(welt):
    from dataclasses import replace

    welt.lege_ab()
    erstes = ids.sha256(fuer_modell(welt.kasten[0]["inhalt"], welt.konfig))
    funde = welt.modell.finden[erstes]
    welt.modell.finden[erstes] = {"buchruecken": []}
    welt.lauf()
    bild = next(z["bild"] for z in welt.zeilen("fotos") if z["reihenfolge"] == 1)
    kennung = _vormerken(welt, bild=bild)
    welt.lauf()
    assert _letzte(welt, "rueckmeldungen", "vormerkung", kennung)["bild"] == bild

    welt.modell.finden[erstes] = funde
    prompts = dict(welt.konfig.prompts)
    prompts["buchruecken_finden"] = replace(prompts["buchruecken_finden"], version="neu")
    welt.konfig = replace(welt.konfig, prompts=prompts)
    welt.lauf(neu=True)
    assert _letzte(welt, "rueckmeldungen", "vormerkung", kennung) is None
    assert any(e["status"] == "zurueckgehalten" for e in welt.zeilen("exemplare"))


def test_punkt_im_bild_trifft_nur_dieses_buch(welt):
    ziel = _regal(welt)[0]
    zeile = next(z for z in welt.zeilen("buchruecken") if z["buchruecken"] == ziel["buchruecken"][0])
    _vormerken(welt, bild=zeile["bild"], punkt={"x": zeile["x"] + zeile["breite"] / 2,
                                                "y": zeile["y"] + zeile["hoehe"] / 2})
    welt.lauf()
    gesperrt = [e["exemplar"] for e in welt.zeilen("exemplare") if e["status"] == "zurueckgehalten"]
    assert gesperrt == [ziel["exemplar"]]


def test_entscheidung_gilt_erst_ohne_offenen_grund(welt):
    exemplar = _regal(welt)[0]["exemplar"]
    _vormerken(welt, exemplar=exemplar)
    welt.lauf()
    assert (_exemplar(welt, exemplar)["vorgemerkt"], _exemplar(welt, exemplar)["entscheidung"]) == (True, None)

    welt.ereignis("entscheidung_besonders", {"exemplar": exemplar, "entscheidung": "behalten"},
                  zeit="2026-11-02T11:00:00Z")
    welt.lauf()
    assert _exemplar(welt, exemplar)["entscheidung"] == "behalten"

    _vormerken(welt, exemplar=exemplar, zeit="2026-11-02T12:00:00Z")
    welt.lauf()
    daten = _exemplar(welt, exemplar)
    # Entschieden ist es nicht mehr; was schon entnommen ist, bleibt so
    assert (daten["vorgemerkt"], daten["entscheidung"], daten["status"]) == (True, None, "entnommen")


def test_vorgemerktes_buch_bekommt_kein_paket(welt):
    erstes, zweites = (e["exemplar"] for e in _regal(welt)[:2])
    for exemplar in (erstes, zweites):
        welt.ereignis("status_geaendert", {"exemplar": exemplar, "status": "verkaufen"},
                      zeit="2026-11-02T09:00:00Z")
        welt.ereignis("paket_zugeordnet", {"exemplar": exemplar, "paket": "P01"},
                      zeit="2026-11-02T09:30:00Z")
    welt.lauf()
    assert [_exemplar(welt, x)["paket"] for x in (erstes, zweites)] == ["P01", "P01"]
    _vormerken(welt, exemplar=erstes)
    welt.lauf()
    assert [_exemplar(welt, x)["paket"] for x in (erstes, zweites)] == [None, "P01"]
