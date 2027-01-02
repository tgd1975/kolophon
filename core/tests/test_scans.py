"""Welches Buch ein Scan am Regal am Platz meint (contracts/, „Umgestellt oder doppelt“, Regel 2)."""
from kolophon_core.buch import Buch
from kolophon_core.plaetze import Platz
from kolophon_core.scans import im_kasten
from kolophon_core.sichtungen import Bestandsbuch, Sichtung

from umstellwelt import Welt, zeit

ISBN, ANDERE = "9783000000010", "9783000000027"


def welt(*buecher) -> Welt:
    w = Welt()
    w.buecher = {b.exemplar: b for b in buecher}
    return w


def buch(kennung, isbn=ISBN, *, gescannt=False, kasten="K01", boden="B1", raum=None, reihe=None,
         position=None):
    return Bestandsbuch(
        kennung, Platz(kasten, boden, reihe, position, raum), Buch(""), isbn=isbn,
        isbns=frozenset([isbn]), fest=isbn if gescannt else None, gescannt=gescannt)


def scan(kennung, minuten=0, **platz):
    return Sichtung(
        kennung, "scan", zeit(1 + minuten / 60), Platz(**({"kasten": "K01"} | platz)), f"E-{kennung}",
        Buch(""), isbns=frozenset([ISBN]), fest=ISBN)


def ordne(scans, *buecher) -> dict:
    w = welt(*buecher)
    w.lauf(scans)
    return {s.kennung: w.wo(s.kennung) for s in scans}


def test_passendes_buch_am_selben_platz():
    buecher = (buch("fremd", ANDERE), buch("anderswo", kasten="K02"), buch("unten", boden="B2"),
               buch("richtig"))
    assert ordne([scan("s", boden="B1")], *buecher) == {"s": "richtig"}


def test_ohne_genannten_boden_zaehlt_der_kasten():
    assert ordne([scan("s")], buch("unten", boden="B2")) == {"s": "unten"}


def test_raum_reihe_und_platz_soweit_genannt():
    buecher = lambda: (buch("a", raum="Keller", reihe=1, position=1),
                       buch("b", raum="Keller", reihe=1, position=4),
                       buch("c", raum="Keller", reihe=2, position=4))
    assert ordne([scan("s", reihe=2)], *buecher()) == {"s": "c"}
    assert ordne([scan("s", position=4)], *buecher()) == {"s": "b"}
    assert ordne([scan("s", raum="Keller")], *buecher()) == {"s": "a"}


def test_zwei_scans_treffen_zwei_doppelexemplare_in_platzfolge():
    ergebnis = ordne([scan("s2", 2), scan("s1", 1), scan("s3", 3)],
                     buch("rechts", position=5), buch("links", position=2))
    # Haben dort nur Bücher mit Scan diese ISBN, steht ein weiteres Exemplar daneben
    assert ergebnis == {"s1": "links", "s2": "rechts", "s3": "E-s3"}


def test_der_genannte_boden_entscheidet_nicht_die_kennung():
    assert ordne([scan("s", boden="B1")], buch("a", boden="B2"), buch("z")) == {"s": "z"}


def test_ein_buch_ohne_raum_passt_zum_scan_mit_raum():
    assert ordne([scan("s", raum="Keller")], buch("da")) == {"s": "da"}


def test_ein_fehlender_raum_passt_beim_kasten_zu_jedem():
    assert im_kasten({"kasten": "K01", "raum": "Keller"}, {"kasten": "K01"})
    assert im_kasten({"kasten": "K01"}, {"kasten": "K01", "raum": "Keller"})
    assert not im_kasten({"kasten": "K01", "raum": "Keller"}, {"kasten": "K01", "raum": "Flur"})
    assert not im_kasten({"kasten": "K02"}, {"kasten": "K01"})
