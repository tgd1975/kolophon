import random
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from kolophon_core.korrekturen import Ereignis
from kolophon_core.status import (
    Status, passt_zum_zweck, status_nach_entscheidung, status_verlauf, wechsel_erlaubt,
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
        (S.OFFEN, S.ABGEGEBEN), (S.ENTNOMMEN, S.ABGEGEBEN), (S.ENTNOMMEN, S.VERKAUFEN),
        (S.ZURUECKGEHALTEN, S.ABGEGEBEN), (S.VERKAUFEN, S.VERKAUFEN), (S.VORHANDEN, S.ABGEGEBEN),
        (S.ABGEGEBEN, S.OFFEN),
    ],
)
def test_erlaubt(von, nach):
    assert wechsel_erlaubt(von, nach)


@pytest.mark.parametrize(
    "von, nach",
    [
        (S.ABGEGEBEN, S.VERKAUFEN), (S.ABGEGEBEN, S.ENTNOMMEN), (S.OFFEN, S.VORHANDEN),
        (S.VORHANDEN, S.VERKAUFEN),
    ],
)
def test_nicht_erlaubt(von, nach):
    assert not wechsel_erlaubt(von, nach)


@pytest.mark.parametrize("status", list(S))
def test_status_passt_zum_zweck(status):
    assert passt_zum_zweck(status, "bibliothek") == (status in (S.VORHANDEN, S.ABGEGEBEN))
    assert passt_zum_zweck(status, "aufloesen") == (status != S.VORHANDEN)


