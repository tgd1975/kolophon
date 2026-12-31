"""Was über ein Buch gilt: Freigabe, bestätigte Ausgabe, Widmung, Impressum, Nachscan."""
import json

import nachgestellt
from hilfen import lege_buch_ab, seite, seitenbild

TITEL = "Die Schule der Nebel"


def _kennt(welt, titel):
    welt.kataloge.buecher[titel] = {"titel": titel, "autor": "Erna Erfunden", "sprache": "de"}
    return nachgestellt.isbn_zu(titel)


def _regal(welt):
    welt.lege_ab()
    welt.lauf()
    return sorted((e for e in welt.zeilen("exemplare") if e["gelesen_titel"]),
                  key=lambda e: (e["gelesen_titel"], e["exemplar"]))


def _exemplar(welt, kennung):
    return next(e for e in welt.zeilen("exemplare") if e["exemplar"] == kennung)


def _letzte(welt, tabelle, art, kennung):
    zeilen = [z for z in welt.zeilen(tabelle) if (z["art"], z["kennung"]) == (art, kennung)]
    return json.loads(max(zeilen, key=lambda z: z["nummer"])["daten"])


def _freigabe(welt, *paare, **angaben):
    return welt.ereignis("freigegeben", {"kasten": "K01", "boden": None, "exemplare": [
        {"exemplar": e, "ausgabe": a} for e, a in paare]}, **angaben)


def _andere_ausgabe(welt, ohne_isbn=False) -> str:
    """Eine Ausgabe, die nicht die Wahl der KI ist; sie steht schon in `ausgaben`."""
    vorlage = welt.zeilen("ausgaben")[0]
    andere = vorlage | {
        "ausgabe": "00000000-0000-5000-8000-00000000000b", "titel": "Ausgabe B",
        "verlag": None, "isbn": None if ohne_isbn else "9783000000027", "quelle": "openlibrary",
        "erscheinungsjahr": None, "autoren": [], "katalognummer": "B",
    }
    welt.speicher.einfuegen(welt.sammlung, "ausgaben", [andere])
    return andere["ausgabe"]


def test_freigabe_ohne_ausgabe_bestaetigt_nichts(welt):
    ziel = _regal(welt)[0]
    _freigabe(welt, (ziel["exemplar"], None))
    welt.lauf()
    assert not _exemplar(welt, ziel["exemplar"])["bestaetigt"]
    assert not welt.zeilen("korrekturen")


def test_freigabe_mit_ausgabe_bestaetigt(welt):
    ziel = _regal(welt)[0]
    _freigabe(welt, (ziel["exemplar"], ziel["ausgabe"]))
    welt.lauf()
    assert _exemplar(welt, ziel["exemplar"])["bestaetigt"]
    (korrektur,) = welt.zeilen("korrekturen")
    assert (korrektur["feld"], json.loads(korrektur["wert"])) == ("ausgabe", ziel["ausgabe"])


def test_freigabe_nennt_ein_exemplar_zweimal(welt):
    ziel = _regal(welt)[0]
    andere = _andere_ausgabe(welt)
    _freigabe(welt, (ziel["exemplar"], ziel["ausgabe"]), (ziel["exemplar"], andere),
              (ziel["exemplar"], None))
    welt.lauf()
    (korrektur,) = welt.zeilen("korrekturen")
    assert json.loads(korrektur["wert"]) == andere == _exemplar(welt, ziel["exemplar"])["ausgabe"]
    assert _letzte(welt, "rueckmeldungen", "buch", ziel["exemplar"])["ausgabe"]["titel"] == "Ausgabe B"


def test_vorgemerkt_und_von_hand_zurueckgehalten_zur_selben_zeit(welt):
    exemplar = _regal(welt)[0]["exemplar"]
    zeit = "2026-11-02T10:00:00Z"
    welt.ereignis("vorgemerkt", {"exemplar": exemplar, "art_des_werts": "persoenlich", "grund": None},
                  zeit=zeit)
    welt.ereignis("status_geaendert", {"exemplar": exemplar, "status": "zurueckgehalten"}, zeit=zeit)
    welt.ereignis("status_geaendert", {"exemplar": exemplar, "status": "entnommen"},
                  zeit="2026-11-02T11:00:00Z")
    welt.ereignis("status_geaendert", {"exemplar": exemplar, "status": "offen"},
                  zeit="2026-11-02T12:00:00Z")
    welt.lauf()
    verlauf = [(z["zeitpunkt"].hour, z["status"]) for z in welt.zeilen("statusverlauf")]
    assert len(verlauf) == len(set(verlauf))
    assert _exemplar(welt, exemplar)["status"] == "zurueckgehalten"


