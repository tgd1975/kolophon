"""Einzelne Bücher, Scans am Regal und was ein Mensch dazu sagt."""
import json
from dataclasses import replace

import pytest

from hilfen import lege_buch_ab, seite, seitenbild
import nachgestellt
from kolophon_pipeline import bestand
from kolophon_pipeline.schritte import silber

ISBN = "9783000000010"


def _aenderung(welt, art, kennung):
    """Was die App zuletzt zu diesem Eintrag bekommt."""
    zeilen = [z for z in welt.zeilen("aenderungen") if (z["art"], z["kennung"]) == (art, kennung)]
    return json.loads(max(zeilen, key=lambda z: z["nummer"])["daten"])


def _buchmeldung(welt, exemplar):
    zeilen = [z for z in welt.zeilen("rueckmeldungen")
              if (z["art"], z["kennung"]) == ("buch", exemplar)]
    return json.loads(max(zeilen, key=lambda z: z["nummer"])["daten"])


def _kennt(welt, titel):
    """Der nachgestellte Katalog bekommt ein weiteres Buch."""
    welt.kataloge.buecher[titel] = {"titel": titel, "autor": "Erna Erfunden", "sprache": "de"}
    return nachgestellt.isbn_zu(titel)


def _ein_buch(welt, titel="Die Schule der Nebel", *, barcode=True, **angaben):
    isbn = _kennt(welt, titel)
    aufnahme = lege_buch_ab(welt, [
        ("vorderseite", seitenbild("vorne " + titel), seite(titel=titel, sprache="de")),
        ("rueckseite", seitenbild("hinten " + titel), seite(titel="Werbetext")),
        ("impressum", seitenbild("impressum " + titel),
         seite(titel=titel, autoren=["Erna Erfunden"], auflage="2. Auflage", sprache="de")),
    ], barcode=isbn if barcode else None, **angaben)
    return aufnahme, isbn


def test_einzelnes_buch_mit_barcode(welt):
    aufnahme, isbn = _ein_buch(welt)
    welt.lauf()
    (e,) = welt.zeilen("exemplare")
    assert (e["aufnahme"], e["isbn_gescannt"], e["erkennung"]) == (aufnahme, isbn, "sicher")
    assert e["buchruecken"] == [] and e["ruecken_sha256"] is None
    (ausgabe,) = [a for a in welt.zeilen("ausgaben") if a["ausgabe"] == e["ausgabe"]]
    assert ausgabe["isbn"] == isbn
    # Ein einziger Treffer zur gescannten ISBN braucht keine Wahl durch das Modell
    assert {a.aufgabe for a in welt.modell.aufrufe} == {"seite_lesen", "buch_einordnen"}
    assert isbn in welt.kataloge.abrufe[0]
    assert _aenderung(welt, "exemplar", e["exemplar"])["isbn_gescannt"] == isbn
    # Das Impressum geht vor dem Werbetext der Rückseite
    assert _buchmeldung(welt, e["exemplar"])["titel"] == "Die Schule der Nebel"
    welt.lauf()
    assert len(welt.zeilen("exemplare")) == 1


def test_handschriftliche_widmung_steht_in_den_merkmalen(welt):
    lege_buch_ab(welt, [("vorderseite", seitenbild("mit Widmung"),
                         seite(titel="Gewidmet", widmung_handschriftlich=True))])
    welt.lauf()
    (e,) = welt.zeilen("exemplare")
    assert e["merkmale"] == ["widmung"]


def test_nachscan_legt_kein_zweites_exemplar_an(welt):
    _ein_buch(welt, barcode=False)
    welt.lauf()
    (vorher,) = welt.zeilen("exemplare")
    assert vorher["isbn_gescannt"] is None
    isbn = nachgestellt.isbn_zu("Die Schule der Nebel")
    lege_buch_ab(welt, [("rueckseite", seitenbild("nachgescannt"), seite())], barcode=isbn,
                 exemplar=vorher["exemplar"], zeit="2026-11-01T12:00:00Z", kasten="K02")
    welt.lauf()
    (nachher,) = welt.zeilen("exemplare")
    assert (nachher["exemplar"], nachher["isbn_gescannt"]) == (vorher["exemplar"], isbn)
    orte = sorted(welt.zeilen("standorte"), key=lambda s: s["gueltig_von"])
    assert [s["kasten"] for s in orte] == ["K01", "K02"]
    assert orte[0]["gueltig_bis"] == orte[1]["gueltig_von"] and orte[1]["gueltig_bis"] is None


