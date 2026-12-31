from datetime import datetime, timedelta, timezone

import pytest
from hypothesis import given, strategies as st

from kolophon_core.besondere import Art, Hinweis
from kolophon_core.isbn_listen import Listenposten, isbn_listen
from kolophon_core.ereignisse import AppEreignis, je_exemplar
from kolophon_core.korrekturen import Ereignis, KiAngabe, aktueller_stand
from kolophon_core.sperre import (
    Entscheidung, Entscheidungsart, Sperrangaben, ablehnungsgrund, sperrangaben,
    status_mit_sperre, verkaufsfreigabe,
)
from kolophon_core.status import Status

T = datetime(2030, 1, 1, tzinfo=timezone.utc)
HINWEIS = Hinweis(Art.SELTEN, "Keine Treffer", "Katalogtreffer: 0", 0.3)
ISBN = "9783000000010"


ALLE_ARTEN = frozenset(a.value for a in Art)


def sperre(status=Status.OFFEN, hinweise=(), **angaben):
    return Sperrangaben(status, hinweise, **angaben)


def darf(**angaben):
    return verkaufsfreigabe(sperre(**angaben)).darf


def entscheidung(art, minuten=0, arten=None):
    """Die App schickt bei „doch verkaufen“ die Arten aller angezeigten Gründe mit."""
    if arten is None:
        arten = ALLE_ARTEN if art == Entscheidungsart.DOCH_VERKAUFEN else frozenset()
    return Entscheidung(art, T + timedelta(minutes=minuten), arten)


def test_unauffaelliges_buch_darf():
    assert darf()
    assert darf(status=Status.VERKAUFEN)


def test_vorgemerkt_und_unentschieden_heisst_nein():
    freigabe = verkaufsfreigabe(sperre(Status.VERKAUFEN, hinweise=(HINWEIS,)))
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


def posten(nummer, *, ordnung=(), isbn=ISBN, **angaben):
    return Listenposten(f"e{nummer:04}", isbn,
                        sperre(**{"status": Status.VERKAUFEN, **angaben}), ordnung)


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


@pytest.mark.parametrize("status", [s for s in Status if s is not Status.VERKAUFEN])
def test_nur_der_status_verkaufen_kommt_in_die_liste(status):
    assert isbn_listen([posten(1, status=status)], 100) == ()


def test_zwei_verschiedene_isbn_zu_einem_buch_werden_nicht_geraten():
    assert isbn_listen([posten(1), posten(1, isbn="9780000000064")], 100) == ()


def test_status_mit_sperre():
    assert status_mit_sperre(sperre(Status.OFFEN, hinweise=(HINWEIS,))) == Status.ZURUECKGEHALTEN
    assert status_mit_sperre(sperre(Status.VERKAUFEN, vorgemerkt_um=T)) == Status.ZURUECKGEHALTEN
    frei = sperre(Status.OFFEN, hinweise=(HINWEIS,),
                        entscheidung=entscheidung(Entscheidungsart.DOCH_VERKAUFEN))
    assert status_mit_sperre(frei) == Status.OFFEN
    assert status_mit_sperre(sperre(Status.ENTNOMMEN, vorgemerkt_um=T)) == Status.ENTNOMMEN
    assert status_mit_sperre(sperre(Status.ABGEGEBEN, vorgemerkt_um=T)) == Status.ABGEGEBEN
    for status in (Status.ANTIQUARIAT, Status.SPENDEN):
        assert status_mit_sperre(sperre(status, vorgemerkt_um=T)) == Status.ZURUECKGEHALTEN
        behalten = entscheidung(Entscheidungsart.BEHALTEN, 1)
        assert status_mit_sperre(sperre(status, vorgemerkt_um=T, entscheidung=behalten)) == status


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
    assert ablehnungsgrund(art, daten, sperre(**angaben)) == "vorgemerkt"


@pytest.mark.parametrize("art, daten", ERLAUBT)
def test_diese_ereignisse_bleiben_erlaubt(art, daten):
    assert ablehnungsgrund(art, daten, sperre(Status.OFFEN, vorgemerkt_um=T)) is None


@pytest.mark.parametrize("art, daten", GESPERRT)
def test_nach_der_entscheidung_lehnt_die_vormerkung_nichts_mehr_ab(art, daten):
    angaben = Sperrangaben(Status.OFFEN, (HINWEIS,), T, entscheidung(Entscheidungsart.DOCH_VERKAUFEN, 1))
    assert ablehnungsgrund(art, daten, angaben) is None
    assert ablehnungsgrund(art, daten, sperre(Status.OFFEN)) is None


