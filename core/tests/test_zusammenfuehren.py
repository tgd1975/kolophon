import random

from hypothesis import given, strategies as st

from kolophon_core.funde import Ausschnitt, Erkennung, Fund
from kolophon_core.luecken import luecken
from kolophon_core.zusammenfuehren import zusammenfuehren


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

    assert erkennung(fund("a", "f1", 0, "Nebelsee", sicherheit=0.95)) == Erkennung.SICHER
    assert erkennung(fund("a", "f1", 0, "Nebelsee")) == Erkennung.UNSICHER
    assert erkennung(fund("a", "f1", 0, "Nebelsee", sicherheit=0.7),
                     fund("b", "f2", 0, "Nebelsee", sicherheit=0.7)) == Erkennung.SICHER
    assert erkennung(fund("a", "f1", 0, "Nebelsee", sicherheit=1, autor="A. Muster"),
                     fund("b", "f2", 0, "Nebelsee", sicherheit=1, autor="B. Muster")) == Erkennung.UNSICHER
    assert erkennung(fund("a", "f1", 0, autor="A. Muster")) == Erkennung.UNSICHER
    assert erkennung(fund("a", "f1", 0)) == Erkennung.UNLESBAR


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
