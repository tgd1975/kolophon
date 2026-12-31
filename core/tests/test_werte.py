"""Feste Werte wie in contracts/. core/ hängt nicht vom Vertrag ab, darum stehen sie hier noch einmal."""
from kolophon_core.besondere import Art
from kolophon_core.funde import Erkennung
from kolophon_core.sperre import Entscheidungsart
from kolophon_core.status import Status


def werte(aufzaehlung):
    return [e.value for e in aufzaehlung]


def test_status():
    assert werte(Status) == ["offen", "zurueckgehalten", "verkaufen", "antiquariat", "spenden",
                             "entnommen", "abgegeben", "vorhanden"]


def test_art_des_werts():
    assert werte(Art) == ["persoenlich", "bibliophil", "historisch", "regional_thematisch",
                          "selten", "zusammenhang", "geld"]


def test_entscheidung():
    assert werte(Entscheidungsart) == ["behalten", "familie", "antiquariat", "archiv_bibliothek",
                                       "doch_verkaufen"]


def test_erkennung():
    assert werte(Erkennung) == ["sicher", "unsicher", "unlesbar"]


def test_schwellen_des_pilots(schwellen):
    assert (schwellen.titel_je_sprache, schwellen.falsche_titel_hoechstens,
            schwellen.erfundene_titel_hoechstens) == (20, 2, 1)
