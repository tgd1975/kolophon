"""Welcher Fund auf welchem Regalboden steht."""
from datetime import datetime, timedelta, timezone

import pytest

from kolophon_core.boeden import Bodenbild, Bodenfund, boeden
from kolophon_core.funde import Fund

T = datetime(2030, 1, 1, tzinfo=timezone.utc)


def reihe(bild, mitte, boden_im_bild=1, *, hoehe=0.4, antwort="a", zahl=3, minuten=0):
    """`zahl` Rücken nebeneinander, deren Mitte auf der Höhe `mitte` liegt."""
    return [
        Bodenfund(
            Fund(f"{antwort}-{bild}-{boden_im_bild}-{i}", bild, i * 0.1, i * 0.1 + 0.08,
                 oben=mitte - hoehe / 2, unten=mitte + hoehe / 2),
            antwort, T + timedelta(minutes=minuten), boden_im_bild)
        for i in range(zahl)
    ]


def bild(name, bewegung, *reihen, zeichen=False):
    return Bodenbild(name, bewegung, tuple(f for r in reihen for f in r), zeichen)


def codes(bilder, schwellen, etikett=None):
    """Je Bild und Boden im Bild die Codes, die seine Funde bekommen."""
    lagen = boeden(bilder, etikett, schwellen)
    ergebnis = {}
    for b in bilder:
        for f in b.funde:
            lage = lagen[f.fund.kennung]
            ergebnis.setdefault((b.bild, f.boden_im_bild), set()).add(
                (lage.code, lage.neben) if etikett else lage.code)
    return {k: v.pop() if len(v) == 1 else v for k, v in ergebnis.items()}


def test_seitwaerts_bleibt_auf_dem_boden_und_hinunter_beginnt_den_naechsten(schwellen):
    bilder = [bild("a", None, reihe("a", 0.5)), bild("b", 0.02, reihe("b", 0.52)),
              bild("c", 1.0, reihe("c", 0.5)), bild("d", -0.03, reihe("d", 0.47))]
    assert codes(bilder, schwellen) == {("a", 1): "B1", ("b", 1): "B1", ("c", 1): "B2", ("d", 1): "B2"}


def test_kleine_schritte_addieren_sich(schwellen):
    """Kein Schritt allein reicht für einen neuen Boden, zusammen schon."""
    bilder = [bild("a", None, reihe("a", 0.6)), bild("b", 0.35, reihe("b", 0.25)),
              bild("c", 0.35, reihe("c", 0.9))]
    assert codes(bilder, schwellen) == {("a", 1): "B1", ("b", 1): "B1", ("c", 1): "B2"}


def test_von_unten_nach_oben_heisst_der_oberste_boden_trotzdem_b1(schwellen):
    bilder = [bild("unten", None, reihe("unten", 0.5)), bild("oben", -1.0, reihe("oben", 0.5))]
    assert codes(bilder, schwellen) == {("unten", 1): "B2", ("oben", 1): "B1"}


def test_ueberlappende_boeden_zweier_fotos_zaehlen_einmal(schwellen):
    """Jedes Foto zeigt zwei Böden, das zweite um einen Boden tiefer."""
    bilder = [bild("a", None, reihe("a", 0.25), reihe("a", 0.75, 2)),
              bild("b", 0.5, reihe("b", 0.25), reihe("b", 0.75, 2))]
    assert codes(bilder, schwellen) == {
        ("a", 1): "B1", ("a", 2): "B2", ("b", 1): "B2", ("b", 2): "B3"}


def test_ohne_bewegungsdaten_zaehlt_was_das_modell_meldet(schwellen):
    bilder = [bild("a", None, reihe("a", 0.25), reihe("a", 0.75, 2)),
              bild("b", None, reihe("b", 0.5))]
    assert codes(bilder, schwellen) == {("a", 1): "B1", ("a", 2): "B2", ("b", 1): "B1"}


def test_liegende_stapel_trennen_keinen_boden(schwellen):
    """Flache Bücher übereinander: Der Boden misst sich an der ganzen Reihe, nicht am Buch."""
    def stapel(name, unten):
        return [
            Bodenfund(Fund(f"{name}-{i}", name, 0.1, 0.5, oben=unten - (i + 1) * 0.08,
                           unten=unten - i * 0.08), "a", T, 1)
            for i in range(5)
        ]

    bilder = [bild("a", None, stapel("a", 0.8)), bild("b", 0.0, stapel("b", 0.75))]
    assert set(codes(bilder, schwellen).values()) == {"B1"}


