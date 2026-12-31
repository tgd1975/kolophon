import random
from datetime import datetime, timedelta, timezone

import pytest

from kolophon_core.korrekturen import Ereignis
from kolophon_core.status import Status, status_verlauf, wechsel_erlaubt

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
