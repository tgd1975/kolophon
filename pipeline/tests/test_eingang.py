"""Leerer Eingang, fehlende und kaputte Dateien, Metadaten."""
import io
import json
from datetime import datetime

import pytest
from PIL import Image

import kolophon_contracts as vertrag
from hilfen import Welt, lege_buch_ab, seite, seitenbild
from kolophon_pipeline import ids


def _foto_meldungen(welt):
    letzte = {}
    for z in welt.zeilen("rueckmeldungen"):
        if z["art"] == "foto":
            letzte[z["kennung"]] = json.loads(z["daten"])
    return [(d["stand"], d["meldung"]) for d in letzte.values()]


def test_leerer_eingang(welt):
    welt.lauf()
    stand = welt.stand()
    vertrag.pruefe("ablage/stand", stand)
    assert (stand["letzte_aenderung"], stand["letzte_rueckmeldung"]) == (0, 0)
    assert not any(welt.speicher.daten.values())
    assert not welt.modell.aufrufe and not welt.kataloge.abrufe
    vorher = welt.abzug()
    welt.uhr.weiter(days=1)
    welt.lauf()
    assert welt.abzug() == vorher


def test_aufnahme_wartet_auf_das_fehlende_bild(welt):
    welt.lege_ab()
    ordner = welt.ablage.ordner(welt.sammlung)
    fehlt = ordner / "bilder" / f"{ids.sha256(welt.kasten[0]['inhalt'])}.jpg"
    fehlt.unlink()
    welt.lauf()
    assert not welt.zeilen("aufnahmen") and not welt.modell.aufrufe
    meldung = welt.konfig.pipeline["meldungen"]["bild_fehlt"]
    assert _foto_meldungen(welt) == [("wartet", meldung)] * len(welt.kasten)
    fehlt.write_bytes(welt.kasten[0]["inhalt"])
    welt.lauf()
    assert [s for s, _ in _foto_meldungen(welt)] == ["verarbeitet"] * len(welt.kasten)


def test_falsche_pruefsumme_wird_abgelegt_und_gemeldet(welt):
    aufnahme = welt.lege_ab()
    ordner = welt.ablage.ordner(welt.sammlung)
    (ordner / "bilder" / f"{ids.sha256(welt.kasten[0]['inhalt'])}.jpg").write_bytes(b"anders")
    welt.lauf()
    assert (ordner / "abgelegt" / f"{aufnahme}.json").is_file()
    assert not (ordner / "eingang" / f"{aufnahme}.json").exists()
    meldung = welt.konfig.pipeline["meldungen"]["abgelegt"]
    assert _foto_meldungen(welt) == [("fehlgeschlagen", meldung)] * len(welt.kasten)


@pytest.mark.parametrize("teil", ["eingang", "ereignisse"])
@pytest.mark.parametrize("inhalt", [b"", b"{halb", b"[1]", b'{"aufnahme": 1}'])
def test_unbrauchbare_datei_haelt_den_lauf_nicht_auf(welt, teil, inhalt):
    welt.lege_ab()
    ordner = welt.ablage.ordner(welt.sammlung)
    (ordner / teil / "kaputt.json").write_bytes(inhalt)
    welt.lauf()
    assert (ordner / "abgelegt" / "kaputt.json").read_bytes() == inhalt
    assert welt.zeilen("exemplare")


def test_datei_die_kein_bild_ist_scheitert_ohne_aufruf(welt):
    lege_buch_ab(welt, [("vorderseite", b"kein Bild", None)])
    welt.lauf()
    assert not welt.modell.aufrufe
    meldung = welt.konfig.pipeline["meldungen"]["bild_unlesbar"]
    assert _foto_meldungen(welt) == [("fehlgeschlagen", meldung)]


def _ortsdaten() -> bytes:
    exif = Image.Exif()
    exif[0x8825] = {1: "N", 2: (10.0, 0.0, 0.0), 3: "E", 4: (20.0, 0.0, 0.0)}
    exif[0x010F] = "Erfundene Kamera"
    return exif.tobytes()


def _metadaten(inhalt: bytes) -> dict:
    bild = Image.open(io.BytesIO(inhalt))
    return dict(bild.getexif()) | {k: v for k, v in bild.info.items() if k in ("exif", "xmp", "comment")}