def test_bestaetigte_ausgabe_laesst_nichts_von_der_wahl_der_ki(welt):
    ziel = _regal(welt)[0]
    andere = _andere_ausgabe(welt, ohne_isbn=True)
    welt.ereignis("ausgabe_bestaetigt", {"exemplar": ziel["exemplar"], "ausgabe": andere})
    welt.lauf()
    daten = _letzte(welt, "aenderungen", "exemplar", ziel["exemplar"])
    assert daten["ausgabe"] == andere and daten["isbn_gescannt"] is None
    welt.ereignis("angabe_korrigiert",
                  {"exemplar": ziel["exemplar"], "feld": "band", "wert": "2"},
                  zeit="2026-11-02T11:00:00Z")
    welt.lauf()
    eigene = _exemplar(welt, ziel["exemplar"])["ausgabe"]
    (hand,) = [a for a in welt.zeilen("ausgaben") if a["ausgabe"] == eigene]
    # Aus Ausgabe B und der Korrektur, nichts aus der Wahl A
    assert (hand["quelle"], hand["titel"], hand["band"]) == ("hand", "Ausgabe B", "2")
    assert (hand["isbn"], hand["erscheinungsjahr"], hand["verlag"]) == (None, None, None)


def test_bewusst_geleertes_feld_bleibt_leer(welt):
    ziel = _regal(welt)[0]
    welt.ereignis("angabe_korrigiert", {"exemplar": ziel["exemplar"], "feld": "verlag", "wert": None})
    welt.lauf()
    welt.lauf()
    daten = _letzte(welt, "rueckmeldungen", "buch", ziel["exemplar"])
    assert daten["verlag"] is None and daten["ausgabe"]["verlag"] is None


def _buch(welt, *seiten, **angaben):
    return lege_buch_ab(welt, [
        (name, seitenbild(f"{name} {i}"), seite(**werte)) for i, (name, werte) in enumerate(seiten)
    ], **angaben)


def test_widmung_bleibt_auch_wenn_eine_neue_antwort_sie_nicht_sieht(welt):
    from dataclasses import replace

    _buch(welt, ("vorderseite", {"titel": "Gewidmet", "widmung_handschriftlich": True}))
    welt.lauf()
    welt.modell.seiten = {
        k: v | {"widmung_handschriftlich": False} for k, v in welt.modell.seiten.items()}
    prompts = dict(welt.konfig.prompts)
    prompts["seite_lesen"] = replace(prompts["seite_lesen"], version="neu")
    welt.konfig = replace(welt.konfig, prompts=prompts)
    welt.lauf(neu=True)
    assert welt.zeilen("exemplare")[0]["merkmale"] == ["widmung"]


def test_isbn_aus_dem_impressum_sucht_im_katalog_und_ist_kein_scan(welt):
    isbn = _kennt(welt, TITEL)
    _buch(welt, ("impressum", {"titel": "Falsch gelesen", "isbn_text": f"ISBN {isbn}"}))
    welt.lauf()
    (e,) = welt.zeilen("exemplare")
    assert isbn in welt.kataloge.abrufe[0]
    assert e["isbn_gescannt"] is None and e["ausgabe"]
    (vorschlag,) = welt.zeilen("vorschlaege")
    assert vorschlag["begruendung"] == "Einziger Treffer zur ISBN aus dem Impressum"


def test_nachscan_im_selben_kasten_behaelt_den_platz(welt):
    ziel = _regal(welt)[0]
    vorher = next(s for s in welt.zeilen("standorte") if s["exemplar"] == ziel["exemplar"])
    lege_buch_ab(welt, [("rueckseite", seitenbild("nach"), seite())], exemplar=ziel["exemplar"],
                 zeit="2026-11-01T12:00:00Z", kasten="K01")
    welt.lauf()
    (nachher,) = [s for s in welt.zeilen("standorte")
                  if s["exemplar"] == ziel["exemplar"] and s["gueltig_bis"] is None]
    for feld in ("kasten", "boden", "reihe", "position"):
        assert nachher[feld] == vorher[feld]


def test_nachscan_zu_unbekanntem_ziel_legt_nichts_an(welt):
    lege_buch_ab(welt, [("rueckseite", seitenbild("fremd"), seite(titel="Fremd"))],
                 exemplar="00000000-0000-4000-8000-0000000000ff")
    welt.lauf()
    assert not welt.zeilen("exemplare")


def test_aufnahme_waehrend_eines_laufs_wartet_auf_den_naechsten(welt):
    welt.lege_ab()

    def dazu(schritt):
        if schritt == "auftraege":
            welt.lege_ab(aufnahme="00000000-0000-4000-8000-0000000000bb",
                         zeit="2026-11-02T10:00:00Z")

    welt.lauf(dazu)
    assert len(welt.zeilen("aufnahmen")) == 1
    welt.lauf()
    assert len(welt.zeilen("aufnahmen")) == 2


def test_ein_lauf_setzt_den_bestand_einmal_zusammen(welt, monkeypatch):
    from kolophon_pipeline import bestand

    echt, aufrufe = bestand.zusammensetzen, []
    monkeypatch.setattr(bestand, "zusammensetzen",
                        lambda *a, **kw: aufrufe.append(1) or echt(*a, **kw))
    welt.lege_ab()
    welt.lauf()
    assert len(aufrufe) == 1
