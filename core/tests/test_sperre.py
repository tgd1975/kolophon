from datetime import datetime, timedelta, timezone

import pytest
from hypothesis import given, strategies as st

from kolophon_core.besondere import Art, Hinweis
from kolophon_core.isbn_listen import Listenposten, isbn_listen
from kolophon_core.korrekturen import Ereignis, aktueller_stand
from kolophon_core.sperre import (
    Entscheidung, Entscheidungsart, Sperrangaben, ablehnungsgrund, sperrangaben,
    status_mit_sperre, verkaufsfreigabe,
)
from kolophon_core.status import Status

T = datetime(2030, 1, 1, tzinfo=timezone.utc)
HINWEIS = Hinweis(Art.SELTEN, "Keine Treffer", "Katalogtreffer: 0", 0.3)
ISBN = "9783000000010"


def darf(**angaben):
    return verkaufsfreigabe(Sperrangaben(**{"status": Status.OFFEN, **angaben})).darf


def entscheidung(art, minuten=0):
    return Entscheidung(art, T + timedelta(minutes=minuten))


def test_unauffaelliges_buch_darf():
    assert darf()
    assert darf(status=Status.VERKAUFEN)


def test_vorgemerkt_und_unentschieden_heisst_nein():
    freigabe = verkaufsfreigabe(Sperrangaben(Status.VERKAUFEN, hinweise=(HINWEIS,)))
    assert not freigabe.darf
    assert freigabe.grund
    assert not darf(vorgemerkt_um=T)


def test_nur_die_entscheidung_verkaufen_gibt_frei():
    assert darf(hinweise=(HINWEIS,), entscheidung=entscheidung(Entscheidungsart.DOCH_VERKAUFEN))
    for art in Entscheidungsart:
        if art is not Entscheidungsart.DOCH_VERKAUFEN:
            assert not darf(hinweise=(HINWEIS,), entscheidung=entscheidung(art))
            assert not darf(entscheidung=entscheidung(art))


def test_vormerkung_von_hand_nach_der_entscheidung_sperrt_wieder():
    verkaufen = entscheidung(Entscheidungsart.DOCH_VERKAUFEN, minuten=10)
    assert darf(vorgemerkt_um=T, entscheidung=verkaufen)
    assert not darf(vorgemerkt_um=T + timedelta(minutes=20), entscheidung=verkaufen)
    assert not darf(vorgemerkt_um=T + timedelta(minutes=10), entscheidung=verkaufen)


@pytest.mark.parametrize(
    "status", [s for s in Status if s not in (Status.OFFEN, Status.VERKAUFEN)]
)
def test_andere_status_sind_nie_enthalten(status):
    assert not darf(status=status)
    assert not darf(status=status, entscheidung=entscheidung(Entscheidungsart.DOCH_VERKAUFEN))


def posten(nummer, *, ordnung=(), isbn=ISBN, weg=Status.VERKAUFEN, **angaben):
    return Listenposten(f"e{nummer:04}", isbn, weg,
                        Sperrangaben(**{"status": Status.VERKAUFEN, **angaben}), ordnung)


def test_bloecke_zu_hundert_in_stabiler_reihenfolge():
    alle = [posten(n) for n in range(250)]
    bloecke = isbn_listen(alle, 100)
    assert [len(b) for b in bloecke] == [100, 100, 50]
    assert isbn_listen(list(reversed(alle)) + alle, 100) == bloecke
    assert bloecke[0][0].exemplar == "e0000"


def test_reihenfolge_nach_standort():
    bloecke = isbn_listen([posten(1, ordnung=("K02", 1)), posten(2, ordnung=("K01", 2))], 100)
    assert [e.exemplar for e in bloecke[0]] == ["e0002", "e0001"]


def test_gesperrte_und_ohne_gueltige_isbn_fehlen_in_der_liste():
    bloecke = isbn_listen(
        [posten(1), posten(2, hinweise=(HINWEIS,)), posten(3, vorgemerkt_um=T),
         posten(4, status=Status.ENTNOMMEN), posten(5, status=Status.ABGEGEBEN),
         posten(6, isbn=None), posten(7, isbn="123"), posten(8, isbn="3-00-000001-1")],
        100,
    )
    assert [(e.exemplar, e.isbn) for e in bloecke[0]] == [("e0001", ISBN), ("e0008", ISBN)]


def test_widerspruechliche_doppelte_angaben_sperren():
    bloecke = isbn_listen([posten(1), posten(1, vorgemerkt_um=T)], 100)
    assert bloecke == ()


def test_offene_buecher_nur_mit_weg_verkaufen():
    bloecke = isbn_listen(
        [posten(1, status=Status.OFFEN),
         posten(2, status=Status.OFFEN, weg=Status.SPENDEN),
         posten(3, status=Status.OFFEN, weg=Status.ANTIQUARIAT),
         posten(4, status=Status.OFFEN, weg=Status.OFFEN),
         posten(5, weg=Status.ANTIQUARIAT)],  # von Hand auf „verkaufen“ gesetzt
        100,
    )
    assert [e.exemplar for e in bloecke[0]] == ["e0001", "e0005"]


def test_zwei_verschiedene_isbn_zu_einem_buch_werden_nicht_geraten():
    assert isbn_listen([posten(1), posten(1, isbn="9780000000064")], 100) == ()


