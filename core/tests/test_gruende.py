"""Gründe für besondere Bücher nennt nur ein Mensch; und wann ein Buch als geprüft gilt."""
from datetime import datetime, timedelta, timezone

import pytest

from kolophon_core.besondere import Art, Grund
from kolophon_core.buch import Buch
from kolophon_core.hinweise import TITEL_FEHLT, VON_HAND, alle_gruende, pruefstand, vereinigt
from kolophon_core.korrekturen import Ereignis
from kolophon_core.zweitexemplar import nur_von_menschen

T = datetime(2030, 1, 1, tzinfo=timezone.utc)


def um(minuten):
    return T + timedelta(minutes=minuten)


def buch(**werte):
    """Ein Buch mit Titel: Ohne ihn gilt es nie als geprüft."""
    return Buch("e1", **({"titel": "Ein Titel"} | werte))


def vormerkung(kennung="v1", minuten=1, art="geld", grund="Zettel"):
    return Ereignis(kennung, "g", um(minuten), "vorgemerkt", (art, grund))


def zeile(art, quelle, ausloeser, minuten=0):
    return Grund(art, um(minuten), quelle, ausloeser, "g", "b", 0.5)


def pruefe(buch=buch(), ereignisse=(), bisher=(), eingeordnet=True, ungueltig=(), **anders):
    stand = dict(katalog_offen=(), nachfotos_offen=(), foto_gescheitert=()) | anders
    return alle_gruende(
        [buch], {"e1": ereignisse}, bisher={"e1": bisher},
        eingeordnet={"e1"} if eingeordnet else (), ungueltig=ungueltig, **stand)["e1"]


def test_von_selbst_entsteht_kein_grund():
    """Weder Alter noch Reihe noch Merkmale merken ein Buch vor."""
    alt = buch(jahr=1700, reihe="Lampen", band="1", merkmale=frozenset({"sammlung", "erstausgabe_moeglich"}))
    ergebnis = pruefe(alt)
    assert (ergebnis.gruende, ergebnis.geprueft) == ((), True)


def test_jede_vormerkung_ist_ein_grund_und_verschwindet_nie():
    erster = pruefe(ereignisse=[vormerkung(), vormerkung("v2", 4, "selten", " ")])
    assert [(g.quelle, g.art, g.ausloeser, g.zeitpunkt, g.grund) for g in erster.gruende] == [
        ("hand", Art.GELD, "v1", um(1), "Zettel"), ("hand", Art.SELTEN, "v2", um(4), None)]
    # Auch ohne das Ereignis und ohne das Buch bleibt die Zeile
    assert pruefe(bisher=erster.gruende).gruende == erster.gruende
    spaeter = alle_gruende([], {}, bisher={"e1": erster.gruende}, katalog_offen=(),
                           nachfotos_offen=(), foto_gescheitert=(), eingeordnet=(), ungueltig=())
    assert spaeter["e1"].gruende == erster.gruende and not spaeter["e1"].geprueft


def test_reihenfolge_und_wiederholung_sind_egal():
    marken = [vormerkung(), vormerkung("v2", 4, "selten")]
    erster = pruefe(ereignisse=marken)
    assert pruefe(ereignisse=marken[::-1] * 2, bisher=erster.gruende) == erster


def test_der_aelteste_zeitpunkt_bleibt_und_der_inhalt_ist_aktuell():
    alt = zeile("geld", "regel", "geld/zweitexemplar/x", 1)
    neu = Grund("geld", um(9), "regel", "geld/zweitexemplar/x", "neu", "b", 1.0)
    (grund,) = vereinigt([alt], [neu])
    assert (grund.zeitpunkt, grund.grund) == (um(1), "neu")


def test_die_bisherigen_zeilen_duerfen_nicht_vergessen_werden():
    with pytest.raises(TypeError):
        alle_gruende([], {}, katalog_offen=(), nachfotos_offen=(), foto_gescheitert=(),
                     eingeordnet=(), ungueltig=())


# --- Was Regeln und KI früher geschrieben haben ---

VON_REGEL_UND_KI = [
    zeile("selten", "regel", "selten/selten"),
    zeile("historisch", "regel", "historisch/alter"),
    zeile("regional_thematisch", "regel", "regional_thematisch/themen/zweitexemplar"),
    zeile("zusammenhang", "regel", "zusammenhang/reihe"),
    zeile("persoenlich", "ki", "0f/0"),
]