def test_verlauf_aus_ereignissen_in_beliebiger_reihenfolge():
    alle = [ereignis("a", 1, "verkaufen"), ereignis("b", 2, "abgegeben"),
            ereignis("c", 3, "spenden"), ereignis("d", 4, "quatsch"),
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
    verlauf = status_verlauf([vormerkung("a", 1), ereignis("b", 2, wert)])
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


@pytest.mark.parametrize("weg", [S.VERKAUFEN, S.ANTIQUARIAT, S.SPENDEN, S.OFFEN])
def test_abgegeben_bleibt_auch_wenn_sich_der_weg_aendert(weg):
    alle = [urteil("a", 1, "doch_verkaufen"), ereignis("b", 2, "abgegeben")]
    verlauf = status_verlauf(alle, weg=weg)
    assert verlauf.status == S.ABGEGEBEN and verlauf.abgelehnt == ()


@pytest.mark.parametrize("wert", ["spenden", "antiquariat", "abgegeben", "offen"])
def test_juengerer_status_gilt_ueber_der_entscheidung(wert):
    assert status_verlauf([urteil("a", 1, "behalten"), ereignis("b", 2, wert)]).status == wert


@pytest.mark.parametrize("art", ["behalten", "familie", "archiv_bibliothek", "antiquariat"])
def test_verkaufen_hebt_die_entscheidung_nicht_auf(art):
    verlauf = status_verlauf([urteil("a", 1, art), ereignis("b", 2, "verkaufen")])
    assert [e.kennung for e in verlauf.abgelehnt] == ["b"]


def markiert(kennung, minuten, art):
    return Ereignis(kennung, "geraet-1", T + timedelta(minutes=minuten), "vorgemerkt", (art, None))


def test_doch_verkaufen_muss_jede_vormerkung_von_hand_decken():
    marken = [markiert("a", 1, "geld"), markiert("b", 2, None)]
    teils = status_verlauf(marken + [urteil("c", 3, ("doch_verkaufen", ("unbestimmt",)))], weg=S.SPENDEN)
    assert teils.status == S.OFFEN
    ganz = urteil("c", 3, ("doch_verkaufen", ("geld", "unbestimmt")))
    assert status_verlauf(marken + [ganz], weg=S.SPENDEN).status == S.SPENDEN
    spaeter = status_verlauf(
        marken + [ganz, markiert("d", 4, "geld"), ereignis("e", 5, "verkaufen")])
    assert [e.kennung for e in spaeter.abgelehnt] == ["e"]


def test_unbekannte_entscheidung_wird_abgelegt_und_das_buch_bleibt_gesperrt():
    """Wie in `sperrangaben`: Die jüngste Entscheidung ist unbekannt, also ist nicht entschieden."""
    verlauf = status_verlauf([
        vormerkung("v", 0), urteil("a", 1, ("doch_verkaufen", ("unbestimmt",))),
        urteil("b", 2, "quatsch"), ereignis("c", 3, "verkaufen"),
    ])
    assert [e.kennung for e in verlauf.abgelehnt] == ["b", "c"]
    assert verlauf.status == S.OFFEN


def test_die_zeit_ordnet_nicht_die_kennung():
    """Echte Kennungen sind UUIDs: Das spätere Ereignis hat hier die kleinere."""
    verlauf = status_verlauf([ereignis("zzz", 1, "verkaufen"), ereignis("aaa", 2, "antiquariat")])
    assert verlauf.status == S.ANTIQUARIAT


def test_vorhandenes_buch_behaelt_seinen_status_bei_einer_entscheidung():
    assert status_verlauf([urteil("a", 1, "behalten")], start=S.VORHANDEN).status == S.VORHANDEN


def test_derselbe_status_waehrend_der_sperre_ist_keine_ablehnung():
    verlauf = status_verlauf(
        [ereignis("a", 1, "verkaufen"), vormerkung("b", 2), ereignis("c", 3, "verkaufen")])
    assert verlauf.status == S.VERKAUFEN and verlauf.abgelehnt == ()


def test_abgegeben_nimmt_nur_ein_mensch_und_nur_auf_offen_zurueck():
    alle = [ereignis("a", 1, "abgegeben"), urteil("b", 2, "behalten"), ereignis("c", 3, "verkaufen")]
    assert status_verlauf(alle).status == S.ABGEGEBEN
    zurueck = status_verlauf(alle + [ereignis("d", 4, "offen")])
    assert zurueck.status == S.OFFEN and zurueck.von_hand


def test_abgegeben_fuehrt_nur_auf_den_anfang_des_zwecks_zurueck():
    """Beim Auflösen „offen“, in der Bibliothek „vorhanden“."""
    assert not wechsel_erlaubt(S.ABGEGEBEN, S.VORHANDEN)
    assert wechsel_erlaubt(S.ABGEGEBEN, S.VORHANDEN, anfang=S.VORHANDEN)
    assert not wechsel_erlaubt(S.ABGEGEBEN, S.OFFEN, anfang=S.VORHANDEN)
    alle = [ereignis("a", 1, "abgegeben"), ereignis("b", 2, "offen"), ereignis("c", 3, "vorhanden")]
    bibliothek = status_verlauf(alle, S.VORHANDEN)
    assert bibliothek.status == S.VORHANDEN
    assert [e.kennung for e in bibliothek.abgelehnt] == ["b"]
    aufloesen = status_verlauf(alle[:2])
    assert aufloesen.status == S.OFFEN and aufloesen.abgelehnt == ()


def angekommen(e, minuten):
    return replace(e, empfangen=T + timedelta(minutes=minuten))


def test_eine_spaet_eingetroffene_vormerkung_nimmt_abgegeben_nicht_zurueck():
    """Der Server hat „abgegeben“ angenommen, bevor er die ältere Vormerkung kannte."""
    abgegeben = angekommen(ereignis("a", 10, "abgegeben"), 11)
    spaet = angekommen(vormerkung("v", 5), 20)
    verlauf = status_verlauf([spaet, abgegeben])
    assert verlauf.status == S.ABGEGEBEN and verlauf.abgelehnt == ()
    # War sie vorher da, sperrt sie
    frueh = angekommen(vormerkung("v", 5), 6)
    assert status_verlauf([frueh, abgegeben]).abgelehnt == (abgegeben,)
    # Nur „abgegeben“ ist unwiderruflich
    verkaufen = angekommen(ereignis("b", 10, "verkaufen"), 11)
    assert status_verlauf([spaet, verkaufen]).abgelehnt == (verkaufen,)


def test_empfangen_ohne_zeitzone_wird_abgewiesen():
    with pytest.raises(ValueError):
        replace(ereignis("a", 1, "offen"), empfangen=datetime(2030, 1, 1))
