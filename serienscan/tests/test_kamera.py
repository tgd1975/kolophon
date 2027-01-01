"""Welche Kamera, und die einmal eingestellte Schärfe. Ohne Gerät."""
import time

import cv2
import numpy as np
import pytest

from kolophon_serienscan.kamera import KeineKamera, Neuestes, kameras, waehle
from kolophon_serienscan.schaerfe import Schaerfe, feinheit
from kunstkamera import Kunstkamera


def sys_ordner(tmp_path, *geraete):
    for nummer, name, index in geraete:
        ordner = tmp_path / f"video{nummer}"
        ordner.mkdir()
        (ordner / "name").write_text(name + "\n")
        (ordner / "index").write_text(f"{index}\n")
    return tmp_path


def test_nur_die_bildgeraete_in_der_reihenfolge(tmp_path):
    wurzel = sys_ordner(tmp_path, (10, "Zehn", 0), (2, "Zwei", 0), (3, "Zwei", 1))
    assert kameras(wurzel) == [(2, "Zwei"), (10, "Zehn")]


def test_die_eingebaute_wird_nie_genommen(konfig):
    einstellung = konfig["kamera"]
    assert waehle([(0, "Integrated Camera"), (4, "USB Cam"), (6, "Logitech StreamCam")], einstellung)[0] == 6
    assert waehle([(0, "Integrated Camera"), (4, "USB Cam")], einstellung)[0] == 4
    with pytest.raises(KeineKamera):
        waehle([(0, "Integrated Camera")], einstellung)


def test_neuestes_haelt_das_juengste_bild_und_merkt_das_ende():
    quelle = Kunstkamera()
    strom = Neuestes(quelle)
    ende = time.monotonic() + 2
    while strom.nummer < 3 and time.monotonic() < ende:
        time.sleep(0.01)
    assert strom.nummer >= 3 and strom.bild.shape == (1080, 1920, 3)
    strom.ende()
    assert quelle.zu and strom.aus


RAHMEN = (0.75, 0.75)


def neue_schaerfe(konfig, quelle, gemerkt, merke):
    return Schaerfe(quelle, konfig["schaerfe"], RAHMEN, gemerkt, merke)


def test_scharfgestellt_wird_nur_im_rahmen(konfig):
    aussen = MUSTER.copy()
    aussen[270:810, 480:1440] = 120  # Struktur nur am Rand
    assert np.nanmax(feinheit(aussen, (0.5, 0.5), konfig["schaerfe"])) < 1
    assert np.nanmax(feinheit(aussen, RAHMEN, konfig["schaerfe"])) > 1


MUSTER = np.random.default_rng(1).integers(40, 200, (135, 240)).astype(np.uint8)
MUSTER = cv2.resize(MUSTER, (1920, 1080), interpolation=cv2.INTER_NEAREST)


def bei(fokus, ziel):
    """Je weiter das Objektiv vom Ziel steht, desto unschärfer."""
    return cv2.GaussianBlur(MUSTER, (0, 0), 0.3 + abs(fokus - ziel) / 8)


def stelle_ein(schaerfe, quelle, ziel, isbn=None, start=0.0):
    jetzt = start
    for _ in range(2000):
        jetzt += 0.05
        schaerfe.schritt(bei(quelle.fokus, ziel), None, jetzt)
        if not schaerfe.sucht:
            return jetzt
    raise AssertionError("findet kein Ende")


def test_stellt_einmal_ein_und_merkt_erst_nach_einer_lesung(konfig):
    quelle, gemerkt = Kunstkamera(), []
    schaerfe = neue_schaerfe(konfig, quelle, None, gemerkt.append)
    assert schaerfe.sucht and quelle.werte[cv2.CAP_PROP_AUTOFOCUS] == 0
    jetzt = stelle_ein(schaerfe, quelle, 60)
    assert abs(quelle.fokus - 60) <= 6 and gemerkt == []
    schaerfe.schritt(bei(quelle.fokus, 60), "9783000000003", jetzt + 0.1)
    assert gemerkt == [quelle.fokus] and not schaerfe.vorlaeufig
    schaerfe.schritt(bei(quelle.fokus, 60), None, jetzt + 100)
    assert not schaerfe.sucht  # danach wird nie mehr von selbst gesucht


def test_ohne_lesung_wird_noch_einmal_gesucht(konfig):
    quelle = Kunstkamera()
    schaerfe = neue_schaerfe(konfig, quelle, None, lambda wert: None)
    jetzt = stelle_ein(schaerfe, quelle, 60)
    schaerfe.schritt(bei(quelle.fokus, 60), None, jetzt + konfig["schaerfe"]["probe_sekunden"] + 1)
    assert schaerfe.sucht


def test_gemerktes_wird_uebernommen(konfig):
    quelle = Kunstkamera()
    schaerfe = neue_schaerfe(konfig, quelle, 75, lambda wert: None)
    assert not schaerfe.sucht and quelle.fokus == 75
    schaerfe.neu()
    assert schaerfe.sucht
    schaerfe.zurueck()
    assert quelle.werte[cv2.CAP_PROP_AUTOFOCUS] == 1
