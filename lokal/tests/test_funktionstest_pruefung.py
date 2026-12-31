"""Das Urteil des Funktionstests: Bestanden ist nur, was zu Ende und ohne Ausnahme geprüft ist."""
import pytest

from kolophon_lokal.funktionstest.pruefung import KRITERIEN, Pruefung, je_exemplar, unterschiede


def _geprueft(falsch=None, offen=None) -> Pruefung:
    p = Pruefung(lambda _: None)
    for kriterium in KRITERIEN:
        p.ist(kriterium, True, "gut")
        if kriterium == falsch:
            p.ist(kriterium, False, "schlecht")
        if kriterium != offen:
            p.fertig(kriterium)
    return p


def test_alles_geprueft_und_gut():
    p = _geprueft()
    assert p.alles() and "nicht bestanden" not in p.bericht()


def test_ohne_pruefung_ist_nichts_bestanden():
    p = Pruefung(lambda _: None)
    assert not p.alles()
    p.fertig(*KRITERIEN)  # zu Ende, aber nichts geprüft
    assert not p.alles()


def test_was_nicht_zu_ende_geprueft_ist_gilt_nicht():
    p = _geprueft(offen="netz")
    assert not p.alles() and not p.bestanden("netz") and p.bestanden("isbn")
    assert "nicht zu Ende geprüft" in p.bericht()


def test_eine_falsche_pruefung_verdirbt_das_kriterium():
    p = _geprueft(falsch="export")
    assert not p.alles() and not p.bestanden("export") and p.bestanden("isbn")
    assert "- schlecht" in p.bericht()


@pytest.mark.parametrize("nachher", [{"a": 1}, {"a": 1, "b": 2, "c": 3}, {"a": 1, "b": 9}],
                         ids=["fehlt", "zusaetzlich", "geaendert"])
def test_unterschiede_nennen_den_namen(nachher):
    anders = unterschiede({"a": 1, "b": 2}, nachher)
    assert len(anders) == 1 and anders[0] in ("b", "c")


def test_gleiches_hat_keine_unterschiede():
    assert unterschiede({"a": [1]}, {"a": [1]}) == []


def test_ein_doppeltes_buch_faellt_auf():
    eins, zwei = {"exemplar": "e1"}, {"exemplar": "e2"}
    assert je_exemplar([eins, zwei]) == {"e1": eins, "e2": zwei}
    with pytest.raises(RuntimeError, match="doppelt"):
        je_exemplar([eins, zwei, dict(eins)])
