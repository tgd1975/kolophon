from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest
from hypothesis import given, strategies as st

from kolophon_core.besondere import Art
from kolophon_core.isbn_listen import Listenposten, isbn_listen
from kolophon_core.ereignisse import AppEreignis, je_exemplar
from kolophon_core.korrekturen import Ereignis, KiAngabe, aktueller_stand
from kolophon_core.sperre import (
    Entscheidung, Entscheidungsart, Grund, Sperrangaben, ablehnungsgrund, geltende_entscheidung,
    neu_zu_entscheiden, pruefe_ereignis, sperrangaben, status_mit_sperre, urteil_zum_grund,
    verkaufsfreigabe,
)
from kolophon_core.hinweise import gruende_von_hand
from kolophon_core.status import Status, status_verlauf

T = datetime(2030, 1, 1, tzinfo=timezone.utc)
HINWEIS = Grund(Art.SELTEN, T, "regel", "selten/Keine Treffer")
ISBN = "9783000000010"


ALLE_ARTEN = frozenset(a.value for a in Art)


def sperre(status=Status.OFFEN, hinweise=(), geprueft=True, **angaben):
    return Sperrangaben(status, hinweise, geprueft=geprueft, **angaben)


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
    angaben = Sperrangaben(Status.OFFEN, (HINWEIS,), T, entscheidung(Entscheidungsart.DOCH_VERKAUFEN, 1),
                           geprueft=True)
    assert ablehnungsgrund(art, daten, angaben) is None
    assert ablehnungsgrund(art, daten, sperre(Status.OFFEN)) is None


def test_sperrangaben_aus_dem_stand():
    stand = aktueller_stand([], [
        Ereignis("a", "g", T, "vorgemerkt", ("selten", None)),
        Ereignis("b", "g", T + timedelta(minutes=1), "entscheidung", ("doch_verkaufen", ("selten",))),
    ])
    angaben = sperrangaben(stand, Status.OFFEN, (HINWEIS,), geprueft=True)
    assert angaben == sperre(
        Status.OFFEN, (HINWEIS,), vorgemerkt_um=T,
        entscheidung=entscheidung(Entscheidungsart.DOCH_VERKAUFEN, 1, frozenset({"selten"})),
        vorgemerkt_art="selten",
    )
    assert sperrangaben({}, Status.OFFEN, (), geprueft=True) == sperre(Status.OFFEN)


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
    angaben = sperre(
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
        angaben = sperrangaben(aktueller_stand(ki, ereignisse), Status.OFFEN, (HINWEIS,), geprueft=True)
        assert angaben.entscheidung is None and not angaben.ankauf_gemeldet
        assert not verkaufsfreigabe(angaben).darf


@pytest.mark.parametrize("wert", ["quatsch", None, 7, (), ("quatsch", None)])
def test_unbekannte_entscheidung_heisst_nicht_entschieden(wert):
    stand = aktueller_stand([], [Ereignis("a", "g", T, "entscheidung", wert)])
    angaben = sperrangaben(stand, Status.OFFEN, (HINWEIS,), geprueft=True)
    assert angaben.entscheidung is None
    assert not verkaufsfreigabe(angaben).darf


def hinweis(art):
    return Grund(art, T, "regel", f"{art}/g")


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
    assert sperrangaben(stand, Status.OFFEN, (), geprueft=True).vorgemerkt_art == art


@pytest.mark.parametrize(
    "wert, arten",
    [(("doch_verkaufen", ("selten", "teuer")), {"selten"}), (("doch_verkaufen", None), set()),
     ("doch_verkaufen", set())],
)
def test_arten_kommen_aus_dem_ereignis(wert, arten):
    stand = aktueller_stand([], [Ereignis("a", "g", T, "entscheidung", wert)])
    assert sperrangaben(stand, Status.OFFEN, (), geprueft=True).entscheidung.arten == arten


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
    """Die Pipeline gibt nicht frei; der Server lehnt laut contracts/ nur Gesperrtes ab."""
    assert not darf(status=status)
    assert ablehnungsgrund("paket_zugeordnet", {"paket": "P1"}, sperre(status)) is None
    assert ablehnungsgrund("ankauf_gemeldet", {"angenommen": True}, sperre(status)) is None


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
    assert not verkaufsfreigabe(abgegeben).darf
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
    assert sperrangaben(stand, Status.OFFEN, (), geprueft=True).ankauf_gemeldet is gemeldet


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
                                 sperrangaben(stand, Status.VERKAUFEN, (), geprueft=True)))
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