def test_status_mit_sperre():
    assert status_mit_sperre(Sperrangaben(Status.OFFEN, hinweise=(HINWEIS,))) == Status.ZURUECKGEHALTEN
    assert status_mit_sperre(Sperrangaben(Status.VERKAUFEN, vorgemerkt_um=T)) == Status.ZURUECKGEHALTEN
    frei = Sperrangaben(Status.OFFEN, hinweise=(HINWEIS,),
                        entscheidung=entscheidung(Entscheidungsart.DOCH_VERKAUFEN))
    assert status_mit_sperre(frei) == Status.OFFEN
    assert status_mit_sperre(Sperrangaben(Status.ENTNOMMEN, vorgemerkt_um=T)) == Status.ENTNOMMEN
    assert status_mit_sperre(Sperrangaben(Status.ABGEGEBEN, vorgemerkt_um=T)) == Status.ABGEGEBEN
    for status in (Status.ANTIQUARIAT, Status.SPENDEN):
        assert status_mit_sperre(Sperrangaben(status, vorgemerkt_um=T)) == Status.ZURUECKGEHALTEN
        behalten = entscheidung(Entscheidungsart.BEHALTEN, 1)
        assert status_mit_sperre(Sperrangaben(status, vorgemerkt_um=T, entscheidung=behalten)) == status


VORGEMERKT = [
    dict(hinweise=(HINWEIS,)),
    dict(vorgemerkt_um=T),
    dict(vorgemerkt_um=T + timedelta(minutes=2),
         entscheidung=Entscheidung(Entscheidungsart.BEHALTEN, T + timedelta(minutes=1))),
]
GESPERRT = [
    ("status_geaendert", dict(status="spenden")),
    ("status_geaendert", dict(status="antiquariat")),
    ("status_geaendert", dict(status="abgegeben")),
    ("status_geaendert", dict(status="verkaufen")),
    ("paket_zugeordnet", dict(paket="P1")),
    ("ankauf_gemeldet", dict(angenommen=True)),
    ("ankauf_gemeldet", dict(angenommen=False)),
]
ERLAUBT = [
    ("status_geaendert", dict(status="zurueckgehalten")),
    ("status_geaendert", dict(status="entnommen")),
    ("status_geaendert", dict(status="offen")),
    ("paket_zugeordnet", dict(paket=None)),  # aus dem Paket nehmen
    ("entscheidung_besonders", dict(entscheidung="behalten")),
    ("vorgemerkt", dict(art_des_werts=None, grund=None)),
    ("isbn_gescannt", dict(isbn=ISBN)),
    ("angabe_korrigiert", dict(feld="titel", wert="Nebelsee")),
]


@pytest.mark.parametrize("angaben", VORGEMERKT)
@pytest.mark.parametrize("art, daten", GESPERRT)
def test_ereignis_zu_vorgemerktem_buch_wird_abgelehnt(angaben, art, daten):
    assert ablehnungsgrund(art, daten, Sperrangaben(Status.OFFEN, **angaben)) == "vorgemerkt"


@pytest.mark.parametrize("art, daten", ERLAUBT)
def test_diese_ereignisse_bleiben_erlaubt(art, daten):
    assert ablehnungsgrund(art, daten, Sperrangaben(Status.OFFEN, vorgemerkt_um=T)) is None


@pytest.mark.parametrize("art, daten", GESPERRT)
def test_nach_der_entscheidung_lehnt_die_vormerkung_nichts_mehr_ab(art, daten):
    angaben = Sperrangaben(Status.OFFEN, (HINWEIS,), T, entscheidung(Entscheidungsart.DOCH_VERKAUFEN, 1))
    assert ablehnungsgrund(art, daten, angaben) is None
    assert ablehnungsgrund(art, daten, Sperrangaben(Status.OFFEN)) is None


def test_sperrangaben_aus_dem_stand():
    stand = aktueller_stand([], [
        Ereignis("a", "g", T, "vorgemerkt", ("selten", None)),
        Ereignis("b", "g", T + timedelta(minutes=1), "entscheidung", "doch_verkaufen"),
    ])
    angaben = sperrangaben(stand, Status.OFFEN, (HINWEIS,))
    assert angaben == Sperrangaben(
        Status.OFFEN, (HINWEIS,), T, entscheidung(Entscheidungsart.DOCH_VERKAUFEN, 1)
    )
    assert sperrangaben({}, Status.OFFEN) == Sperrangaben(Status.OFFEN)


def test_leere_liste_und_falsche_blockgroesse():
    assert isbn_listen([], 100) == ()
    with pytest.raises(ValueError):
        isbn_listen([posten(1)], 0)


@given(
    st.sampled_from(list(Status)),
    st.booleans(),
    st.one_of(st.none(), st.integers(-5, 5)),
    st.one_of(st.none(), st.tuples(st.sampled_from(list(Entscheidungsart)), st.integers(-5, 5))),
)
def test_vorgemerkt_nie_in_der_liste_ohne_entscheidung(status, mit_hinweis, von_hand, urteil):
    angaben = Sperrangaben(
        status,
        hinweise=(HINWEIS,) if mit_hinweis else (),
        vorgemerkt_um=None if von_hand is None else T + timedelta(minutes=von_hand),
        entscheidung=None if urteil is None else entscheidung(*urteil),
    )
    if verkaufsfreigabe(angaben).darf:
        assert status in (Status.OFFEN, Status.VERKAUFEN)
        if mit_hinweis or von_hand is not None:
            assert angaben.entscheidung.art is Entscheidungsart.DOCH_VERKAUFEN
        if von_hand is not None:
            assert angaben.vorgemerkt_um < angaben.entscheidung.zeitpunkt