def test_nachscan_zu_einem_nur_gescannten_buch_bleibt(welt):
    isbn = _kennt(welt, "Nur gescannt")
    welt.ereignis("isbn_gescannt",
                  {"isbn": isbn, "standort": {"raum": "Keller", "kasten": "K09", "boden": "B3"}})
    welt.lauf()
    (vorher,) = welt.zeilen("exemplare")
    aufnahme = lege_buch_ab(welt, [("vorderseite", seitenbild("mit Zueignung"),
                                    seite(titel="Gewidmet", widmung_handschriftlich=True))],
                            exemplar=vorher["exemplar"], zeit="2026-11-03T12:00:00Z", kasten="K09")
    welt.lauf()
    welt.lauf()
    (e,) = welt.zeilen("exemplare")
    assert (e["exemplar"], e["aufnahme"], e["isbn_gescannt"]) == (vorher["exemplar"], aufnahme, isbn)
    assert e["merkmale"] == ["widmung"]
    assert _buchmeldung(welt, e["exemplar"])["titel"] == "Gewidmet"
    # Der Nachscan nennt nur den Kasten: Boden und Raum vom Scan bleiben
    assert [(s["raum"], s["kasten"], s["boden"]) for s in welt.zeilen("standorte")] == [
        ("Keller", "K09", "B3")]
    stand = welt.abzug()
    welt.lauf()
    assert welt.abzug() == stand


def test_ein_barcode_vom_nachscan_gilt_vor_dem_frueheren_scan(welt):
    isbn = _kennt(welt, "Nur gescannt")
    welt.ereignis("isbn_gescannt",
                  {"isbn": isbn, "standort": {"raum": None, "kasten": "K09", "boden": None}})
    welt.lauf()
    (vorher,) = welt.zeilen("exemplare")
    richtig = _kennt(welt, "Doch ein anderes")
    lege_buch_ab(welt, [("rueckseite", seitenbild("anderer Barcode"), seite())], barcode=richtig,
                 exemplar=vorher["exemplar"], zeit="2026-11-03T12:00:00Z", kasten="K09")
    welt.lauf()
    (e,) = welt.zeilen("exemplare")
    assert (e["exemplar"], e["isbn_gescannt"]) == (vorher["exemplar"], richtig)
    (ausgabe,) = [a for a in welt.zeilen("ausgaben") if a["ausgabe"] == e["ausgabe"]]
    assert ausgabe["isbn"] == richtig


def _regal(welt):
    welt.lege_ab()
    welt.lauf()
    return sorted((e for e in welt.zeilen("exemplare") if e["gelesen_titel"]),
                  key=lambda e: e["gelesen_titel"])


def test_isbn_scan_am_regal_gehoert_zum_buch_mit_dieser_isbn(welt):
    exemplare = _regal(welt)
    ziel = exemplare[0]
    isbn = nachgestellt.isbn_zu(ziel["gelesen_titel"])
    welt.ereignis("isbn_gescannt",
                  {"isbn": isbn, "standort": {"raum": None, "kasten": "K01", "boden": None}})
    welt.lauf()
    nachher = {e["exemplar"]: e for e in welt.zeilen("exemplare")}
    assert len(nachher) == len(welt.zeilen("standorte"))
    gescannt = [e for e in nachher.values() if e["isbn_gescannt"] == isbn]
    assert [e["gelesen_titel"] for e in gescannt] == [ziel["gelesen_titel"]]


