"""Die einmal eingestellte Schärfe: auf das Buch vorn, nicht auf Hintergrund oder Lichtfleck.

Die Szene ist gezeichnet: je weiter das Objektiv von der Entfernung eines Teils steht, desto unschärfer.
"""
from functools import lru_cache

import cv2
import numpy as np
import pytest

from kolophon_serienscan.schaerfe import Schaerfe, feinheit
from kunstkamera import Kunstkamera

RAHMEN = (0.75, 0.75)
MUSTER = np.random.default_rng(1).integers(40, 200, (135, 240)).astype(np.uint8)
MUSTER = cv2.resize(MUSTER, (1920, 1080), interpolation=cv2.INTER_NEAREST)
FLECKEN = np.zeros_like(MUSTER)
FLECKEN[420:460, 1020:1080] = FLECKEN[500:540, 840:900] = 255


@lru_cache(maxsize=64)
def weich(abstand: float, flecken: bool = False) -> np.ndarray:
    return cv2.GaussianBlur(FLECKEN if flecken else MUSTER, (0, 0), 0.3 + abstand)


def szene(fokus, buch=None, fern=8, fleck=None) -> np.ndarray:
    """Hintergrund bei `fern`, in der Mitte das Buch bei `buch`, dazu Spiegelungen bei `fleck`."""
    bild = weich(abs(fokus - fern) / 8).copy()
    if buch is not None:
        bild[300:800, 600:1320] = weich(abs(fokus - buch) / 8)[300:800, 600:1320]
    if fleck is not None:
        bild = np.maximum(bild, weich(abs(fokus - fleck) / 30, flecken=True))
    return bild


def neue_schaerfe(konfig, quelle, gemerkt, merke):
    return Schaerfe(quelle, konfig["schaerfe"], RAHMEN, gemerkt, merke)


def stelle_ein(schaerfe, quelle, bild, hoechstens=400, traege=0.0) -> float | None:
    """`bild(fokus)` im Abstand von 0,05 s, das Objektiv folgt nach `traege` Sekunden.

    Zurück: wann die Suche zu Ende war, sonst None.
    """
    jetzt = seit = 0.0
    steht = zuletzt = quelle.fokus
    for _ in range(hoechstens):
        jetzt += 0.05
        if quelle.fokus != zuletzt:
            steht, zuletzt, seit = zuletzt, quelle.fokus, jetzt
        schaerfe.schritt(bild(quelle.fokus if jetzt - seit >= traege else steht), None, jetzt)
        if not schaerfe.sucht:
            return jetzt
    return None


@pytest.mark.parametrize("szenerie,ziel,genau,traege", [
    (dict(buch=68, fern=68), 68, 2, 0.0),
    (dict(buch=63, fern=63), 63, 1, 0.0),
    (dict(buch=75), 75, 6, 0.0),
    (dict(buch=90, fern=40), 90, 6, 0.0),
    (dict(buch=75, fleck=150), 75, 6, 0.0),
    (dict(buch=75), 75, 6, 0.11),
], ids=["zwischen_den_stufen", "zwischen_zwei_feinen_stufen", "vor_fernem_hintergrund", "vor_naher_wand",
        "mit_lichtfleck", "traeges_objektiv"])
def test_eingestellt_wird_auf_das_buch(konfig, szenerie, ziel, genau, traege):
    quelle = Kunstkamera()
    schaerfe = neue_schaerfe(konfig, quelle, None, lambda wert: None)
    assert stelle_ein(schaerfe, quelle, lambda f: szene(f, **szenerie), traege=traege)
    assert abs(quelle.fokus - ziel) <= genau


@pytest.mark.parametrize("bild", [szene, lambda fokus: np.full((1080, 1920), 120, np.uint8)],
                         ids=["nur_hintergrund", "glatte_flaeche"])
def test_ohne_etwas_nahes_wird_weiter_gesucht(konfig, bild):
    quelle = Kunstkamera()
    schaerfe = neue_schaerfe(konfig, quelle, None, lambda wert: None)
    assert stelle_ein(schaerfe, quelle, bild, hoechstens=150) is None


def test_bilder_waehrend_das_objektiv_stellt_zaehlen_nicht(konfig):
    quelle = Kunstkamera()
    schaerfe = neue_schaerfe(konfig, quelle, None, lambda wert: None)
    jetzt = seit = 0.0
    zuletzt = quelle.fokus
    for _ in range(300):
        jetzt += 0.05
        if quelle.fokus != zuletzt:
            zuletzt, seit = quelle.fokus, jetzt
        # Kurz nach dem Stellen ist das Bild noch scharf, obwohl das Ziel woanders liegt
        schaerfe.schritt(szene(75 if jetzt - seit < 0.09 else quelle.fokus, 75), None, jetzt)
        if not schaerfe.sucht:
            break
    assert not schaerfe.sucht and abs(quelle.fokus - 75) <= 6


def test_gemerkt_wird_erst_nach_einer_lesung(konfig):
    quelle, gemerkt = Kunstkamera(), []
    schaerfe = neue_schaerfe(konfig, quelle, None, gemerkt.append)
    assert schaerfe.sucht and quelle.werte[cv2.CAP_PROP_AUTOFOCUS] == 0
    jetzt = stelle_ein(schaerfe, quelle, lambda f: szene(f, 68))
    assert abs(quelle.fokus - 68) <= 6 and gemerkt == []
    schaerfe.schritt(szene(quelle.fokus, 68), "9783000000003", jetzt + 0.1)
    assert gemerkt == [quelle.fokus] and not schaerfe.vorlaeufig
    schaerfe.schritt(szene(quelle.fokus, 68), None, jetzt + 100)
    assert not schaerfe.sucht  # danach wird nie mehr von selbst gesucht


def test_ohne_lesung_wird_nach_der_probezeit_noch_einmal_gesucht(konfig):
    quelle, probe = Kunstkamera(), konfig["schaerfe"]["probe_sekunden"]
    schaerfe = neue_schaerfe(konfig, quelle, None, lambda wert: None)
    jetzt = stelle_ein(schaerfe, quelle, lambda f: szene(f, 63, fern=63))
    schaerfe.schritt(szene(63, 63, fern=63), None, jetzt + probe - 1)
    assert not schaerfe.sucht
    schaerfe.schritt(szene(63, 63, fern=63), None, jetzt + probe + 1)
    assert schaerfe.sucht


def test_scharfgestellt_wird_nur_im_rahmen(konfig):
    aussen = MUSTER.copy()
    aussen[270:810, 480:1440] = 120  # Struktur nur am Rand
    assert np.nanmax(feinheit(aussen, (0.5, 0.5), konfig["schaerfe"])) < 1
    assert np.nanmax(feinheit(aussen, RAHMEN, konfig["schaerfe"])) > 1


def test_ein_feld_mit_lichtfleck_zaehlt_nicht(konfig):
    bild = MUSTER.copy()
    assert not np.isnan(feinheit(bild, RAHMEN, konfig["schaerfe"])).any()
    bild[500:580, 900:1000] = 255
    assert np.isnan(feinheit(bild, RAHMEN, konfig["schaerfe"])).sum() in (1, 2)


def test_gemerktes_wird_uebernommen(konfig):
    quelle = Kunstkamera()
    schaerfe = neue_schaerfe(konfig, quelle, 75, lambda wert: None)
    assert not schaerfe.sucht and quelle.fokus == 75
    schaerfe.neu()
    assert schaerfe.sucht
    schaerfe.zurueck()
    assert quelle.werte[cv2.CAP_PROP_AUTOFOCUS] == 1
