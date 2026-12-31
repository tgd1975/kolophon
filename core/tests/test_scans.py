"""Zu welchem Buch ein Scan am Regal gehört (contracts/, „Scan am Regal“)."""
from datetime import datetime, timedelta, timezone

from kolophon_core.scans import Scan, Scanbuch, scans_zuordnen

T = datetime(2030, 1, 1, tzinfo=timezone.utc)
ISBN, ANDERE = "9783000000010", "9783000000027"


def ort(kasten="K01", boden="B1", raum=None, reihe=None, position=None):
    return {"raum": raum, "kasten": kasten, "boden": boden, "reihe": reihe, "position": position}


def buch(kennung, isbn=ISBN, *, gescannt=False, ausstehend=False, **standort):
    return Scanbuch(kennung, isbn, gescannt, ort(**standort), ausstehend)


def scan(kennung, isbn=ISBN, minuten=0, **standort):
    return Scan(kennung, T + timedelta(minutes=minuten), isbn, {k: v for k, v in standort.items()})


def ordne(scans, buecher=(), wartend=(), bisher=None):
    return scans_zuordnen(scans, buecher, wartend, bisher or {}, lambda e: "neu-" + e)


def test_passendes_buch_am_selben_standort():
    buecher = [buch("fremd", ANDERE), buch("anderswo", kasten="K02"), buch("unten", boden="B2"),
               buch("richtig")]
    assert ordne([scan("s", kasten="K01", boden="B1")], buecher) == {"s": "richtig"}


def test_ohne_genannten_boden_zaehlt_der_kasten():
    assert ordne([scan("s", kasten="K01")], [buch("unten", boden="B2")]) == {"s": "unten"}


def test_raum_reihe_und_platz_soweit_genannt():
    buecher = [buch("a", raum="Keller", reihe=1, position=1),
               buch("b", raum="Keller", reihe=1, position=4),
               buch("c", raum="Keller", reihe=2, position=4)]
    assert ordne([scan("s", kasten="K01", reihe=2)], buecher) == {"s": "c"}
    assert ordne([scan("s", kasten="K01", position=4)], buecher) == {"s": "b"}
    assert ordne([scan("s", kasten="K01", raum="Keller")], buecher) == {"s": "a"}
    assert ordne([scan("s", kasten="K01", raum="Dachboden")], buecher) == {"s": "neu-s"}


def test_zwei_scans_treffen_zwei_doppelexemplare_in_platzfolge():
    buecher = [buch("rechts", position=5), buch("links", position=2)]
    ergebnis = ordne([scan("s2", minuten=2, kasten="K01"), scan("s1", minuten=1, kasten="K01"),
                      scan("s3", minuten=3, kasten="K01")], buecher)
    assert ergebnis == {"s1": "links", "s2": "rechts", "s3": "neu-s3"}


def test_scan_bleibt_offen_solange_am_kasten_eine_aufnahme_wartet():
    s = [scan("s", kasten="K01", boden="B1")]
    assert ordne(s, wartend=[ort(boden=None)]) == {}
    assert ordne(s, wartend=[ort(kasten="K02")]) == {"s": "neu-s"}
    # Ein schon passendes Buch wartet nicht
    assert ordne(s, [buch("da")], wartend=[ort()]) == {"s": "da"}


def test_scan_bleibt_offen_solange_eine_abfrage_oder_wahl_aussteht():
    s = [scan("s", kasten="K01")]
    assert ordne(s, [buch("offen", None, ausstehend=True)]) == {}
    assert ordne(s, [buch("woanders", None, ausstehend=True, kasten="K02")]) == {"s": "neu-s"}
    # Ein Buch mit Scan kann nicht mehr das gemeinte werden
    assert ordne(s, [buch("vergeben", None, gescannt=True, ausstehend=True)]) == {"s": "neu-s"}


def test_eine_getroffene_zuordnung_bleibt():
    buecher = [buch("a", ANDERE, kasten="K09"), buch("b")]
    bisher = {"s1": "a"}
    ergebnis = ordne([scan("s1", kasten="K01"), scan("s2", minuten=1, kasten="K01")], buecher,
                     wartend=[ort()], bisher=bisher)
    assert ergebnis == {"s1": "a", "s2": "b"}
    # Das zugeordnete Buch ist vergeben, auch für einen früheren Scan
    assert ordne([scan("s0", minuten=-1, kasten="K01"), scan("s1", kasten="K01")], [buch("b")],
                 bisher={"s1": "b"}) == {"s0": "neu-s0", "s1": "b"}


def test_der_genannte_boden_entscheidet_nicht_die_kennung():
    buecher = [buch("a", boden="B2"), buch("z", boden="B1")]
    assert ordne([scan("s", kasten="K01", boden="B1")], buecher) == {"s": "z"}


def test_ein_buch_ohne_raum_passt_zum_scan_mit_raum():
    assert ordne([scan("s", kasten="K01", raum="Keller")], [buch("da")]) == {"s": "da"}