def test_ohne_einordnung_geht_nichts_in_den_verkauf():
    freigabe = verkaufsfreigabe(sperre(Status.VERKAUFEN, geprueft=False))
    assert not freigabe.darf and freigabe.grund == "Einordnung steht aus"
    assert isbn_listen([posten(1, geprueft=False)], 100) == ()
    # Die Zuordnung bleibt bestehen und wirkt später: kein Grund für den Server
    assert ablehnungsgrund("paket_zugeordnet", {"paket": "P1"}, sperre(geprueft=False)) is None


def test_die_pruefung_darf_nicht_vergessen_werden():
    with pytest.raises(TypeError):
        Sperrangaben(Status.OFFEN, ())
    with pytest.raises(TypeError):
        sperrangaben({}, Status.OFFEN, ())


# --- Die eine Regel für Server und Pipeline ---------------------------------------------

PAKET = ("paket_zugeordnet", dict(paket="P1"))


def app(art, minuten=0, kennung=None, **daten):
    daten.setdefault("exemplar", "e1")
    if daten["exemplar"] is None:
        del daten["exemplar"]
    return AppEreignis(kennung or f"{art}-{minuten}", "g", T + timedelta(minutes=minuten), art, daten)


def neu(art=PAKET[0], **daten):
    return app(art, 100, "neu", **(daten or PAKET[1]))


def grund(art="selten", minuten=0, quelle="regel"):
    return Grund(art, T + timedelta(minutes=minuten), quelle, f"{art}/{minuten}")


def urteil(entscheidung="doch_verkaufen", minuten=10, arten=("selten",), **daten):
    return app("entscheidung_besonders", minuten, entscheidung=entscheidung, arten=list(arten), **daten)


def pruefe(ereignis, gruende=(), ereignisse=(), bilder=(), **mehr):
    return pruefe_ereignis(ereignis, gruende, ereignisse, bilder=bilder, **mehr)


@pytest.mark.parametrize(
    "art, daten",
    [PAKET, ("ankauf_gemeldet", dict(angenommen=False)),
     ("status_geaendert", dict(status="verkaufen")), ("status_geaendert", dict(status="spenden")),
     ("status_geaendert", dict(status="antiquariat")), ("status_geaendert", dict(status="abgegeben"))],
)
def test_unentschieden_lehnt_ab(art, daten):
    assert pruefe(neu(art, **daten)) is None
    assert pruefe(neu(art, **daten), [grund()]) == "vorgemerkt"


@pytest.mark.parametrize("status", ["entnommen", "zurueckgehalten", "offen"])
def test_zuruecklegen_geht_immer(status):
    assert pruefe(neu("status_geaendert", status=status), [grund()]) is None
    assert pruefe(neu(paket=None), [grund()]) is None


def test_nach_angenommenem_doch_verkaufen_geht_das_paket_durch():
    gruende = [grund("selten"), grund("persoenlich", quelle="ki")]
    assert pruefe(neu(), gruende, [urteil(arten=("selten", "persoenlich"))]) is None
    assert pruefe(neu(), gruende, [urteil(arten=("selten",))]) == "vorgemerkt"
    assert pruefe(neu(), gruende, [urteil(arten=())]) == "vorgemerkt"


def test_nach_behalten_bleibt_nur_der_verkauf_gesperrt():
    ereignisse = [urteil("behalten", arten=())]
    assert pruefe(neu(), [grund()], ereignisse) == "vorgemerkt"
    assert pruefe(neu(), [], ereignisse) == "vorgemerkt"
    assert pruefe(neu("status_geaendert", status="spenden"), [grund()], ereignisse) is None


def test_die_juengste_entscheidung_zaehlt():
    alt, jung = urteil("behalten", 5, ()), urteil(minuten=10)
    for ereignisse in ([alt, jung], [jung, alt]):
        assert pruefe(neu(), [grund()], ereignisse) is None


@pytest.mark.parametrize("minuten, ergebnis", [(5, None), (10, "vorgemerkt"), (20, "vorgemerkt")])
def test_juengeres_vorgemerkt_sperrt_wieder(minuten, ergebnis):
    marke = app("vorgemerkt", minuten, art_des_werts="selten")
    assert pruefe(neu(), [grund()], [urteil(minuten=10), marke]) == ergebnis
    # ebenso, wenn die Vormerkung schon als Grund in `besondere` steht
    assert pruefe(neu(), [grund("selten", minuten, "hand")], [urteil(minuten=10)]) == ergebnis