def test_sperrangaben_aus_dem_stand():
    stand = aktueller_stand([], [
        Ereignis("a", "g", T, "vorgemerkt", ("selten", None)),
        Ereignis("b", "g", T + timedelta(minutes=1), "entscheidung", ("doch_verkaufen", ("selten",))),
    ])
    angaben = sperrangaben(stand, Status.OFFEN, (HINWEIS,))
    assert angaben == Sperrangaben(
        Status.OFFEN, (HINWEIS,), T,
        entscheidung(Entscheidungsart.DOCH_VERKAUFEN, 1, frozenset({"selten"})), "selten",
    )
    assert sperrangaben({}, Status.OFFEN, ()) == sperre(Status.OFFEN)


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
        (HINWEIS,) if mit_hinweis else (),
        vorgemerkt_um=None if von_hand is None else T + timedelta(minutes=von_hand),
        entscheidung=None if urteil is None else entscheidung(*urteil),
    )
    if verkaufsfreigabe(angaben).darf:
        assert status in (Status.OFFEN, Status.VERKAUFEN)
        if mit_hinweis or von_hand is not None:
            assert angaben.entscheidung.art is Entscheidungsart.DOCH_VERKAUFEN
        if von_hand is not None:
            assert angaben.vorgemerkt_um < angaben.entscheidung.zeitpunkt


def test_hinweise_duerfen_nicht_vergessen_werden():
    with pytest.raises(TypeError):
        Sperrangaben(Status.OFFEN)
    with pytest.raises(TypeError):
        sperrangaben({}, Status.OFFEN)


@pytest.mark.parametrize(
    "wert", ["doch_verkaufen", ("doch_verkaufen", ("selten",)), "quatsch", None, 7]
)
def test_eine_ki_angabe_hebt_die_sperre_nie_auf(wert):
    ki = [KiAngabe("k1", T + timedelta(days=1), "entscheidung", wert),
          KiAngabe("k1", T + timedelta(days=1), "angenommen", True)]
    menschlich = [Ereignis("a", "g", T, "vorgemerkt", (None, None))]
    for ereignisse in ([], menschlich):
        angaben = sperrangaben(aktueller_stand(ki, ereignisse), Status.OFFEN, (HINWEIS,))
        assert angaben.entscheidung is None and not angaben.ankauf_gemeldet
        assert not verkaufsfreigabe(angaben).darf


@pytest.mark.parametrize("wert", ["quatsch", None, 7, (), ("quatsch", None)])
def test_unbekannte_entscheidung_heisst_nicht_entschieden(wert):
    stand = aktueller_stand([], [Ereignis("a", "g", T, "entscheidung", wert)])
    angaben = sperrangaben(stand, Status.OFFEN, (HINWEIS,))
    assert angaben.entscheidung is None
    assert not verkaufsfreigabe(angaben).darf


def hinweis(art):
    return Hinweis(art, "g", "b", 0.5)


def doch_verkaufen(*arten):
    return entscheidung(Entscheidungsart.DOCH_VERKAUFEN, arten=frozenset(arten))


def test_doch_verkaufen_gilt_nur_fuer_die_gesehenen_arten():
    gesehen = doch_verkaufen("selten", "unbestimmt")
    # auch für spätere Gründe derselben Art
    assert darf(hinweise=(hinweis(Art.SELTEN), hinweis(Art.UNBESTIMMT)), entscheidung=gesehen)
    neu = sperre(hinweise=(HINWEIS, hinweis(Art.PERSOENLICH)), entscheidung=gesehen)
    freigabe = verkaufsfreigabe(neu)
    assert not freigabe.darf and "persoenlich" in freigabe.grund
    assert status_mit_sperre(neu) == Status.ZURUECKGEHALTEN
    assert ablehnungsgrund("status_geaendert", {"status": "spenden"}, neu) == "vorgemerkt"


def test_leere_arten_decken_nichts():
    assert not darf(hinweise=(HINWEIS,), entscheidung=doch_verkaufen())
    assert not darf(vorgemerkt_um=T - timedelta(minutes=1), entscheidung=doch_verkaufen())
    assert darf(entscheidung=doch_verkaufen())


def test_vormerkung_von_hand_zaehlt_mit_ihrer_art():
    davor = T - timedelta(minutes=1)
    assert darf(vorgemerkt_um=davor, vorgemerkt_art="geld", entscheidung=doch_verkaufen("geld"))
    assert not darf(vorgemerkt_um=davor, vorgemerkt_art="geld", entscheidung=doch_verkaufen("selten"))
    assert not darf(vorgemerkt_um=davor, entscheidung=doch_verkaufen("geld"))


@pytest.mark.parametrize("wert, art", [(("geld", "g"), "geld"), ((None, None), "unbestimmt"),
                                       (("teuer", None), "unbestimmt")])
def test_art_der_vormerkung_kommt_aus_dem_ereignis(wert, art):
    stand = aktueller_stand([], [Ereignis("a", "g", T, "vorgemerkt", wert)])
    assert sperrangaben(stand, Status.OFFEN, ()).vorgemerkt_art == art


@pytest.mark.parametrize(
    "wert, arten",
    [(("doch_verkaufen", ("selten", "teuer")), {"selten"}), (("doch_verkaufen", None), set()),
     ("doch_verkaufen", set())],
)
def test_arten_kommen_aus_dem_ereignis(wert, arten):
    stand = aktueller_stand([], [Ereignis("a", "g", T, "entscheidung", wert)])
    assert sperrangaben(stand, Status.OFFEN, ()).entscheidung.arten == arten


ANDERE = ["behalten", "familie", "archiv_bibliothek", "antiquariat"]