def test_eine_neue_antwort_mit_anderer_zaehlung_bleibt_auf_dem_boden(schwellen):
    """Die zweite Antwort zählt einen angeschnittenen Boden darüber mit: Die Rahmen entscheiden."""
    alt = reihe("a", 0.25) + reihe("a", 0.75, 2)
    neu = (reihe("a", 0.03, 1, hoehe=0.06, antwort="b", minuten=1)
           + reihe("a", 0.26, 2, antwort="b", minuten=1)
           + reihe("a", 0.74, 3, antwort="b", minuten=1))
    lagen = boeden([bild("a", None, alt, neu)], None, schwellen)
    for i in range(3):
        assert lagen[f"b-a-2-{i}"] == lagen[f"a-a-1-{i}"]
        assert lagen[f"b-a-3-{i}"] == lagen[f"a-a-2-{i}"]
    assert lagen["b-a-1-0"].code != lagen["a-a-1-0"].code
    assert lagen["b-a-1-0"].code == "B1"


def test_etikett_gilt_und_die_nachbarreihe_bleibt_getrennt(schwellen):
    bilder = [bild("a", None, reihe("a", 0.45, zahl=5), reihe("a", 0.95, 2, hoehe=0.1, zahl=2))]
    assert codes(bilder, schwellen, "B7") == {("a", 1): ("B7", 0), ("a", 2): ("B7", 2)}
    assert codes(bilder, schwellen) == {("a", 1): "B1", ("a", 2): "B2"}


@pytest.mark.parametrize("bilder", [[], [Bodenbild("a", None, ())]])
def test_ohne_funde(schwellen, bilder):
    assert boeden(bilder, None, schwellen) == {}


# --- Ohne Bewegung, mit dem Zeichen „nächster Boden“ ---

def test_drei_boeden_je_zwei_fotos_nur_mit_dem_zeichen(schwellen):
    bilder = [bild(name, None, reihe(name, 0.5), zeichen=name in ("c", "e")) for name in "abcdef"]
    assert codes(bilder, schwellen) == {
        ("a", 1): "B1", ("b", 1): "B1", ("c", 1): "B2", ("d", 1): "B2", ("e", 1): "B3", ("f", 1): "B3"}


def test_angeschnittener_boden_darunter_ist_nach_dem_zeichen_derselbe(schwellen):
    def foto(name, **zeichen):
        return bild(name, None, reihe(name, 0.45), reihe(name, 0.96, 2, hoehe=0.08), **zeichen)

    assert codes([foto("a"), foto("b"), foto("c", zeichen=True)], schwellen) == {
        ("a", 1): "B1", ("a", 2): "B2", ("b", 1): "B1", ("b", 2): "B2",
        ("c", 1): "B2", ("c", 2): "B3"}


def test_einmal_gesehener_anschnitt_zaehlt_auch_nach_einem_foto_ohne_ihn(schwellen):
    bilder = [bild("a", None, reihe("a", 0.45), reihe("a", 0.96, 2, hoehe=0.08)),
              bild("b", None, reihe("b", 0.45)),
              bild("c", None, reihe("c", 0.45), zeichen=True)]
    assert codes(bilder, schwellen) == {("a", 1): "B1", ("a", 2): "B2", ("b", 1): "B1", ("c", 1): "B2"}


def test_der_boden_nach_dem_zeichen_liegt_darunter_auch_weiter_oben_im_bild(schwellen):
    bilder = [bild("a", None, reihe("a", 0.7)), bild("b", None, reihe("b", 0.3), zeichen=True)]
    assert codes(bilder, schwellen) == {("a", 1): "B1", ("b", 1): "B2"}


def test_zeichen_am_ersten_bild_wirkt_nicht(schwellen):
    bilder = [bild("a", None, reihe("a", 0.5), zeichen=True), bild("b", None, reihe("b", 0.5))]
    assert codes(bilder, schwellen) == {("a", 1): "B1", ("b", 1): "B1"}


def test_zeichen_an_einem_bild_ohne_funde_gilt_fuer_die_folgenden(schwellen):
    bilder = [bild("a", None, reihe("a", 0.5)), bild("leer", None, zeichen=True),
              bild("b", None, reihe("b", 0.5)), bild("c", None, reihe("c", 0.5))]
    assert codes(bilder, schwellen) == {("a", 1): "B1", ("b", 1): "B2", ("c", 1): "B2"}


def test_mit_bewegung_gilt_die_bewegung(schwellen):
    bilder = [bild("a", None, reihe("a", 0.5)), bild("b", 0.02, reihe("b", 0.52), zeichen=True),
              bild("c", 1.0, reihe("c", 0.5))]
    assert codes(bilder, schwellen) == {("a", 1): "B1", ("b", 1): "B1", ("c", 1): "B2"}


def regal(name, sicht, *, zeichen=False, zahl_angeschnitten=3):
    """Ein Foto: „h“ die ganze Reihe davor, „o“ und „u“ angeschnitten darüber und darunter."""
    lagen = {"o": (0.04, 0.08), "h": (0.5, 0.6), "u": (0.96, 0.08)}
    reihen = [
        reihe(name, lagen[s][0], i, hoehe=lagen[s][1], zahl=3 if s == "h" else zahl_angeschnitten)
        for i, s in enumerate(sicht, 1)
    ]
    return bild(name, None, *reihen, zeichen=zeichen)