def test_zeilen_aus_regel_und_ki_zaehlen_nicht_mehr():
    hand = zeile("geld", "hand", "v1")
    assert nur_von_menschen({"e1": [*VON_REGEL_UND_KI, hand]}) == {"e1": (hand,)}


@pytest.mark.parametrize("von_hand, art, bleibt", [
    ((), "selten", False),  # beim Gegenstück nur aus Regel oder KI
    (("selten",), "selten", True),
    (("geld",), "selten", False),  # eine andere Art von Hand trägt diese Zeile nicht
    # Regeln und KI nannten nie `unbestimmt`: von Hand ohne Angabe oder nur eine Entscheidung
    ((), "unbestimmt", True),
])
def test_vom_zweiten_exemplar_bleibt_nur_was_ein_mensch_nannte(von_hand, art, bleibt):
    kopie = zeile(art, "regel", f"{art}/zweitexemplar/e2")
    gegenstueck = [*VON_REGEL_UND_KI, *(zeile(a, "hand", f"v-{a}") for a in von_hand)]
    assert nur_von_menschen({"e1": [kopie], "e2": gegenstueck})["e1"] == ((kopie,) if bleibt else ())
    # ohne jede Zeile beim Gegenstück ebenso
    if not von_hand:
        assert nur_von_menschen({"e1": [kopie]})["e1"] == ((kopie,) if bleibt else ())


# --- Wann ein Buch als geprüft gilt ---


@pytest.mark.parametrize("anders, erwartet", [
    ({}, (True, None)),
    ({"bekannt": False}, (False, None)),
    ({"katalog_offen": True, "titel_bekannt": False}, (False, None)),  # der Titel kann noch kommen
    ({"nachfotos_offen": True, "titel_bekannt": False}, (False, None)),
    ({"antwort_brauchbar": None}, (False, None)),  # die Antwort kommt noch
    ({"titel_bekannt": False}, (False, TITEL_FEHLT)),
    ({"titel_bekannt": False, "antwort_brauchbar": None}, (False, None)),  # erst die KI
    ({"titel_bekannt": False, "antwort_brauchbar": False}, (False, TITEL_FEHLT)),
    ({"antwort_brauchbar": False}, (False, VON_HAND)),
    ({"foto_gescheitert": True}, (False, VON_HAND)),
    ({"foto_gescheitert": True, "titel_bekannt": False}, (False, TITEL_FEHLT)),
    ({"foto_gescheitert": True, "antwort_brauchbar": None}, (False, None)),  # erst die KI
    ({"foto_gescheitert": True, "nachfotos_offen": True}, (False, None)),  # erst das nächste Foto
])
def test_was_als_noch_nicht_geprueft_gilt(anders, erwartet):
    """GR1, B1: eine Stelle. Ein Hindernis löst sich nicht durch Warten."""
    stand = pruefstand(**{"bekannt": True, "katalog_offen": False, "nachfotos_offen": False,
                          "foto_gescheitert": False, "titel_bekannt": True,
                          "antwort_brauchbar": True} | anders)
    assert (stand.geprueft, stand.hindernis) == erwartet


def test_geprueft_erst_mit_antwort_und_katalog():
    assert pruefe().geprueft
    assert not pruefe(eingeordnet=False).geprueft
    assert not pruefe(katalog_offen={"e1"}).geprueft
    assert not pruefe(nachfotos_offen={"e1"}).geprueft


def test_ein_gescheitertes_nachfoto_laesst_nichts_als_geprueft_gelten():
    """G4: Was auf ihm zu sehen war, hat niemand gesehen."""
    ergebnis = pruefe(foto_gescheitert={"e1"})
    assert (ergebnis.geprueft, ergebnis.hindernis) == (False, VON_HAND)


def test_ohne_antwort_oder_ohne_titel():
    """G1: Eine ausstehende Antwort ist kein Fall für einen Menschen."""
    assert pruefe(Buch("e1"), eingeordnet=False).hindernis is None
    assert pruefe(Buch("e1"), eingeordnet=False, ungueltig={"e1"}).hindernis == TITEL_FEHLT
    assert pruefe(Buch("e1")).hindernis == TITEL_FEHLT
    assert pruefe(eingeordnet=False, ungueltig={"e1"}).hindernis == VON_HAND
    assert pruefe(eingeordnet=False).hindernis is None
    # Eine brauchbare Antwort geht vor, auch wenn das Nachfragen aufgegeben wurde
    assert pruefe(ungueltig={"e1"}).geprueft
