import dataclasses
import random

import pytest
from hypothesis import given, strategies as st

from kolophon_core.anschnitt import freier_teil
from kolophon_core.funde import Ausschnitt, Erkennung, Fund
from kolophon_core.luecken import luecken
from kolophon_core.zusammenfuehren import erkennung_nach_katalog, zusammenfuehren


def fund(kennung, foto, links, titel=None, *, breite=1.0, sicherheit=0.6, **mehr):
    return Fund(kennung, foto, links, links + breite, titel=titel, sicherheit=sicherheit, **mehr)


def test_ueberlappende_bilder_ergeben_einen_ruecken(schwellen):
    ruecken = zusammenfuehren(
        [fund("a", "f1", 0.0, "Nebelsee"), fund("b", "f2", 0.1, "Der Nebelsee", sprache="de"),
         fund("c", "f3", -0.1, "NEBELSEE")],
        schwellen,
    )
    assert len(ruecken) == 1
    assert ruecken[0].funde == ("a", "b", "c")
    assert ruecken[0].kennung == "a"


def test_gleiche_lesungen_erhoehen_die_sicherheit(schwellen):
    einmal = zusammenfuehren([fund("a", "f1", 0, "Nebelsee")], schwellen)[0]
    zweimal = zusammenfuehren(
        [fund("a", "f1", 0, "Nebelsee"), fund("b", "f2", 0, "Nebelsee")], schwellen
    )[0]
    assert einmal.sicherheit == 0.6
    assert zweimal.sicherheit > einmal.sicherheit
    assert zweimal.sicherheit <= 1
    assert not zweimal.widerspruch


def test_zwei_gleiche_buecher_nebeneinander_bleiben_zwei(schwellen):
    funde = [
        fund("a1", "f1", 0, "Nebelsee"), fund("a2", "f1", 1, "Nebelsee"),
        fund("b1", "f2", 0.1, "Nebelsee"), fund("b2", "f2", 1.1, "Nebelsee"),
    ]
    ruecken = zusammenfuehren(funde, schwellen)
    assert [r.funde for r in ruecken] == [("a1", "b1"), ("a2", "b2")]


def test_mehrbaendiges_werk_bleibt_getrennt(schwellen):
    funde = [fund(f"{foto}-{band}", foto, band, "Chronik der Lampen", band=str(band))
             for foto in ("f1", "f2") for band in (1, 2, 3)]
    ruecken = zusammenfuehren(funde, schwellen)
    assert [r.band for r in ruecken] == ["1", "2", "3"]


def test_verschiedene_baende_werden_nie_vereint(schwellen):
    # Die Positionen sind um einen Rücken verrutscht.
    funde = [fund("a", "f1", 0, "Chronik", band="1"), fund("b", "f2", 0, "Chronik", band="2")]
    assert len(zusammenfuehren(funde, schwellen)) == 2


def test_position_entscheidet_nicht_der_titel(schwellen):
    funde = [fund("a", "f1", 0, "Nebelsee"), fund("b", "f2", 5, "Nebelsee")]
    assert len(zusammenfuehren(funde, schwellen)) == 2


def test_widerspruch_wird_gemeldet_und_nichts_geraten(schwellen):
    r = zusammenfuehren([fund("a", "f1", 0, "Nebelsee"), fund("b", "f2", 0, "Nebelmeer")], schwellen)[0]
    assert r.widerspruch
    assert r.titel is None  # gleich oft, gleich sicher: leer statt geraten
    assert r.sicherheit == 0


def test_mehrheit_gewinnt_bei_widerspruch(schwellen):
    r = zusammenfuehren(
        [fund("a", "f1", 0, "Nebelsee"), fund("b", "f2", 0, "Nebelsee"),
         fund("c", "f3", 0, "Nebelmeer", sicherheit=0.9)],
        schwellen,
    )[0]
    assert r.titel == "Nebelsee"
    assert r.widerspruch


def test_unlesbar_bleibt_leer(schwellen):
    r = zusammenfuehren([fund("a", "f1", 0), fund("b", "f2", 0)], schwellen)[0]
    assert (r.titel, r.autor, r.band, r.sicherheit) == (None, None, None, 0)


