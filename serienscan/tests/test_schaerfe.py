"""Die einmal eingestellte Schärfe: auf das Buch vorn, nicht auf Hintergrund oder Lichtfleck.

Die Szene ist gezeichnet: je weiter das Objektiv von der Entfernung eines Teils steht, desto unschärfer.
Steht der Wert fest, ist er ohne Lesung gemerkt; passen die Messungen nicht zusammen, gilt er vorläufig.
"""
from functools import lru_cache

import cv2
import numpy as np
import pytest

from kolophon_serienscan.schaerfe import Schaerfe, Unschaerfen, feinheit
from kunstkamera import Kunstkamera

RAHMEN = (0.75, 0.75)
MUSTER = np.random.default_rng(1).integers(40, 200, (135, 240)).astype(np.uint8)
MUSTER = cv2.resize(MUSTER, (1920, 1080), interpolation=cv2.INTER_NEAREST)
FLECKEN = np.zeros_like(MUSTER)
FLECKEN[420:460, 1020:1080] = FLECKEN[500:540, 840:900] = 255


@lru_cache(maxsize=64)
def weich(abstand: float, flecken: bool = False) -> np.ndarray:
    return cv2.GaussianBlur(FLECKEN if flecken else MUSTER, (0, 0), 0.3 + abstand)


@lru_cache(maxsize=256)
def klein_weich(abstand: float) -> np.ndarray:
    """Ein Ausschnitt mit gleich feinem Muster: Wo es um den Ablauf geht, rechnet er viel schneller."""
    return cv2.GaussianBlur(MUSTER[:270, :480], (0, 0), 0.3 + abstand)


def klein(fokus, buch, fern=8) -> np.ndarray:
    """Wie `szene`, ein Viertel so breit und hoch."""
    bild = klein_weich(abs(fokus - fern) / 8).copy()
    if buch is not None:
        bild[75:200, 150:330] = klein_weich(abs(fokus - buch) / 8)[75:200, 150:330]
    return bild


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


class Objektiv(Kunstkamera):
    """Zählt, wie oft gestellt wurde. Mit `versatz` bleibt es beim Abwärtsstellen so weit darüber stehen."""

    def __init__(self, versatz=0):
        super().__init__()
        self.versatz, self.gestellt, self.steht = versatz, 0, 0

    def set(self, eigenschaft, wert):
        if eigenschaft == cv2.CAP_PROP_FOCUS:
            self.gestellt += 1
            if wert != self.fokus:
                self.steht = wert + self.versatz if self.fokus is not None and wert < self.fokus else wert
        return super().set(eigenschaft, wert)


def verrauscht(bild: np.ndarray, zufall) -> np.ndarray:
    """Sensorrauschen und etwas schwankende Belichtung."""
    rauschen = zufall.normal(0, 3, bild.shape).astype(np.float32)
    return np.clip(bild.astype(np.float32) * zufall.uniform(0.97, 1.03) + rauschen, 0, 255).astype(np.uint8)


def einstellen(schaerfe, bild, abstand=0.05, hoechstens=400) -> float:
    """`bild()` alle `abstand` Sekunden bis zum Ende der Suche. Zurück: wann das war."""
    for n in range(1, hoechstens):
        schaerfe.schritt(bild(), None, n * abstand)
        if not schaerfe.sucht:
            return n * abstand
    raise AssertionError("sucht noch")


# Gestellt wird je Runde einmal je Stufe: 12 grobe, dann je 8 feine
NACH_RUNDE_1, NACH_RUNDE_2 = 20, 28


def wandert(quelle, *abstaende):
    """Ein Buch, das je feiner Runde woanders ist."""
    def bild():
        runde = (quelle.gestellt > NACH_RUNDE_1) + (quelle.gestellt > NACH_RUNDE_2)
        return klein(quelle.steht, abstaende[runde])

    return bild


@pytest.mark.parametrize("ziel", [68, 127])
@pytest.mark.parametrize("versatz", [0, 6, -6], ids=["genau", "bleibt_darueber", "bleibt_darunter"])
def test_trotz_rauschen_und_spiel_steht_der_wert_nahe_am_gipfel(konfig, ziel, versatz):
    werte = []
    for saat in range(3):
        quelle, gemerkt, zufall = Objektiv(versatz), [], np.random.default_rng(saat)
        schaerfe = neue_schaerfe(konfig, quelle, None, gemerkt.append)
        dauer = einstellen(schaerfe, lambda: verrauscht(klein(quelle.steht, ziel), zufall))
        assert not schaerfe.vorlaeufig and gemerkt == [quelle.fokus]
        assert abs(quelle.steht - ziel) <= 4 and dauer < 12
        werte.append(gemerkt[0])
    assert max(werte) - min(werte) <= 3