# Je Foto: was es zeigt, ob davor das Zeichen kam, und die Böden seiner Reihen von oben
FAELLE = {
    "nur das vorige zeigt den darueber": [
        ("h", False, (1,)), ("oh", True, (1, 2)), ("h", True, (3,))],
    "beide zeigen den darueber": [
        ("h", False, (1,)), ("oh", True, (1, 2)), ("oh", True, (2, 3))],
    "das markierte zeigt noch den vorigen": [
        ("h", False, (1,)), ("oh", True, (1, 2)), ("h", False, (2,)), ("oh", True, (2, 3))],
    "das vorige zeigt schon den naechsten": [
        ("hu", False, (1, 2)), ("hu", True, (2, 3)), ("h", True, (3,))],
    "ohne Zeichen wechselt die Sicht": [
        ("hu", False, (1, 2)), ("h", False, (1,)), ("oh", True, (1, 2)), ("h", False, (2,)),
        ("ohu", False, (1, 2, 3)), ("h", True, (3,)), ("oh", False, (2, 3))],
}


@pytest.mark.parametrize("zahl_angeschnitten", [3, 5], ids=["gleich-viele", "angeschnitten-mehr"])
@pytest.mark.parametrize("fall", FAELLE)
def test_die_hauptreihe_nach_dem_zeichen_liegt_unter_der_vorigen(schwellen, fall, zahl_angeschnitten):
    bilder = [regal(f"f{i}", sicht, zeichen=zeichen, zahl_angeschnitten=zahl_angeschnitten)
              for i, (sicht, zeichen, _) in enumerate(FAELLE[fall])]
    soll = {(f"f{i}", z): f"B{n}" for i, (_, _, boeden_) in enumerate(FAELLE[fall])
            for z, n in enumerate(boeden_, 1)}
    assert codes(bilder, schwellen) == soll
    assert set(soll.values()) == {"B1", "B2", "B3"}


def test_bei_gleich_vielen_ganzen_ruecken_ist_die_hoehere_reihe_die_hauptreihe(schwellen):
    zwei = bild("a", None, reihe("a", 0.25), reihe("a", 0.75, 2))
    assert codes([zwei, regal("b", "h", zeichen=True)], schwellen) == {
        ("a", 1): "B1", ("a", 2): "B2", ("b", 1): "B2"}


def test_ohne_zeichen_haelt_sich_nichts_an_eine_angeschnittene_reihe(schwellen):
    """Verrutscht: Der Anschnitt von unten liegt, wo vorher die ganze Reihe war."""
    verrutscht = bild("b", None, reihe("b", 0.3), reihe("b", 0.65, 2, hoehe=0.7))
    assert codes([bild("a", None, reihe("a", 0.6)), verrutscht], schwellen) == {
        ("a", 1): "B1", ("b", 1): "B1", ("b", 2): "B2"}


def test_ein_leerer_boden_zaehlt_mit(schwellen):
    bilder = [regal("a", "h"), bild("leer", None, zeichen=True), regal("b", "h", zeichen=True)]
    assert codes(bilder, schwellen) == {("a", 1): "B1", ("b", 1): "B3"}


def test_das_zeichen_gilt_nur_bis_zum_naechsten_bild_mit_reihe(schwellen):
    bilder = [bild("a", None, reihe("a", 0.5)), bild("b", None, reihe("b", 0.3), zeichen=True),
              bild("c", 0.0, reihe("c", 0.3))]
    assert codes(bilder, schwellen) == {("a", 1): "B1", ("b", 1): "B2", ("c", 1): "B2"}


def test_messfehler_der_bewegung_summieren_sich_nicht(schwellen):
    """Jedes Bild meldet etwas Bewegung, die Reihe bleibt aber, wo sie war."""
    bilder = [bild("a", None, reihe("a", 0.5))]
    bilder += [bild(name, 0.15, reihe(name, 0.5)) for name in "bcde"]
    assert set(codes(bilder, schwellen).values()) == {"B1"}


def test_ohne_bewegung_ist_die_reihe_auf_gleicher_hoehe_derselbe_boden(schwellen):
    """Auch wenn die Reihe darunter mehr Rücken zeigt und damit die Hauptreihe ist."""
    bilder = [bild("a", None, reihe("a", 0.4)),
              bild("b", None, reihe("b", 0.4, zahl=2), reihe("b", 0.8, 2, zahl=5, hoehe=0.3))]
    assert codes(bilder, schwellen) == {("a", 1): "B1", ("b", 1): "B1", ("b", 2): "B2"}
