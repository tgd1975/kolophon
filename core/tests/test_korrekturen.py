from datetime import datetime, timedelta, timezone

import pytest
from hypothesis import given, strategies as st

from kolophon_core.korrekturen import Ereignis, KiAngabe, aktueller_stand

T = datetime(2030, 1, 1, tzinfo=timezone.utc)


def ki(kennung, minuten, wert, feld="titel"):
    return KiAngabe(kennung, T + timedelta(minutes=minuten), feld, wert)


def ereignis(kennung, minuten, wert, feld="titel"):
    return Ereignis(kennung, "geraet-1", T + timedelta(minutes=minuten), feld, wert)


def test_bestaetigt_schlaegt_ki_auch_wenn_ki_spaeter_kommt():
    stand = aktueller_stand([ki("k1", 0, "Nebelsae"), ki("k2", 100, "Nebelmeer")],
                            [ereignis("e1", 10, "Nebelsee")])
    assert stand["titel"].wert == "Nebelsee"
    assert stand["titel"].bestaetigt


def test_juengste_aenderung_je_feld():
    stand = aktueller_stand(
        [ki("k1", 0, "alt"), ki("k2", 1, "neu"), ki("k3", 0, 1999, "jahr")],
        [ereignis("e1", 2, "Regal 1", "notiz"), ereignis("e2", 3, "Regal 2", "notiz")],
    )
    assert stand["titel"].wert == "neu" and not stand["titel"].bestaetigt
    assert stand["notiz"].wert == "Regal 2"
    assert stand["jahr"].wert == 1999


def test_bestaetigt_leer_schlaegt_ki():
    stand = aktueller_stand([ki("k1", 5, "erfunden")], [ereignis("e1", 1, None)])
    assert stand["titel"].wert is None and stand["titel"].bestaetigt


def test_doppelte_kennung_zaehlt_einmal():
    erst = ereignis("e1", 1, "a")
    stand = aktueller_stand([], [erst, ereignis("e2", 2, "b"), ereignis("e1", 3, "a")])
    assert stand["titel"].wert == "b"


def test_zeit_ohne_zeitzone_wird_abgewiesen():
    with pytest.raises(ValueError):
        Ereignis("e1", "g", datetime(2030, 1, 1), "titel", "a")
    with pytest.raises(ValueError):
        KiAngabe("k1", datetime(2030, 1, 1), "titel", "a")


aenderungen = st.lists(
    st.tuples(st.sampled_from(["a", "b", "c", "d"]), st.integers(0, 3),
              st.sampled_from(["x", "y", None]), st.sampled_from(["titel", "notiz"])),
    max_size=8,
)


@given(aenderungen, aenderungen, st.randoms(use_true_random=False))
def test_reihenfolge_und_wiederholung_sind_egal(rohe_ki, rohe_ereignisse, zufall):
    angaben = [ki(*r) for r in rohe_ki]
    ereignisse = [ereignis(*r) for r in rohe_ereignisse]
    erwartet = aktueller_stand(angaben, ereignisse)
    angaben_doppelt, ereignisse_doppelt = angaben * 2, ereignisse * 2
    zufall.shuffle(angaben_doppelt)
    zufall.shuffle(ereignisse_doppelt)
    assert aktueller_stand(angaben_doppelt, ereignisse_doppelt) == erwartet


def test_eine_ki_antwort_liefert_mehrere_felder():
    stand = aktueller_stand([ki("k1", 0, "Nebelsee"), ki("k1", 0, 1999, "jahr")], [])
    assert (stand["titel"].wert, stand["jahr"].wert) == ("Nebelsee", 1999)


def test_ein_ereignis_kann_mehrere_felder_setzen():
    stand = aktueller_stand([], [ereignis("e1", 0, "Nebelsee"), ereignis("e1", 0, 1999, "jahr")])
    assert (stand["titel"].wert, stand["jahr"].wert) == ("Nebelsee", 1999)


@pytest.mark.parametrize("quelle", ["mensch", "ki"])
def test_die_zeit_ordnet_nicht_die_kennung(quelle):
    """Echte Kennungen sind UUIDs: Die spätere Änderung hat hier die kleinere."""
    if quelle == "ki":
        stand = aktueller_stand([ki("zzz", 0, "alt"), ki("aaa", 5, "neu")], [])
    else:
        stand = aktueller_stand([], [ereignis("zzz", 0, "alt"), ereignis("aaa", 5, "neu")])
    assert stand["titel"].wert == "neu"
