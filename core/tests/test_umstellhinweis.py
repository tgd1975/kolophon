"""Der Hinweis `umgestellt` (contracts/, „Umgestellt oder doppelt“, Regel 13)."""
from datetime import datetime, timedelta, timezone

from kolophon_core.plaetze import Platz
from kolophon_core.sichtungen import Zeile
from kolophon_core.umstellhinweis import hinweis

T = datetime(2030, 1, 1, tzinfo=timezone.utc)
A, B, C = Platz("K01", "B1"), Platz("K02", "B1"), Platz("K03", "B1")


def zeit(stunden):
    return T + timedelta(hours=stunden)


def umstellen(nummer, von, nach, vergleich="passt", exemplar="e1", um=None):
    return Zeile(
        f"s{nummer}", zeit(nummer), "umgestellt", exemplar,
        zugeordnet_um=zeit(nummer + 0.5) if um is None else um,
        umstellung=f"u{nummer}", umgestelltes_exemplar="e1", von=von, nach=nach, vergleich=vergleich)


def welches(zeilen, platz, bestaetigt=(), exemplar="e1"):
    zeile = hinweis(zeilen, exemplar, platz, [zeit(s) for s in bestaetigt])
    return zeile and zeile.umstellung


def test_ohne_umstellen_kein_hinweis():
    assert welches([Zeile("s1", T, "platz", "e1")], A) is None


def test_das_juengste_umstellen():
    assert welches([umstellen(1, A, B), umstellen(2, B, C)], C) == "u2"


def test_ein_unklares_geht_vor_bis_es_jemand_bestaetigt():
    zeilen = [umstellen(1, A, B, "unklar"), umstellen(2, B, C)]
    assert welches(zeilen, C) == "u1"
    assert welches(zeilen, C, bestaetigt=[1.6]) == "u2"


def test_eine_bestaetigung_nach_dem_zuordnen_erledigt_den_hinweis():
    assert welches([umstellen(1, A, B)], B, bestaetigt=[2]) is None
    # Vor dem Zuordnen angekommen: Sie kannte das Umstellen noch nicht
    assert welches([umstellen(1, A, B)], B, bestaetigt=[1.2]) == "u1"


def test_wieder_am_alten_platz():
    assert welches([umstellen(1, A, B), umstellen(2, B, A)], A) is None
    assert welches([umstellen(1, A, B, "unklar"), umstellen(2, B, C), umstellen(3, C, B)], B) == "u1"


def test_von_hand_zurueckgestellt():
    assert welches([umstellen(1, A, B)], A) is None


def test_nach_dem_trennen_hat_keine_haelfte_den_hinweis():
    getrennt = umstellen(1, A, B, exemplar="neu")
    assert welches([getrennt], A) is None
    assert welches([getrennt], B, exemplar="neu") is None
