from datetime import UTC, datetime

from kolophon_sicherung.inhalt import pruefsumme

ZEILEN = [{"a": "x", "b": 1, "c": datetime(2026, 11, 3, 12, 0, tzinfo=UTC), "d": ["p", "q"]},
          {"a": None, "b": 2, "c": None, "d": []}]


def test_reihenfolge_der_zeilen_und_spalten_zaehlt_nicht():
    andere = [dict(reversed(z.items())) for z in reversed(ZEILEN)]
    assert pruefsumme(andere) == pruefsumme(ZEILEN)


def test_jeder_andere_wert_ergibt_eine_andere_summe():
    erste = ZEILEN[0]
    for anders in ({"a": "y"}, {"a": None}, {"b": 3}, {"c": datetime(2026, 11, 3, 12, 0, 1, tzinfo=UTC)},
                   {"d": ["q", "p"]}):
        assert pruefsumme([erste | anders, ZEILEN[1]]) != pruefsumme(ZEILEN), anders
    assert pruefsumme(ZEILEN[:1]) != pruefsumme(ZEILEN)
    assert pruefsumme([*ZEILEN, ZEILEN[0]]) != pruefsumme(ZEILEN)  # eine Zeile doppelt
