"""Ein Ordner mit Fotos wird zu Aufnahmen, wie der Server sie schreibt."""
import io
import json
import os

import kolophon_contracts as vertrag
import pytest
from kolophon_server.bild import Bildfehler, pruefe_bild
from PIL import Image

from conftest import SAMMLUNG, jpeg, lege
from kolophon_pipeline import ids


def abschluesse(welt) -> dict:
    """Die Abschlussdateien je Kasten."""
    dateien = [json.loads(welt.ablage.lesen(SAMMLUNG, f"eingang/{n}"))
               for n in welt.ablage.dateien(SAMMLUNG, "eingang")]
    return {d["standort"]["kasten"]: d for d in dateien}


def nur_aufnehmen(welt):
    """Ohne Pipeline: Es geht nur darum, was abgelegt wird."""
    welt.lauf = lambda sammlung: 0


def test_einlesen_schreibt_aufnahmen_wie_der_server(welt, testkasten):
    assert welt.befehl("einlesen", testkasten[0]) == 0
    (datei,) = abschluesse(welt).values()
    vertrag.pruefe("ablage/abschluss", datei)
    assert (datei["art"], datei["standort"], datei["anzahl"]) == ("kasten", {"kasten": "K01"}, 6)
    # Der nächste Boden beginnt vor dem ersten Foto aus B2
    assert [b.get("naechster_boden", False) for b in datei["bilder"]] == [False] * 3 + [True, False, False]
    assert all("bewegung" not in b for b in datei["bilder"])
    for b in datei["bilder"]:
        inhalt = welt.ablage.lesen(SAMMLUNG, b["datei"])
        assert b["datei"] == f"bilder/{ids.sha256(inhalt)}.jpg" and ids.sha256(inhalt) == b["sha256"]
        pruefe_bild(inhalt, welt.konfig.grenzen.bild_pixel)
    assert welt.laeufe == 1 and welt.aufrufe


def test_der_testkasten_kommt_als_zwei_boeden_an(welt, testkasten):
    welt.befehl("einlesen", testkasten[0])
    boeden = {s["boden"] for s in welt.zeilen("standorte")}
    buecher = {(b["boden"], r["exemplar"]) for b in testkasten[1] for r in b["ruecken"] if not r["rest"]}
    assert boeden == {"B1", "B2"}
    assert len(welt.zeilen("exemplare")) == len(buecher)


def test_jeder_ordner_mit_fotos_ist_ein_regalboden_nach_namen_geordnet(welt, tmp_path):
    nur_aufnehmen(welt)
    ordner = tmp_path / "fotos"
    farben = {"foto10.jpg": (10, 10, 10), "foto2.jpg": (20, 20, 20), "foto1.jpg": (30, 30, 30)}
    for name, farbe in farben.items():
        lege(ordner, f"flur-1/{name}", jpeg(farbe))
    lege(ordner, "flur-2/a.JPG", jpeg((90, 90, 90)))
    lege(ordner, "flur-2/.DS_Store", b"egal")
    assert welt.befehl("einlesen", ordner) == 0
    dateien = abschluesse(welt)
    assert set(dateien) == {"flur-1", "flur-2"}
    assert {(d["art"], d["standort"]["boden"]) for d in dateien.values()} == {("regalfoto", "B1")}
    rot = [Image.open(io.BytesIO(welt.ablage.lesen(SAMMLUNG, b["datei"]))).getpixel((0, 0))[0]
           for b in dateien["flur-1"]["bilder"]]
    assert rot == sorted(rot, reverse=True)  # foto1, foto2, foto10


def mit_ort(format: str) -> bytes:
    """Hochkant gehalten (Ausrichtung 6) und mit Ortsdaten."""
    exif = Image.Exif()
    exif[0x0112] = 6
    gps = exif.get_ifd(0x8825)
    gps[1], gps[2] = "N", (1.0, 2.0, 3.0)
    puffer = io.BytesIO()
    Image.new("RGB", (60, 40), (1, 2, 3)).save(puffer, format, exif=exif)
    return puffer.getvalue()


@pytest.mark.parametrize("format,endung", [("JPEG", "jpg"), ("PNG", "png"), ("WEBP", "webp")])
def test_ortsdaten_werden_entfernt_und_die_ausrichtung_bleibt(welt, tmp_path, format, endung):
    nur_aufnehmen(welt)
    original = mit_ort(format)
    with pytest.raises(Bildfehler, match="ortsdaten_enthalten"):
        pruefe_bild(original, 10**8)
    pfad = lege(tmp_path / "fotos", f"K01/eins.{endung}", original)
    assert welt.befehl("einlesen", tmp_path / "fotos") == 0
    (bild,) = abschluesse(welt)["K01"]["bilder"]
    gespeichert = welt.ablage.lesen(SAMMLUNG, bild["datei"])
    assert bild["datei"].endswith(f".{endung}")
    art = pruefe_bild(gespeichert, 10**8)
    assert (art.breite, art.hoehe) == (40, 60)
    assert not Image.open(io.BytesIO(gespeichert)).getexif()
    assert pfad.read_bytes() == original  # das Original bleibt, wie es ist


