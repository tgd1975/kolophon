from kolophon_core.ausrichtung import Foto
from kolophon_core.boden import lies_boden
from kolophon_core.funde import Fund


def fund(kennung, foto, platz, titel):
    return Fund(kennung, foto, platz * 0.1, (platz + 1) * 0.1, titel=titel, sicherheit=0.7)


def test_boden_mit_abschnitten_luecken_und_verworfenem(schwellen, grenzen):
    erstes = Foto("f1", (fund("a", "f1", 0, "Alpha"), fund("b", "f1", 1, "Birke"),
                         fund("c", "f1", 6, "Citrin"), fund("h", "f1", 7, "Dohle"),
                         Fund("x", "f1", float("nan"), 1.0)))
    zweites = Foto("f2", (fund("d", "f2", 0, "Citrin"), fund("e", "f2", 1, "Dohle")))
    fremdes = Foto("f3", (fund("g", "f3", 0, "Quarz"),))
    boden = lies_boden([erstes, zweites, fremdes], schwellen, grenzen)
    assert boden.verworfen == ("x",)
    assert len(boden.abschnitte) == 2
    erster, zweiter = boden.abschnitte
    assert [r.titel for r in erster.ruecken] == ["Alpha", "Birke", "Citrin", "Dohle"]
    assert [l.art for l in erster.luecken] == ["ohne_fund"]
    assert [a.foto for a in erster.ausschnitte] == ["f1", "f2"]
    assert [r.titel for r in zweiter.ruecken] == ["Quarz"]


def test_leerer_boden(schwellen, grenzen):
    boden = lies_boden([], schwellen, grenzen)
    assert boden.abschnitte == () and boden.verworfen == ()