@pytest.mark.parametrize("urteil", ANDERE)
@pytest.mark.parametrize(
    "art, daten",
    [("paket_zugeordnet", dict(paket="P1")), ("ankauf_gemeldet", dict(angenommen=True)),
     ("status_geaendert", dict(status="verkaufen"))],
)
def test_nach_einer_anderen_entscheidung_bleibt_der_verkauf_gesperrt(art, daten, urteil):
    angaben = sperre(hinweise=(HINWEIS,), entscheidung=entscheidung(Entscheidungsart(urteil)))
    assert ablehnungsgrund(art, daten, angaben) == "vorgemerkt"


@pytest.mark.parametrize("urteil", ANDERE)
@pytest.mark.parametrize("status", ["spenden", "antiquariat", "abgegeben"])
def test_nach_der_entscheidung_darf_das_buch_weg(status, urteil):
    angaben = sperre(hinweise=(HINWEIS,), entscheidung=entscheidung(Entscheidungsart(urteil)))
    assert ablehnungsgrund("status_geaendert", {"status": status}, angaben) is None


@pytest.mark.parametrize("status", [Status.SPENDEN, Status.ENTNOMMEN, Status.ANTIQUARIAT])
def test_paket_und_ankauf_nur_fuer_buecher_im_verkauf(status):
    assert ablehnungsgrund("paket_zugeordnet", {"paket": "P1"}, sperre(status)) == "vorgemerkt"
    assert ablehnungsgrund("ankauf_gemeldet", {"angenommen": True}, sperre(status)) == "vorgemerkt"


def test_nach_doch_verkaufen_geht_das_paket_sofort_durch():
    """contracts/: Die Tabelle `verkauf` zeigt bis zum nächsten Lauf noch „zurückgehalten“."""
    angaben = sperre(Status.ZURUECKGEHALTEN, (HINWEIS,),
                     entscheidung=entscheidung(Entscheidungsart.DOCH_VERKAUFEN))
    assert ablehnungsgrund("paket_zugeordnet", {"paket": "P1"}, angaben) is None
    assert ablehnungsgrund("paket_zugeordnet", {"paket": "P1"},
                           sperre(Status.ZURUECKGEHALTEN, (HINWEIS,))) == "vorgemerkt"


def test_ankauf_darf_nach_dem_versand_gemeldet_werden():
    abgegeben = sperre(Status.ABGEGEBEN)
    assert ablehnungsgrund("ankauf_gemeldet", {"angenommen": True}, abgegeben) is None
    assert ablehnungsgrund("paket_zugeordnet", {"paket": "P1"}, abgegeben) == "vorgemerkt"
    assert ablehnungsgrund("ankauf_gemeldet", {"angenommen": True},
                           sperre(Status.ABGEGEBEN, (HINWEIS,))) == "vorgemerkt"


def test_mit_ankaufsergebnis_kommt_das_buch_in_keine_neue_liste():
    assert isbn_listen([posten(1, ankauf_gemeldet=True)], 100) == ()
    # Das Paket dazu darf noch zugeordnet werden
    angaben = sperre(Status.VERKAUFEN, ankauf_gemeldet=True)
    assert verkaufsfreigabe(angaben).darf
    assert ablehnungsgrund("paket_zugeordnet", {"paket": "P1"}, angaben) is None


@pytest.mark.parametrize("wert, gemeldet", [(True, True), (False, True), ("ja", False), (None, False)])
def test_jedes_ankaufsergebnis_zaehlt(wert, gemeldet):
    stand = aktueller_stand([], [Ereignis("a", "g", T, "angenommen", wert)])
    assert sperrangaben(stand, Status.OFFEN, ()).ankauf_gemeldet is gemeldet


@pytest.mark.parametrize("art_des_werts", [None, "geld"])
def test_vormerkung_am_exemplar_sperrt_genau_dieses_bis_zur_liste(art_des_werts):
    """Vom Ereignis der App bis zur ISBN-Liste."""
    ereignis = AppEreignis("a", "g", T, "vorgemerkt",
                           dict(exemplar="e0001", art_des_werts=art_des_werts, grund="Zettel"))
    zuordnung = je_exemplar([ereignis], {}, {})
    assert set(zuordnung.je_exemplar) == {"e0001"} and zuordnung.offen == ()
    alle = []
    for nummer in (1, 2):
        stand = aktueller_stand([], zuordnung.je_exemplar.get(f"e{nummer:04}", ()))
        alle.append(Listenposten(f"e{nummer:04}", ISBN,
                                 sperrangaben(stand, Status.VERKAUFEN, ())))
    assert [e.exemplar for e in isbn_listen(alle, 100)[0]] == ["e0002"]


def test_sortierung_vertraegt_leere_stellen():
    bloecke = isbn_listen(
        [posten(1, ordnung=("K01", "B2", 1)), posten(2, ordnung=("K01", None, None)),
         posten(3, ordnung=("K01", None, 2))], 100,
    )
    assert [e.exemplar for e in bloecke[0]] == ["e0002", "e0003", "e0001"]


def test_bloecke_hoechstens_hundert():
    with pytest.raises(ValueError):
        isbn_listen([posten(1)], 101)