def test_gleiche_kennung_zaehlt_einmal(schwellen):
    f = fund("a", "f1", 0, "Nebelsee")
    assert zusammenfuehren([f, f], schwellen) == zusammenfuehren([f], schwellen)


funde_strategie = st.lists(
    st.tuples(st.sampled_from(["f1", "f2", "f3"]), st.integers(0, 40),
              st.sampled_from([None, "Nebelsee", "Lampen", "Zahlen"]),
              st.sampled_from([0.3, 0.6, 0.9])),
    max_size=10,
).map(lambda rohe: [fund(f"k{i}", foto, x / 4, titel, sicherheit=s)
                    for i, (foto, x, titel, s) in enumerate(rohe)])


@given(funde_strategie, st.randoms(use_true_random=False))
def test_reihenfolge_und_wiederholung_sind_egal(schwellen, funde, zufall: random.Random):
    gemischt = funde * 2
    zufall.shuffle(gemischt)
    assert zusammenfuehren(gemischt, schwellen) == zusammenfuehren(funde, schwellen)


@given(funde_strategie)
def test_kein_fund_geht_verloren_und_ein_foto_zaehlt_je_ruecken_einmal(schwellen, funde):
    ruecken = zusammenfuehren(funde, schwellen)
    assert sorted(k for r in ruecken for k in r.funde) == sorted(f.kennung for f in funde)
    foto = {f.kennung: f.foto for f in funde}
    for r in ruecken:
        assert len({foto[k] for k in r.funde}) == len(r.funde)


def test_luecken_werden_gemeldet(schwellen):
    ruecken = zusammenfuehren(
        [fund("a", "f1", 0), fund("b", "f1", 1), fund("c", "f1", 6), fund("d", "f2", 20)], schwellen
    )
    gefunden = luecken(ruecken, [Ausschnitt("f1", 0, 10), Ausschnitt("f2", 15, 25)], schwellen)
    assert [(l.art, l.links, l.rechts) for l in gefunden] == [
        ("ohne_fund", 2, 6),
        ("nicht_fotografiert", 10, 15),
    ]


def test_keine_luecke_bei_engem_regal(schwellen):
    ruecken = zusammenfuehren([fund("a", "f1", 0), fund("b", "f1", 1.2)], schwellen)
    assert luecken(ruecken, [Ausschnitt("f1", 0, 3)], schwellen) == ()


def test_erkennung(schwellen):
    def erkennung(*funde):
        return zusammenfuehren(funde, schwellen)[0].erkennung

    # Eine einzelne Lesung ist nie allein wegen der Selbsteinschätzung sicher
    assert erkennung(fund("a", "f1", 0, "Nebelsee", sicherheit=1)) == Erkennung.UNSICHER
    assert erkennung(fund("a", "f1", 0, "Nebelsee", sicherheit=0.7),
                     fund("b", "f2", 0, "Nebelsee", sicherheit=0.7)) == Erkennung.SICHER
    assert erkennung(fund("a", "f1", 0, "Nebelsee"), fund("b", "f2", 0)) == Erkennung.UNSICHER
    assert erkennung(fund("a", "f1", 0, "Nebelsee", sicherheit=1, autor="A. Muster"),
                     fund("b", "f2", 0, "Nebelsee", sicherheit=1, autor="B. Muster")) == Erkennung.UNSICHER
    assert erkennung(fund("a", "f1", 0, autor="A. Muster")) == Erkennung.UNSICHER
    assert erkennung(fund("a", "f1", 0)) == Erkennung.UNLESBAR


def test_eindeutiger_katalogtreffer_macht_eine_lesung_sicher(schwellen):
    def nach_katalog(eindeutig, *funde):
        return erkennung_nach_katalog(zusammenfuehren(funde, schwellen)[0], eindeutig, schwellen)

    sicher_gelesen = fund("a", "f1", 0, "Nebelsee", sicherheit=0.95)
    assert nach_katalog(True, sicher_gelesen) == Erkennung.SICHER
    assert nach_katalog(False, sicher_gelesen) == Erkennung.UNSICHER
    assert nach_katalog(True, fund("a", "f1", 0, "Nebelsee")) == Erkennung.UNSICHER
    assert nach_katalog(True, fund("a", "f1", 0)) == Erkennung.UNLESBAR