def test_heic_wird_verstaendlich_abgelehnt_und_nichts_geschrieben(welt, tmp_path, capsys):
    ordner = tmp_path / "fotos"
    lege(ordner, "K01/gut.jpg", jpeg())
    lege(ordner, "K02/IMG_1.HEIC", b"\x00\x00\x00\x18ftypheic\x00\x00\x00\x00mif1heic")
    assert welt.befehl("einlesen", ordner) == 2
    meldung = capsys.readouterr().err
    assert "IMG_1.HEIC" in meldung and "HEIC" in meldung and "JPEG" in meldung
    assert not welt.dateien() and not welt.aufrufe and not welt.fragen


@pytest.mark.parametrize("dateien,hinweis", [
    ({"K01/notiz.txt": b"text"}, "notiz.txt"),
    ({"K01/kaputt.jpg": b"\xff\xd8\xff\x00"}, "kaputt.jpg"),
    ({"lose.jpg": jpeg(), "K01/a.jpg": jpeg((1, 1, 1))}, "lose.jpg"),
    ({"Küche/a.jpg": jpeg()}, "Küche"),
    ({"K01/a.jpg": jpeg(), "K01/B1/b.jpg": jpeg((1, 1, 1))}, "K01"),
    ({"K01/oben/a.jpg": jpeg()}, "oben"),
    ({"K01/B1/a.jpg": jpeg(), "K01/B3/b.jpg": jpeg((1, 1, 1))}, "K01"),
    ({"K01/a.jpg": jpeg(), "K02/b.jpg": jpeg()}, "zweimal"),
    ({}, "keine Fotos"),
])
def test_was_nicht_passt_wird_abgelehnt_bevor_etwas_geschrieben_wird(
        welt, tmp_path, capsys, dateien, hinweis):
    ordner = tmp_path / "fotos"
    ordner.mkdir()
    for pfad, inhalt in dateien.items():
        lege(ordner, pfad, inhalt)
    assert welt.befehl("einlesen", ordner) == 2
    assert hinweis in capsys.readouterr().err
    assert not welt.dateien() and not welt.aufrufe


def test_zu_grosse_bilder_werden_abgelehnt(welt, tmp_path, capsys):
    lege(tmp_path / "fotos", "K01/riesig.jpg", jpeg(maße=(8000, 8000)))
    assert welt.befehl("einlesen", tmp_path / "fotos") == 2
    assert "riesig.jpg" in capsys.readouterr().err


def test_zweites_einlesen_legt_nichts_doppelt_an(welt, testkasten):
    welt.befehl("einlesen", testkasten[0])
    vorher, aufrufe = welt.dateien(), len(welt.aufrufe)
    zeilen = {t: welt.zeilen(t) for t in ("aufnahmen", "fotos", "buchruecken", "exemplare")}
    # Auch wenn die Dateien inzwischen kopiert wurden und ein neues Datum tragen
    for datei in testkasten[0].rglob("*.jpg"):
        os.utime(datei, (1_600_000_000, 1_600_000_000))
    assert welt.befehl("einlesen", testkasten[0]) == 0
    assert welt.dateien() == vorher and len(welt.aufrufe) == aufrufe
    assert {t: welt.zeilen(t) for t in zeilen} == zeilen


@pytest.mark.parametrize("aendern", ["dazu", "umbenannt"])
def test_ein_veraenderter_ordner_wird_nicht_ein_zweites_mal_gezaehlt(welt, tmp_path, capsys, aendern):
    nur_aufnehmen(welt)
    ordner = tmp_path / "fotos"
    lege(ordner, "K01/a.jpg", jpeg())
    assert welt.befehl("einlesen", ordner) == 0
    vorher = welt.dateien()
    if aendern == "dazu":
        lege(ordner, "K01/b.jpg", jpeg((1, 1, 1)))
    else:
        (ordner / "K01").rename(ordner / "K09")
    assert welt.befehl("einlesen", ordner) == 2
    assert "schon" in capsys.readouterr().err
    assert welt.dateien() == vorher


def test_ein_neuer_ordner_kommt_dazu(welt, tmp_path):
    nur_aufnehmen(welt)
    ordner = tmp_path / "fotos"
    lege(ordner, "K01/a.jpg", jpeg())
    welt.befehl("einlesen", ordner)
    lege(ordner, "K02/b.jpg", jpeg((1, 1, 1)))
    assert welt.befehl("einlesen", ordner) == 0
    assert set(abschluesse(welt)) == {"K01", "K02"}