def test_juengerer_grund_aus_regel_derselben_art_bleibt_frei():
    assert pruefe(neu(), [grund("selten", 30)], [urteil(minuten=10)]) is None


def test_vormerkung_anderer_art_braucht_eine_neue_entscheidung():
    marke = app("vorgemerkt", 1, art_des_werts="geld")
    assert pruefe(neu(), [], [marke]) == "vorgemerkt"
    assert pruefe(neu(), [], [marke, urteil()]) == "vorgemerkt"
    assert pruefe(neu(), [], [marke, urteil(arten=("geld",))]) is None


@pytest.mark.parametrize("punkt", [None, dict(x=0.5, y=0.5), dict(x=2, y=2)])
def test_unverarbeitete_vormerkung_zum_bild_sperrt_jedes_buch_darauf(punkt):
    marke = app("vorgemerkt", 1, "m", exemplar=None, bild="bild1", punkt=punkt)
    assert pruefe(neu(), ereignisse=[marke], bilder=["bild1", "bild2"]) == "vorgemerkt"
    assert pruefe(neu(), ereignisse=[marke], bilder=["bild2"]) is None
    # Verarbeitet: Welches Buch gemeint war, steht in `besondere`
    assert pruefe(neu(), ereignisse=[marke], bilder=["bild1"], verarbeitet={"m"}) is None


def test_verarbeitete_vormerkung_und_entscheidung_am_exemplar_zaehlen_weiter():
    marke = app("vorgemerkt", 1, "m")
    assert pruefe(neu(), ereignisse=[marke], verarbeitet={"m"}) == "vorgemerkt"
    doch = urteil(arten=("unbestimmt",))
    assert pruefe(neu(), ereignisse=[marke, doch], verarbeitet={"m", doch.kennung}) is None


def test_fremde_exemplare_zaehlen_nicht():
    assert pruefe(neu(), ereignisse=[app("vorgemerkt", 1, exemplar="e2")]) is None
    assert pruefe(neu(), [grund()], [urteil(exemplar="e2")]) == "vorgemerkt"


def test_zeit_ohne_zeitzone_faellt_auf():
    """Sonst ginge eine Vormerkung still verloren."""
    marke = AppEreignis("m", "g", datetime(2030, 1, 1), "vorgemerkt", dict(exemplar="e1"))
    with pytest.raises(ValueError):
        pruefe(neu(), ereignisse=[marke])


MARKEN = st.lists(st.tuples(st.integers(0, 20), st.sampled_from([None, "selten", "geld"])), max_size=3)
URTEILE = st.lists(
    st.tuples(st.integers(0, 20), st.sampled_from(list(Entscheidungsart)),
              st.sets(st.sampled_from(["selten", "geld", "unbestimmt"]))),
    max_size=3,
)


ALLE_EREIGNISARTEN = [
    PAKET, ("paket_zugeordnet", dict(paket=None)), ("ankauf_gemeldet", dict(angenommen=True)),
] + [("status_geaendert", dict(status=s.value)) for s in Status if s is not Status.VORHANDEN]


@given(MARKEN, URTEILE, st.booleans(), st.sampled_from(ALLE_EREIGNISARTEN))
def test_server_und_pipeline_urteilen_gleich(marken, urteile, mit_regel, ereignis):
    art, daten = ereignis
    ereignisse = [app("vorgemerkt", m, f"m{i}", art_des_werts=a) for i, (m, a) in enumerate(marken)]
    ereignisse += [
        app("entscheidung_besonders", m, f"u{i}", entscheidung=u.value, arten=sorted(a))
        for i, (m, u, a) in enumerate(urteile)
    ]
    eigene = je_exemplar(ereignisse, {}, {}).je_exemplar.get("e1", ())
    regel = (HINWEIS,) if mit_regel else ()
    angaben = sperrangaben(aktueller_stand([], eigene), Status.OFFEN,
                           regel + gruende_von_hand(eigene), geprueft=True)
    server = pruefe(neu(art, **daten), [grund()] if mit_regel else [], ereignisse)
    assert server == ablehnungsgrund(art, daten, angaben)
    if art == "status_geaendert" and not mit_regel:
        # Die Pipeline setzt den Status aus demselben Ereignis; ohne Wechsel gibt es nichts abzulehnen
        status = Ereignis("neu", "g", T + timedelta(minutes=100), "status", daten["status"])
        if status_verlauf(eigene).status != daten["status"]:
            assert (status in status_verlauf([*eigene, status]).abgelehnt) == (server is not None)


