import random
from datetime import datetime, timedelta, timezone

import pytest

from kolophon_core.korrekturen import Ereignis
from kolophon_core.status import (
    Status, status_nach_entscheidung, status_verlauf, wechsel_erlaubt,
)
from kolophon_core.vormerkung import Entscheidungsart

T = datetime(2030, 1, 1, tzinfo=timezone.utc)
S = Status


def ereignis(kennung, minuten, wert):
    return Ereignis(kennung, "geraet-1", T + timedelta(minutes=minuten), "status", wert)


@pytest.mark.parametrize(
    "von, nach",
    [
        (S.OFFEN, S.ZURUECKGEHALTEN), (S.OFFEN, S.VERKAUFEN), (S.OFFEN, S.ANTIQUARIAT),
        (S.OFFEN, S.SPENDEN), (S.OFFEN, S.ENTNOMMEN), (S.ZURUECKGEHALTEN, S.OFFEN),
        (S.ZURUECKGEHALTEN, S.VERKAUFEN), (S.VERKAUFEN, S.ABGEGEBEN),
        (S.ANTIQUARIAT, S.ABGEGEBEN), (S.SPENDEN, S.ABGEGEBEN), (S.ENTNOMMEN, S.OFFEN),
        (S.ENTNOMMEN, S.ABGEGEBEN), (S.VERKAUFEN, S.VERKAUFEN), (S.VORHANDEN, S.ABGEGEBEN),
    ],
)
def test_erlaubt(von, nach):
    assert wechsel_erlaubt(von, nach)


@pytest.mark.parametrize(
    "von, nach",
    [
        (S.OFFEN, S.ABGEGEBEN), (S.ZURUECKGEHALTEN, S.ABGEGEBEN), (S.ENTNOMMEN, S.VERKAUFEN),
        (S.ABGEGEBEN, S.OFFEN), (S.ABGEGEBEN, S.VERKAUFEN), (S.OFFEN, S.VORHANDEN),
        (S.VORHANDEN, S.VERKAUFEN),
    ],
)
def test_nicht_erlaubt(von, nach):
    assert not wechsel_erlaubt(von, nach)


def test_verlauf_aus_ereignissen_in_beliebiger_reihenfolge():
    alle = [ereignis("a", 1, "verkaufen"), ereignis("b", 2, "abgegeben"),
            ereignis("c", 3, "offen"), ereignis("d", 4, "quatsch"),
            Ereignis("e", "g", T, "titel", "kein Status")]
    erwartet = status_verlauf(alle)
    assert erwartet.status == S.ABGEGEBEN
    assert [e.kennung for e in erwartet.wechsel] == ["a", "b"]
    assert [e.kennung for e in erwartet.abgelehnt] == ["c", "d"]
    gemischt = alle * 2
    random.Random(1).shuffle(gemischt)
    assert status_verlauf(gemischt) == erwartet


def test_ohne_ereignisse_offen():
    assert status_verlauf([]).status == S.OFFEN


def urteil(kennung, minuten, wert):
    return Ereignis(kennung, "geraet-1", T + timedelta(minutes=minuten), "entscheidung", wert)


def vormerkung(kennung, minuten):
    return Ereignis(kennung, "geraet-1", T + timedelta(minutes=minuten), "vorgemerkt", (None, None))


@pytest.mark.parametrize(
    "art, status",
    [("behalten", S.ENTNOMMEN), ("familie", S.ENTNOMMEN), ("archiv_bibliothek", S.ENTNOMMEN),
     ("antiquariat", S.ANTIQUARIAT), ("doch_verkaufen", S.SPENDEN)],
)
def test_status_nach_entscheidung(art, status):
    assert status_nach_entscheidung(Entscheidungsart(art), S.SPENDEN) == status
    assert status_verlauf([urteil("a", 1, art)], weg=S.SPENDEN).status == status


def test_doch_verkaufen_nimmt_den_weg_der_regeln():
    assert status_nach_entscheidung(Entscheidungsart.DOCH_VERKAUFEN, S.VERKAUFEN) == S.VERKAUFEN
    assert status_nach_entscheidung(Entscheidungsart.DOCH_VERKAUFEN, S.OFFEN) == S.OFFEN


def test_entscheidung_zaehlt_im_verlauf():
    verlauf = status_verlauf([ereignis("c", 3, "abgegeben"), urteil("a", 1, "antiquariat")])
    assert verlauf.status == S.ABGEGEBEN
    assert [(w.kennung, w.status) for w in verlauf.wechsel] == [("a", S.ANTIQUARIAT), ("c", S.ABGEGEBEN)]
    assert verlauf.wechsel[0].zeitpunkt == T + timedelta(minutes=1)


def test_neue_entscheidung_gilt_auch_nach_entnommen():
    verlauf = status_verlauf([urteil("a", 1, "behalten"), urteil("b", 2, "antiquariat")])
    assert verlauf.status == S.ANTIQUARIAT


def test_abgegeben_bleibt_trotz_entscheidung():
    alle = [ereignis("a", 1, "verkaufen"), ereignis("b", 2, "abgegeben"), urteil("c", 3, "behalten")]
    assert status_verlauf(alle).status == S.ABGEGEBEN


@pytest.mark.parametrize("wert", ["verkaufen", "antiquariat", "spenden"])
def test_vorgemerkt_und_unentschieden_sperrt_den_wechsel(wert):
    von_hand = status_verlauf([vormerkung("a", 1), ereignis("b", 2, wert)])
    durch_regel = status_verlauf([ereignis("b", 2, wert)], hinweise=("ein Hinweis",))
    for verlauf in (von_hand, durch_regel):
        assert verlauf.status == S.OFFEN
        assert [e.kennung for e in verlauf.abgelehnt] == ["b"]


@pytest.mark.parametrize("wert", ["zurueckgehalten", "entnommen"])
def test_diese_wechsel_bleiben_trotz_vormerkung(wert):
    assert status_verlauf([vormerkung("a", 1), ereignis("b", 2, wert)]).status == wert


def test_sperre_im_verlauf_folgt_der_zeit():
    alle = [
        ereignis("a", 1, "spenden"),  # vor der Vormerkung
        vormerkung("b", 2),
        ereignis("c", 3, "abgegeben"),  # gesperrt
        urteil("d", 4, "antiquariat"),
        vormerkung("e", 5),  # sperrt wieder
        ereignis("f", 6, "abgegeben"),  # gesperrt
        urteil("g", 7, "antiquariat"),
        ereignis("h", 8, "abgegeben"),
    ]
    verlauf = status_verlauf(alle)
    assert [e.kennung for e in verlauf.abgelehnt] == ["c", "f"]
    assert [w.kennung for w in verlauf.wechsel] == ["a", "d", "h"]
    gemischt = alle * 2
    random.Random(2).shuffle(gemischt)
    assert status_verlauf(gemischt) == verlauf