def test_isbn_scan_ohne_passendes_buch_legt_eines_an_und_nur_einmal(welt):
    vorher = len(_regal(welt))
    isbn = _kennt(welt, "Nur gescannt")
    welt.ereignis("isbn_gescannt",
                  {"isbn": isbn, "standort": {"raum": None, "kasten": "K09", "boden": None}})
    welt.lauf()
    welt.lauf()
    neue = [e for e in welt.zeilen("exemplare") if e["isbn_gescannt"] == isbn]
    assert len(neue) == 1 and neue[0]["aufnahme"] is None and neue[0]["erkennung"] == "sicher"
    assert len([e for e in welt.zeilen("exemplare") if e["gelesen_titel"]]) == vorher


def test_bestaetigte_angaben_ueberschreibt_kein_neues_ergebnis(welt):
    ziel = _regal(welt)[0]
    exemplar, alt = ziel["exemplar"], ziel["gelesen_titel"]
    welt.ereignis("angabe_korrigiert",
                  {"exemplar": exemplar, "feld": "titel", "wert": "Richtiger Titel"})
    welt.lauf()
    assert _buchmeldung(welt, exemplar)["titel"] == "Richtiger Titel"
    ausgabe = _aenderung(welt, "exemplar", exemplar)["ausgabe"]

    # Ein neuer Prompt liest denselben Rücken anders
    for sha, lesung in welt.modell.ruecken.items():
        if lesung["titel"] == alt:
            welt.modell.ruecken[sha] = lesung | {"titel": "Ganz anders gelesen"}
    prompts = dict(welt.konfig.prompts)
    prompts["ruecken_lesen"] = replace(prompts["ruecken_lesen"], version="neu")
    welt.konfig = replace(welt.konfig, prompts=prompts)
    welt.uhr.weiter(days=1)
    welt.lauf(neu=True)

    (nachher,) = [e for e in welt.zeilen("exemplare") if e["exemplar"] == exemplar]
    assert nachher["gelesen_titel"] == "Ganz anders gelesen", "die KI-Angabe selbst ist neu"
    assert nachher["bestaetigt"] and nachher["ausgabe"] == ausgabe
    assert _buchmeldung(welt, exemplar)["titel"] == "Richtiger Titel"
    (eigene,) = [a for a in welt.zeilen("ausgaben") if a["ausgabe"] == ausgabe]
    assert (eigene["quelle"], eigene["titel"]) == ("hand", "Richtiger Titel")
    assert len(welt.zeilen("exemplare")) == len({e["exemplar"] for e in welt.zeilen("exemplare")})


def test_korrigierte_isbn_verwirft_den_scan(welt):
    _, isbn = _ein_buch(welt)
    welt.lauf()
    (e,) = welt.zeilen("exemplare")
    welt.ereignis("angabe_korrigiert", {"exemplar": e["exemplar"], "feld": "isbn", "wert": None},
                  zeit="2026-11-02T10:00:00Z")
    welt.lauf()
    (e,) = welt.zeilen("exemplare")
    assert e["isbn_gescannt"] is None
    assert _aenderung(welt, "exemplar", e["exemplar"])["isbn_gescannt"] is None


def test_status_von_hand_gilt_und_steht_im_verlauf(welt):
    exemplar = _regal(welt)[0]["exemplar"]
    kennung = welt.ereignis("status_geaendert", {"exemplar": exemplar, "status": "spenden"})
    welt.lauf()
    (e,) = [e for e in welt.zeilen("exemplare") if e["exemplar"] == exemplar]
    assert e["status"] == "spenden"
    (wechsel,) = welt.zeilen("statusverlauf")
    assert (wechsel["status"], wechsel["ereignis"]) == ("spenden", kennung)
    assert _aenderung(welt, "exemplar", exemplar)["status"] == "spenden"
    assert [z["ereignis"] for z in welt.zeilen("ereignisse")] == [kennung]
    # Gold Verkauf hat es berücksichtigt
    assert [z["ereignis"] for z in welt.zeilen("verarbeitet")] == [kennung]