def test_ortsdaten_gehen_weder_ans_modell_noch_in_gespeicherte_bilder(tmp_path, kleiner_kasten):
    kasten = []
    for b in kleiner_kasten:
        ablage = io.BytesIO()
        with Image.open(io.BytesIO(b["inhalt"])) as bild:
            bild.save(ablage, "JPEG", quality=95, exif=_ortsdaten())
        kasten.append(b | {"inhalt": ablage.getvalue()})
    welt = Welt(tmp_path / "ablage", kasten)
    welt.lege_ab()
    foto = seitenbild("Vorderseite", exif=_ortsdaten())
    lege_buch_ab(welt, [("vorderseite", foto, seite(titel="Ein erfundenes Buch"))])
    assert _metadaten(foto)
    welt.lauf()

    bilder = [a.bild for a in welt.modell.aufrufe if a.bild]
    assert bilder and not any(map(_metadaten, bilder))
    originale = {f"{ids.sha256(b['inhalt'])}.jpg" for b in kasten} | {f"{ids.sha256(foto)}.jpg"}
    ordner = welt.ablage.ordner(welt.sammlung) / "bilder"
    # Die Originale schreibt der Server; alles andere schreibt die Pipeline
    geschrieben = [p for p in ordner.rglob("*.jpg") if p.parent != ordner or p.name not in originale]
    assert geschrieben and not any(_metadaten(p.read_bytes()) for p in geschrieben)


def test_protokoll_nennt_keine_inhalte(welt, caplog):
    caplog.set_level("DEBUG", logger="kolophon_pipeline")
    welt.lege_ab()
    welt.lauf()
    titel = [l["titel"] for l in welt.modell.ruecken.values() if l["titel"]]
    assert titel and not any(t in caplog.text for t in titel)


def test_abschluss_mit_unlesbarer_zeit_wird_je_bild_gemeldet(welt):
    aufnahme = welt.lege_ab(zeit="2026-02-30T10:00:00Z")
    welt.lauf()
    assert (welt.ablage.ordner(welt.sammlung) / "abgelegt" / f"{aufnahme}.json").is_file()
    meldung = welt.konfig.pipeline["meldungen"]["abgelegt"]
    assert _foto_meldungen(welt) == [("fehlgeschlagen", meldung)] * len(welt.kasten)
    vorher = welt.abzug()
    welt.uhr.weiter(hours=1)
    welt.lauf()
    assert welt.abzug() == vorher


# --- Stand ---

OHNE_FOLGE = ("status_geaendert", {"exemplar": "99999999-9999-4999-8999-999999999999",
                                   "status": "spenden"})


def _melde(welt):
    """Ein Ereignis, das gerade eintrifft und an nichts etwas ändert."""
    welt.ereignis(*OHNE_FOLGE, zeit=welt.uhr().isoformat().replace("+00:00", "Z"))
    return welt.uhr()


def _stand(welt):
    return datetime.fromisoformat(welt.stand()["stand"])


def test_stand_ist_der_beginn_des_laufs(welt):
    welt.lege_ab()
    spaeter = []

    def waehrend_des_laufs(schritt):
        welt.uhr.weiter(minutes=1)
        if schritt == "ereignisse":
            spaeter.append(_melde(welt))

    beginn = welt.uhr()
    welt.lauf(waehrend_des_laufs)
    assert _stand(welt) == beginn
    assert _stand(welt) < spaeter[0]


def test_ereignis_ohne_sichtbare_folge_setzt_den_stand_neu(welt):
    welt.lege_ab()
    welt.lauf()
    welt.uhr.weiter(hours=1)
    empfangen = _melde(welt)
    welt.lauf()
    assert _stand(welt) >= empfangen


def test_stand_folgt_ereignissen_eines_abgebrochenen_laufs(welt):
    welt.lege_ab()
    welt.lauf()
    welt.uhr.weiter(hours=1)
    empfangen = _melde(welt)

    def abbruch(schritt):
        if schritt == "ereignisse":
            raise RuntimeError("Abbruch")

    with pytest.raises(RuntimeError):
        welt.lauf(abbruch)
    welt.uhr.weiter(minutes=5)
    welt.lauf()
    assert _stand(welt) >= empfangen
    vorher = welt.abzug()
    welt.uhr.weiter(minutes=5)
    welt.lauf()
    assert welt.abzug() == vorher, "ohne Neues bleibt der Stand"