def test_jede_von_mehreren_vormerkungen_zaehlt():
    marken = [app("vorgemerkt", 1, "m1", art_des_werts="geld"),
              app("vorgemerkt", 2, "m2", art_des_werts="selten")]
    # die ältere Art bleibt ein Grund
    assert pruefe(neu(), [], marken + [urteil(arten=("selten",))]) == "vorgemerkt"
    assert pruefe(neu(), [], marken + [urteil(arten=("selten", "geld"))]) is None
    # die jüngere sperrt wieder, auch wenn davor schon eine stand
    nach = app("vorgemerkt", 20, "m3", art_des_werts="geld")
    assert pruefe(neu(), [], marken + [nach, urteil(arten=("selten", "geld"))]) == "vorgemerkt"


def test_ein_grund_mit_unbekannter_art_sperrt():
    assert pruefe(neu(), [grund("unbekannte_art")]) == "vorgemerkt"
    alles = urteil(arten=tuple(a.value for a in Art) + ("unbekannte_art",))
    assert pruefe(neu(), [grund("unbekannte_art")], [alles]) == "vorgemerkt"


def test_eine_unbestaetigte_vormerkung_der_ki_sperrt():
    stand = aktueller_stand([KiAngabe("k1", T, "vorgemerkt", ("selten", None))], [])
    angaben = sperrangaben(stand, Status.VERKAUFEN, (), geprueft=True)
    assert not verkaufsfreigabe(angaben).darf and angaben.vorgemerkt_um == T


def test_eine_vormerkung_nur_noch_in_besondere_sperrt_wieder():
    """Das Ereignis trifft nach neuem Ausrichten ein anderes Buch; die Zeile bleibt."""
    nach = grund("selten", 20, "hand")
    doch = Ereignis("u", "g", T + timedelta(minutes=10), "entscheidung", ("doch_verkaufen", ("selten",)))
    angaben = sperrangaben(aktueller_stand([], [doch]), Status.VERKAUFEN, (nach,), geprueft=True)
    assert not verkaufsfreigabe(angaben).darf


def test_sortierung_vertraegt_gemischte_typen():
    bloecke = isbn_listen(
        [posten(1, ordnung=("K01", "B2", 1)), posten(2, ordnung=("K01", 3, None)),
         posten(3, ordnung=("K01", None, "7"))], 100,
    )
    assert [e.exemplar for e in bloecke[0]] == ["e0003", "e0002", "e0001"]


def test_die_entscheidung_gilt_erst_wenn_kein_grund_offen_ist():
    behalten = entscheidung(Entscheidungsart.BEHALTEN, 5)
    assert geltende_entscheidung(sperre()) is None
    assert geltende_entscheidung(sperre(hinweise=(HINWEIS,), entscheidung=behalten)) == "behalten"
    nur_geld = entscheidung(Entscheidungsart.DOCH_VERKAUFEN, 5, frozenset({Art.GELD}))
    assert geltende_entscheidung(sperre(hinweise=(HINWEIS,), entscheidung=nur_geld)) is None


def test_ein_urteil_steht_nur_bei_den_gruenden_die_es_traegt():
    doch = entscheidung(Entscheidungsart.DOCH_VERKAUFEN, 5, frozenset({Art.SELTEN}))
    angaben = sperre(entscheidung=doch)
    andere = Grund(Art.GELD, T, "regel", "geld/x")
    assert urteil_zum_grund(HINWEIS, angaben) == doch
    assert urteil_zum_grund(andere, angaben) is None
    assert urteil_zum_grund(HINWEIS, sperre()) is None
    # wer danach noch einmal vormerkt, hat noch etwas gesehen
    frueh = Grund(Art.SELTEN, T + timedelta(minutes=4), "hand", "v1")
    spaet = Grund(Art.SELTEN, T + timedelta(minutes=5), "hand", "v2")
    assert urteil_zum_grund(frueh, angaben) == doch and urteil_zum_grund(spaet, angaben) is None


# --- Eine Vormerkung, die mit einer Sichtung zu einem vorhandenen Buch kommt („Umgestellt“, Regel 9)

ZUGEORDNET = T + timedelta(hours=2)
VON_HAND = Grund(Art.PERSOENLICH, T + timedelta(hours=1), "hand", "vormerkung-1")


def _urteil(getroffen, empfangen):
    return Ereignis("d1", "geraet", T + timedelta(hours=getroffen), "entscheidung",
                    ("doch_verkaufen", tuple(ALLE_ARTEN)), T + timedelta(hours=empfangen))