def test_sprachkennungen_gelten_als_dieselbe(schwellen):
    r = zusammenfuehren(
        [fund("a", "f1", 0, "Der Nebelsee", sprache="ger"), fund("b", "f2", 0, "Nebelsee", sprache="de-AT")],
        schwellen,
    )[0]
    assert (r.sprache, r.widerspruch) == ("de", False)


@pytest.mark.parametrize("leer", ["", "   ", "???", "- – —", "?.", "…"])
def test_nur_zeichen_ohne_buchstaben_und_ziffern_sind_unlesbar(schwellen, leer):
    funde = [fund(k, f, 0, leer, sicherheit=0.95, autor=leer, band=leer) for k, f in
             (("a", "f1"), ("b", "f2"))]
    r = zusammenfuehren(funde, schwellen)[0]
    assert (r.titel, r.autor, r.band, r.erkennung) == (None, None, None, Erkennung.UNLESBAR)


@pytest.mark.parametrize(
    "kaputt",
    [dict(links=float("nan")), dict(rechts=float("inf")), dict(links=3.0), dict(sicherheit=1.5),
     dict(sicherheit=-0.1), dict(sicherheit=float("nan")), dict(sicherheit=None), dict(links="0"),
     dict(titel=7), dict(oben=float("nan")), dict(oben=0.9, unten=0.1)],
)
def test_ungueltiger_fund_wird_einzeln_verworfen(schwellen, kaputt):
    schlecht = Fund(**{"kennung": "x", "foto": "f1", "links": 0.0, "rechts": 1.0, **kaputt})
    assert not schlecht.gueltig
    ruecken = zusammenfuehren([schlecht, fund("a", "f1", 0, "Nebelsee")], schwellen)
    assert [r.funde for r in ruecken] == [("a",)]


def spanne(kennung, foto, links, rechts, **mehr):
    return Fund(kennung, foto, links, rechts, **{"sicherheit": 0.6, **mehr})


def test_fund_ohne_band_verbindet_nicht_zwei_baende(schwellen):
    ruecken = zusammenfuehren(
        [fund("a", "f1", 0, "Chronik", band="1"), fund("b", "f2", 0, "Chronik"),
         fund("c", "f3", 0, "Chronik", band="2")],
        schwellen,
    )
    assert len(ruecken) == 2
    assert not any({"a", "c"} <= set(r.funde) for r in ruecken)


def test_schrittweise_verschobene_funde_werden_nicht_zu_einem(schwellen):
    kette = [spanne(f"k{i}", f"f{i}", i * 0.3, i * 0.3 + 1) for i in range(5)]
    ruecken = zusammenfuehren(kette, schwellen)
    assert len(ruecken) >= 2
    assert not any({"k0", "k3"} <= set(r.funde) for r in ruecken)


def test_abweichende_lesung_senkt_die_sicherheit(schwellen):
    einig = [fund("a", "f1", 0, "Nebelsee", sicherheit=0.9), fund("b", "f2", 0, "Nebelsee", sicherheit=0.9)]
    streit = einig + [fund("c", "f3", 0, "Nebelmeer", sicherheit=0.9)]
    assert (zusammenfuehren(streit, schwellen)[0].sicherheit
            < zusammenfuehren(einig, schwellen)[0].sicherheit)


def test_die_ueberlappungsschwelle_gilt_einschliesslich(schwellen):
    def anzahl(*funde, ab=None):
        werte = dataclasses.replace(schwellen, ueberlappung_mindestens=ab) if ab else schwellen
        return len(zusammenfuehren(funde, werte))

    assert schwellen.ueberlappung_mindestens == 0.5
    # Schnitt durch Vereinigung genau 0,5
    assert anzahl(spanne("a", "f1", 0, 2), spanne("b", "f2", 1, 2)) == 1
    assert anzahl(spanne("a", "f1", 0, 2.01), spanne("b", "f2", 1.01, 2.01)) == 2
    assert anzahl(spanne("a", "f1", 0, 2), spanne("b", "f2", 1, 2), ab=0.6) == 2
    # Auch die Prüfung gegen die Mitte der Gruppe lässt den Grenzwert zu
    assert anzahl(spanne("a", "f1", 0, 2), spanne("b", "f2", 0, 2), spanne("c", "f3", 1, 2)) == 1


