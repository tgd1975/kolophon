"""Ordner zur Pipeline: Eine sichtbare Datei ist vollständig."""
import os

import jsonschema
import pytest

import daten

from kolophon_server.ablage import Ablage
from kolophon_server.fehler import Fehler

SHA = daten.pruefsumme(b"inhalt")


@pytest.fixture
def ablage(tmp_path):
    neu = Ablage(tmp_path)
    neu.lege_an("probe-a")
    return neu


def dateien(ablage):
    return sorted(str(p.relative_to(ablage.wurzel)) for p in ablage.wurzel.rglob("*") if p.is_file())


def test_ordner_wie_das_schema(ablage):
    assert sorted(p.name for p in (ablage.wurzel / "probe_a").iterdir()) == [
        "bilder", "eingang", "ereignisse"]
    ablage.lege_an("probe-a")


def test_erst_fertig_dann_sichtbar(ablage, monkeypatch):
    gesehen = []
    echt = os.replace

    def merke(von, nach):
        gesehen.append((os.path.basename(von), open(von, "rb").read(), os.path.exists(nach)))
        echt(von, nach)

    monkeypatch.setattr(os, "replace", merke)
    ablage.schreibe_bild("probe-a", SHA, "jpg", b"inhalt")
    [(halb, inhalt, ziel_da)] = gesehen
    assert halb.startswith(".") and halb.endswith(".tmp")
    assert inhalt == b"inhalt" and not ziel_da
    assert dateien(ablage) == [f"probe_a/bilder/{SHA}.jpg"]
    ablage.schreibe_bild("probe-a", SHA, "jpg", b"inhalt")
    assert len(gesehen) == 1, "Gleiches wird nicht noch einmal geschrieben"


def test_abbruch_hinterlaesst_nichts_sichtbares(ablage, monkeypatch):
    def weg(*a):
        raise OSError("Platte voll")

    monkeypatch.setattr(os, "replace", weg)
    with pytest.raises(OSError):
        ablage.schreibe_bild("probe-a", SHA, "jpg", b"inhalt")
    assert dateien(ablage) == []


def test_halbe_datei_wird_ersetzt(ablage):
    (ablage.wurzel / "probe_a" / "bilder" / f"{SHA}.jpg").write_bytes(b"inh")
    ablage.schreibe_bild("probe-a", SHA, "jpg", b"inhalt")
    assert ablage.lies_bild("probe-a", SHA, "original") == (b"inhalt", "image/jpeg")


def test_groessen(ablage):
    assert ablage.lies_bild("probe-a", SHA, "klein") is None
    klein = ablage.wurzel / "probe_a" / "bilder" / "klein"
    klein.mkdir()
    (klein / f"{SHA}.jpg").write_bytes(b"k")
    assert ablage.lies_bild("probe-a", SHA, "klein") == (b"k", "image/jpeg")
    assert ablage.lies_bild("probe-a", SHA, "gross") is None
    assert ablage.lies_bild("probe-a", SHA, "original") is None


def test_dateien_passen_zum_vertrag(ablage):
    with pytest.raises(jsonschema.ValidationError):
        ablage.schreibe_ereignis("probe-a", daten.kennung("x"), {"empfangen": daten.ZEIT})
    with pytest.raises(jsonschema.ValidationError):
        ablage.schreibe_abschluss("probe-a", daten.kennung("x"), {})
    assert dateien(ablage) == []


def test_ohne_freien_platz_wird_nichts_geschrieben(tmp_path):
    ablage = Ablage(tmp_path, mindestens_frei=10**18)
    ablage.lege_an("probe-a")
    with pytest.raises(Fehler) as fehler:
        ablage.schreibe_bild("probe-a", "a" * 64, "jpg", b"x")
    assert fehler.value.code == "nicht_bereit"
    assert list((tmp_path / "probe_a" / "bilder").iterdir()) == []


def test_schon_gespeichertes_braucht_keinen_platz(tmp_path):
    Ablage(tmp_path).schreibe_bild("probe-a", "a" * 64, "jpg", b"x")
    Ablage(tmp_path, mindestens_frei=10**18).schreibe_bild("probe-a", "a" * 64, "jpg", b"x")