def test_steht_der_wert_fest_stellt_niemand_mehr_um(konfig):
    quelle, gemerkt = Objektiv(), []
    schaerfe = neue_schaerfe(konfig, quelle, None, gemerkt.append)
    assert schaerfe.sucht and quelle.werte[cv2.CAP_PROP_AUTOFOCUS] == 0
    jetzt = einstellen(schaerfe, lambda: klein(quelle.steht, 75))
    assert gemerkt == [quelle.fokus] and not schaerfe.vorlaeufig  # ohne eine gelesene Nummer
    gestellt = quelle.gestellt
    assert gestellt == NACH_RUNDE_2 + 1  # zwei feine Runden, dann die Mitte
    for später in (1, 100, 1000):
        schaerfe.schritt(klein(quelle.steht, 120), None, jetzt + später)
    assert not schaerfe.sucht and quelle.gestellt == gestellt


def test_zwei_von_drei_messungen_genuegen(konfig):
    quelle, gemerkt = Objektiv(), []
    schaerfe = neue_schaerfe(konfig, quelle, None, gemerkt.append)
    einstellen(schaerfe, wandert(quelle, 75, 93, 75))
    assert len(gemerkt) == 1 and abs(gemerkt[0] - 75) <= 3 and not schaerfe.vorlaeufig


def bewegt(konfig):
    """Drei Messungen, die nicht zusammenpassen."""
    quelle, gemerkt = Objektiv(), []
    schaerfe = neue_schaerfe(konfig, quelle, None, gemerkt.append)
    jetzt = einstellen(schaerfe, wandert(quelle, 75, 93, 61))
    assert quelle.gestellt > NACH_RUNDE_2 + 1 and gemerkt == []
    assert schaerfe.vorlaeufig and abs(quelle.fokus - 75) <= 3  # die mittlere der drei
    return quelle, schaerfe, gemerkt, jetzt


def test_ein_bewegtes_buch_wird_erst_nach_einer_lesung_gemerkt(konfig):
    quelle, schaerfe, gemerkt, jetzt = bewegt(konfig)
    schaerfe.schritt(klein(quelle.fokus, 75), "9783000000003", jetzt + 0.1)
    assert gemerkt == [quelle.fokus] and not schaerfe.vorlaeufig
    schaerfe.schritt(klein(quelle.fokus, 75), None, jetzt + 100)
    assert not schaerfe.sucht


def test_ein_bewegtes_buch_ohne_lesung_wird_nach_der_probezeit_noch_einmal_gesucht(konfig):
    quelle, schaerfe, _, jetzt = bewegt(konfig)
    probe = konfig["schaerfe"]["probe_sekunden"]
    schaerfe.schritt(klein(quelle.fokus, 75), None, jetzt + probe - 1)
    assert not schaerfe.sucht
    schaerfe.schritt(klein(quelle.fokus, 75), None, jetzt + probe + 1)
    assert schaerfe.sucht


def test_ein_weggenommenes_buch_legt_nichts_fest(konfig):
    """Nach der ersten feinen Runde ist nur noch die ferne Decke zu sehen."""
    quelle, gemerkt = Objektiv(), []
    schaerfe = neue_schaerfe(konfig, quelle, None, gemerkt.append)
    einstellen(schaerfe, lambda: klein(quelle.steht, 75 if quelle.gestellt <= NACH_RUNDE_1 else None))
    assert gemerkt == [] and schaerfe.vorlaeufig


def test_je_stufe_zaehlen_auch_bei_langsamem_rechner_mehrere_bilder(konfig):
    quelle, bilder = Objektiv(), []
    schaerfe = neue_schaerfe(konfig, quelle, None, lambda wert: None)
    einstellen(schaerfe, lambda: bilder.append(1) or klein(quelle.steht, 75), abstand=0.5)
    assert len(bilder) >= NACH_RUNDE_2 * konfig["schaerfe"]["bilder_je_stufe"]


def zeile(schaerfe=1.0, ergebnis="nichts", gruende=("unscharf",)):
    return {"schaerfe": schaerfe, "ergebnis": ergebnis, "gruende": list(gruende)}


def test_nach_drei_unscharfen_buechern_kommt_der_rat(konfig):
    unscharfe = Unschaerfen(konfig)
    for z in (zeile(), zeile(ergebnis="isbn"), ):
        unscharfe.buch(z)
    assert unscharfe.rat == ""
    unscharfe.buch(zeile(gruende=("kein_text",)))
    assert "Neu scharfstellen" in unscharfe.rat
    unscharfe.vergiss()
    assert unscharfe.rat == ""
    unscharfe.buch(zeile())
    assert unscharfe.rat == ""  # gezählt wird danach von vorn


@pytest.mark.parametrize("gut", [
    zeile(schaerfe=2.0),                               # nicht gelesen, aber scharf
    zeile(ergebnis="isbn", gruende=()),                # flott erkannt
    zeile(ergebnis="isbn", gruende=("verwackelt",)),   # aus anderem Grund langsam
    zeile(schaerfe=None),                              # nicht gemessen
], ids=["scharf", "flott", "anderer_grund", "ohne_messwert"])
def test_ein_brauchbares_buch_dazwischen_zaehlt_von_vorn(konfig, gut):
    unscharfe = Unschaerfen(konfig)
    for z in (zeile(), zeile(), gut, zeile(), zeile()):
        unscharfe.buch(z)
        assert unscharfe.rat == ""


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