def test_verlag_und_schrift_werden_uebernommen(schwellen):
    r = zusammenfuehren(
        [fund("a", "f1", 0, "Nebelsee", verlag="Kellerpresse", schrift="Latn"),
         fund("b", "f2", 0, "Nebelsee", verlag="", schrift="Latn")],
        schwellen,
    )[0]
    assert (r.verlag, r.schrift) == ("Kellerpresse", "Latn")


def test_rahmen_ohne_breite_haelt_nichts_auf(schwellen):
    leer = Fund("a", "f1", 1.0, 1.0, titel="Nebelsee")
    assert len(zusammenfuehren([leer, fund("b", "f2", 1, "Nebelsee")], schwellen)) == 2


@pytest.mark.parametrize("feld", ["links", "rechts", "sicherheit", "oben"])
def test_riesige_zahlen_brechen_nichts_ab(feld):
    angaben = dict(kennung="f", foto="a", links=0.1, rechts=0.2, sicherheit=0.5)
    assert not Fund(**{**angaben, feld: 10**400}).gueltig


def test_die_bandnummer_eines_anschnitts_widerspricht_nie(schwellen):
    """Vom „12“ ist am Bildrand nur die „1“ zu sehen."""
    funde = [fund("a", "f1", 0, "Werke", band="12"),
             fund("b", "f2", 0, "Werke", band="1", angeschnitten=True)]
    (ruecken,) = zusammenfuehren(funde, schwellen)
    assert (ruecken.funde, ruecken.band) == (("a", "b"), "12")


def test_ganze_funde_werden_vor_anschnitten_zusammengefuehrt(schwellen):
    """Der Anschnitt liegt besser auf dem ersten Fund als der zweite ganze, der ihm gehört."""
    funde = [fund("a", "f1", 0.0), fund("b", "f2", 0.2),
             fund("c", "f2", 0.0, breite=0.3, angeschnitten=True)]
    assert sorted(r.funde for r in zusammenfuehren(funde, schwellen)) == [("a", "b"), ("c",)]


def beschnitten(kennung, foto, links, rechts, **mehr):
    return spanne(kennung, foto, links, rechts, angeschnitten=True, **mehr)


def test_anschnitt_am_linken_rand_wird_am_nachbarn_gemessen(schwellen):
    """Auf f2 liegt alles um 0,03 zu weit rechts: Der Nachbar zeigt es."""
    funde = [spanne("a", "f1", 1.0, 1.1), spanne("b", "f1", 1.1, 1.22),
             beschnitten("x", "f2", 1.09, 1.135), spanne("y", "f2", 1.13, 1.25)]
    assert sorted(r.funde for r in zusammenfuehren(funde, schwellen)) == [("a", "x"), ("b", "y")]


def test_ein_liegendes_buch_darueber_ist_kein_nachbar(schwellen):
    """Nur wer neben dem Anschnitt steht, sagt etwas über seine Lage."""
    funde = [spanne("a", "f1", 1.0, 1.1, unten=0.4), spanne("b", "f1", 1.1, 1.22, oben=0.5),
             spanne("y", "f2", 0.97, 1.08, unten=0.4),
             beschnitten("x", "f2", 1.04, 1.1, oben=0.5)]
    assert ("x",) in [r.funde for r in zusammenfuehren(funde, schwellen)]


def gruppen(funde, schwellen):
    return sorted(r.funde for r in zusammenfuehren(funde, schwellen))