@pytest.mark.parametrize(("getroffen", "empfangen", "offen"), [
    (1.5, 1.6, True),   # vor dem Zuordnen
    (1.5, 2.5, True),   # ohne Verbindung getroffen, erst danach angekommen
    (2.5, 2.6, False),  # danach entschieden
    (2.5, 1.5, True),   # die Uhr des Geräts geht vor
])
def test_erst_eine_entscheidung_nach_dem_zuordnen_hebt_die_sperre_auf(getroffen, empfangen, offen):
    offene = neu_zu_entscheiden([_urteil(getroffen, empfangen)], {"vormerkung-1": ZUGEORDNET})
    assert offene == ({"vormerkung-1"} if offen else frozenset())


def test_ohne_entscheidung_ist_sie_offen():
    assert neu_zu_entscheiden([], {"vormerkung-1": ZUGEORDNET}) == {"vormerkung-1"}


def test_eine_offene_vormerkung_sperrt_trotz_doch_verkaufen():
    verkaufen = entscheidung(Entscheidungsart.DOCH_VERKAUFEN, minuten=90)
    angaben = sperre(Status.VERKAUFEN, hinweise=(VON_HAND,), vorgemerkt_um=VON_HAND.zeitpunkt,
                     entscheidung=verkaufen)
    assert verkaufsfreigabe(angaben).darf
    offen = replace(angaben, offene=frozenset({"vormerkung-1"}))
    assert not verkaufsfreigabe(offen).darf
    assert status_mit_sperre(offen) == Status.ZURUECKGEHALTEN
    assert urteil_zum_grund(VON_HAND, offen) is None
    assert urteil_zum_grund(VON_HAND, angaben) == verkaufen


def test_solange_offen_ist_welches_buch_gemeint_ist_ist_jeder_kandidat_zurueckgehalten():
    verkaufen = entscheidung(Entscheidungsart.DOCH_VERKAUFEN, minuten=90)
    for angaben in (sperre(Status.VERKAUFEN), sperre(Status.VERKAUFEN, entscheidung=verkaufen)):
        zurueck = replace(angaben, zurueckgestellt=True)
        assert not verkaufsfreigabe(zurueck).darf
        assert status_mit_sperre(zurueck) == Status.ZURUECKGEHALTEN


# --- Gesperrt nur laut `verkauf`: Das weiß allein die Pipeline ---

GESPERRT_LAUT_VERKAUF = [
    ("paket_zugeordnet", {"paket": "P1"}), ("ankauf_gemeldet", {"angenommen": True}),
    ("status_geaendert", {"status": "verkaufen"}), ("status_geaendert", {"status": "abgegeben"}),
]


def _laut_verkauf(art, daten, ereignisse=(), gruende=(), **mehr):
    neu = AppEreignis("neu", "g", T + timedelta(days=9), art, {"exemplar": "e1"} | daten)
    return pruefe_ereignis(neu, gruende, ereignisse, bilder=(), zurueckgehalten=True, **mehr)


def _entschieden(art):
    return AppEreignis("e", "g", T + timedelta(hours=1), "entscheidung_besonders",
                       {"exemplar": "e1", "entscheidung": art, "arten": ["persoenlich"], "notiz": None})


@pytest.mark.parametrize("art, daten", GESPERRT_LAUT_VERKAUF)
def test_was_verkauf_zurueckhaelt_ohne_dass_ein_grund_es_erklaert_ist_gesperrt(art, daten):
    assert _laut_verkauf(art, daten) == "vorgemerkt"
    # Auch wenn eine schon verarbeitete Entscheidung alle Gründe deckt
    assert _laut_verkauf(art, daten, [_entschieden("doch_verkaufen")], verarbeitet={"e"}) == "vorgemerkt"


def test_eine_noch_nicht_verarbeitete_entscheidung_gilt_sofort():
    assert _laut_verkauf(
        "paket_zugeordnet", {"paket": "P1"}, [_entschieden("doch_verkaufen")]) is None


def test_herausnehmen_und_entnehmen_bleiben_erlaubt():
    assert _laut_verkauf("paket_zugeordnet", {"paket": None}) is None
    assert _laut_verkauf("status_geaendert", {"status": "entnommen"}) is None


def test_ein_entschiedenes_buch_darf_weiterhin_weg():
    grund = Grund(Art.PERSOENLICH, T, "hand", "ereignis-1")
    assert _laut_verkauf(
        "status_geaendert", {"status": "abgegeben"}, [_entschieden("behalten")], [grund],
        verarbeitet={"e"}) is None