def test_vorgemerktes_buch_ist_zurueckgehalten(welt):
    exemplar = _regal(welt)[0]["exemplar"]
    welt.ereignis("paket_zugeordnet", {"exemplar": exemplar, "paket": "P01"}, zeit="2026-11-02T09:00:00Z")
    welt.lauf()
    assert _aenderung(welt, "exemplar", exemplar)["paket"] == "P01"
    welt.ereignis("vorgemerkt", {"exemplar": exemplar, "art_des_werts": "persoenlich", "grund": "Erbstück"})
    welt.lauf()
    daten = _aenderung(welt, "exemplar", exemplar)
    assert (daten["status"], daten["vorgemerkt"], daten["paket"]) == ("zurueckgehalten", True, None)
    assert [z["status"] for z in welt.zeilen("statusverlauf")] == ["zurueckgehalten"]


def test_vormerkung_auf_noch_unbekanntem_bild_bleibt_offen(welt):
    welt.lege_ab()
    welt.lauf(modell=None)
    bild = welt.zeilen("fotos")[0]["bild"]
    welt.ereignis("vorgemerkt", {"bild": bild, "punkt": {"x": 0.02, "y": 0.5},
                                 "art_des_werts": "persoenlich", "grund": None})
    welt.lauf()
    # Der Punkt liegt am linken Rand: Gesperrt ist genau das Buch dort
    getroffen = {z["buchruecken"] for z in welt.zeilen("buchruecken") if z["bild"] == bild
                 and z["x"] <= 0.02 <= z["x"] + z["breite"] and z["y"] <= 0.5 <= z["y"] + z["hoehe"]}
    soll = {e["exemplar"] for e in welt.zeilen("exemplare") if getroffen & set(e["buchruecken"])}
    vorgemerkt = {e["exemplar"] for e in welt.zeilen("exemplare") if e["status"] == "zurueckgehalten"}
    assert len(soll) == 1 and vorgemerkt == soll, "die Vormerkung trifft, sobald das Bild gelesen ist"


def test_ereignis_zu_unbekanntem_exemplar_wartet(welt):
    welt.lege_ab()
    fremd = "00000000-0000-4000-8000-0000000000ff"
    welt.ereignis("status_geaendert", {"exemplar": fremd, "status": "spenden"})
    welt.lauf()
    assert len(welt.zeilen("ereignisse")) == 1
    assert fremd not in {e["exemplar"] for e in welt.zeilen("exemplare")}


def test_stand_der_katalogabfrage_je_exemplar(welt):
    welt.lege_ab()
    welt.lauf(abruf=None)
    b = bestand.zusammensetzen(welt.kontext())
    mit_titel = {n for n, e in b.exemplare.items() if e.gelesen.get("titel")}
    assert mit_titel and b.katalog_offen() == mit_titel
    assert all(e["katalogtreffer"] is None for e in welt.zeilen("exemplare"))
    welt.lauf()
    b = bestand.zusammensetzen(welt.kontext())
    assert not b.katalog_offen()
    assert {e.wahl.abfrage for n, e in b.exemplare.items() if n in mit_titel} == {"beantwortet"}

    ohne = replace(welt.konfig, kataloge={**welt.konfig.kataloge, "reihenfolge": {"standard": []}})
    welt.konfig = ohne
    b = bestand.zusammensetzen(welt.kontext())
    assert {e.wahl.abfrage for n, e in b.exemplare.items() if n in mit_titel} == {"keine_quelle"}


def test_datenpruefung_haelt_ein_exemplar_ohne_standort_auf(welt):
    welt.lege_ab()
    welt.lauf()
    b = bestand.zusammensetzen(welt.kontext())
    silber.pruefen(b)
    e = next(iter(b.exemplare.values()))
    e.orte = []
    with pytest.raises(silber.Datenfehler, match=e.kennung):
        silber.pruefen(b)


def test_eine_korrektur_steht_in_silber(welt):
    exemplar = _regal(welt)[0]["exemplar"]
    kennung = welt.ereignis("angabe_korrigiert",
                            {"exemplar": exemplar, "feld": "titel", "wert": "Richtiger Titel"})
    welt.lauf()
    (zeile,) = welt.zeilen("korrekturen")
    assert (zeile["ereignis"], zeile["exemplar"], zeile["feld"], zeile["wert"]) == (
        kennung, exemplar, "titel", '"Richtiger Titel"')