def test_der_naechste_nachbar_zaehlt(schwellen):
    funde = [spanne("a", "f1", 1.0, 1.1), spanne("b", "f1", 1.1, 1.22), spanne("c", "f1", 1.22, 1.34),
             beschnitten("x", "f2", 1.09, 1.17), spanne("y", "f2", 1.13, 1.25),
             spanne("z", "f2", 1.25, 1.37)]
    assert gruppen(funde, schwellen) == [("a", "x"), ("b", "y"), ("c", "z")]


def test_der_nachbar_wird_ohne_das_eigene_foto_gemessen(schwellen):
    """Nur f1 und f2 sehen ihn: Mit f2 selbst ergäbe sich bloß die halbe Verschiebung."""
    funde = [spanne("a", "f1", 1.0, 1.1), spanne("c", "f1", 1.1, 1.2),
             spanne("m", "f2", 0.97, 1.07), beschnitten("x", "f2", 1.05, 1.09)]
    assert gruppen(funde, schwellen) == [("a", "m"), ("c", "x")]


def test_grenze_ein_nachbar_nur_im_eigenen_foto_sagt_nichts(schwellen):
    funde = [spanne("c", "f1", 1.1, 1.2), spanne("m", "f2", 0.97, 1.07),
             beschnitten("x", "f2", 1.05, 1.14)]
    assert ("x",) in gruppen(funde, schwellen)


def test_ohne_eindeutigen_nachbarn_kein_freier_teil():
    x = beschnitten("x", "f2", 1.0, 1.1)
    links, rechts = spanne("l", "f2", 0.9, 1.0), spanne("r", "f2", 1.1, 1.2)
    assert freier_teil(x, [(links, (0.95, 1.05)), (rechts, (1.1, 1.2))]) is None
    assert freier_teil(x, [(spanne("l", "f2", 0.9, 1.2), (0.95, 1.0))]) is None
    assert freier_teil(x, [(spanne("l", "f2", 1.05, 1.1), (1.1, 1.15))]) is None
    assert freier_teil(x, [(links, None)]) is None


def test_zwei_anschnitte_muessen_beide_passen(schwellen):
    funde = [spanne("a", "f1", 1.0, 1.1), beschnitten("x", "f2", 1.05, 1.14),
             beschnitten("y", "f3", 1.06, 1.15)]
    assert gruppen(funde, schwellen) == [("a",), ("x", "y")]


def test_das_am_besten_gedeckte_buch_nimmt_den_anschnitt(schwellen):
    funde = [spanne("n", "f1", 0.8, 1.1), spanne("c", "f1", 1.1, 1.2), spanne("b", "f3", 1.14, 1.24),
             spanne("m", "f2", 0.72, 1.02), beschnitten("x", "f2", 1.04, 1.09),
             spanne("o", "f4", 0.8, 1.1)]
    assert gruppen(funde, schwellen) == [("b",), ("c", "x"), ("m", "n", "o")]


def test_breiter_als_das_buch_ist_kein_anschnitt_davon(schwellen):
    funde = [spanne("n", "f1", 0.9, 1.0), spanne("d", "f1", 1.0, 1.04),
             spanne("m", "f2", 0.89, 0.99), beschnitten("x", "f2", 0.94, 1.04)]
    assert gruppen(funde, schwellen) == [("d",), ("m", "n"), ("x",)]


lagen = st.lists(st.tuples(st.sampled_from(["f1", "f2", "f3"]), st.integers(0, 20),
                           st.sampled_from([0.25, 0.5, 1.0]), st.booleans()), max_size=10)


@given(lagen, st.randoms(use_true_random=False))
def test_mit_anschnitten_geht_kein_fund_verloren(schwellen, roh, zufall):
    funde = [spanne(f"k{i}", f, x / 4, x / 4 + breite, angeschnitten=a)
             for i, (f, x, breite, a) in enumerate(roh)]
    gemischt = funde * 2
    zufall.shuffle(gemischt)
    ruecken = zusammenfuehren(funde, schwellen)
    assert zusammenfuehren(gemischt, schwellen) == ruecken
    assert sorted(k for r in ruecken for k in r.funde) == sorted(f.kennung for f in funde)
    foto = {f.kennung: f.foto for f in funde}
    assert all(len({foto[k] for k in r.funde}) == len(r.funde) for r in ruecken)
