"""Gründe für besondere Bücher: aus Regel, Reihe, KI und Hand, und keiner verschwindet."""
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from conftest import lade
from kolophon_core.besondere import Art, besondere_regeln_lesen
from kolophon_core.buch import Buch
from kolophon_core.hinweise import TITEL_FEHLT, VON_HAND, Einordnung, alle_gruende, pruefstand
from kolophon_core.korrekturen import Ereignis

T = datetime(2030, 1, 1, tzinfo=timezone.utc)


def um(minuten):
    return T + timedelta(minutes=minuten)


def hinweis(art="selten", grund="g", beleg="b", sicherheit=0.5):
    return dict(art=art, grund=grund, beleg=beleg, sicherheit=sicherheit)


def antwort(*hinweise, kennung="k1", minuten=0):
    return Einordnung(kennung, um(minuten), list(hinweise))


def buch(**werte):
    """Ein Buch mit Titel: Ohne ihn gilt es nie als geprüft."""
    return Buch("e1", **({"titel": "Ein Titel"} | werte))


def vormerkung(kennung="v1", minuten=1, art="geld", grund="Zettel"):
    return Ereignis(kennung, "g", um(minuten), "vorgemerkt", (art, grund))


@pytest.fixture
def pruefe(besondere_regeln, schwellen):
    def pruefe(buch=buch(), ki=(), ereignisse=(), bisher=(), minuten=0, regeln=None, ungueltig=(),
               gescheitert=()):
        ergebnis = alle_gruende(
            [buch], {"e1": ki}, {"e1": ereignisse}, regeln or besondere_regeln, schwellen,
            zeitpunkte={"e1": um(minuten)}, bisher={"e1": bisher}, katalog_offen=(),
            nachfotos_offen=(), foto_gescheitert=gescheitert, ungueltig=ungueltig,
        )
        return ergebnis["e1"]

    return pruefe


def test_jede_quelle_fuellt_die_zeile(pruefe):
    ergebnis = pruefe(buch(katalogtreffer=0), [antwort(hinweis("persoenlich"), minuten=2)],
                      [vormerkung()], minuten=5)
    je = {g.quelle: g for g in ergebnis.gruende}
    assert (je["regel"].art, je["regel"].zeitpunkt, je["regel"].beleg) == (
        Art.SELTEN, um(5), "Katalogtreffer: 0")
    assert (je["ki"].art, je["ki"].ausloeser, je["ki"].zeitpunkt, je["ki"].sicherheit) == (
        Art.PERSOENLICH, "k1/0", um(2), 0.5)
    assert (je["hand"].art, je["hand"].ausloeser, je["hand"].zeitpunkt, je["hand"].grund,
            je["hand"].beleg, je["hand"].sicherheit) == (Art.GELD, "v1", um(1), "Zettel", None, None)
    assert ergebnis.geprueft


def test_ein_grund_verschwindet_nie(pruefe):
    erster = pruefe(buch(katalogtreffer=0), [antwort(hinweis("bibliophil"))])
    assert [g.quelle for g in erster.gruende] == ["ki", "regel"]
    zweiter = pruefe(buch(katalogtreffer=5), [antwort(kennung="k2", minuten=9)],
                     bisher=erster.gruende, minuten=10)
    assert zweiter.gruende == erster.gruende
    dritter = pruefe(buch(katalogtreffer=5), [antwort(kennung="k2", minuten=9)],
                     bisher=zweiter.gruende, minuten=20)
    assert dritter == zweiter


def test_der_aelteste_zeitpunkt_bleibt_und_der_beleg_ist_aktuell(pruefe):
    alt = buch(jahr=1900)
    erster = pruefe(alt, minuten=1)
    (grund,) = pruefe(buch(jahr=1901), bisher=erster.gruende, minuten=30).gruende
    assert (grund.zeitpunkt, grund.beleg) == (um(1), "Jahr: 1901")


def test_eine_andere_art_derselben_regel_ist_eine_neue_zeile(pruefe, schwellen):
    """Sonst deckte eine Entscheidung plötzlich einen Grund, den sie nie gesehen hat."""
    daten = lade("besondere.toml")
    regel = daten["merkmalregel"][0]
    mit = buch(merkmale=frozenset({regel["merkmale"][0]}))
    erster = pruefe(mit)
    regel["art"] = "historisch" if regel["art"] != "historisch" else "selten"
    zweiter = pruefe(mit, bisher=erster.gruende, regeln=besondere_regeln_lesen(daten))
    assert len({g.art for g in zweiter.gruende}) == 2


def test_ohne_ki_antwort_nicht_geprueft(pruefe):
    ergebnis = pruefe(buch())
    assert ergebnis.gruende == () and not ergebnis.geprueft
    assert pruefe(buch(), [antwort()]).geprueft  # leere Liste: nichts gefunden


UNBRAUCHBAR = [
    None, "Widmung", [None], [{}], [hinweis("teuer")], [hinweis("geld")], [hinweis("unbestimmt")],
    [hinweis(grund=" ")], [hinweis(beleg=7)], [hinweis(sicherheit=3)],
    [hinweis(sicherheit=True)], [hinweis(sicherheit=float("nan"))], [hinweis(sicherheit=10**400)],
    [hinweis(art=["selten"])],
]


@pytest.mark.parametrize("rohe", UNBRAUCHBAR)
def test_unbrauchbare_antwort_gilt_als_nicht_geprueft(pruefe, rohe):
    ergebnis = pruefe(ki=[Einordnung("k1", T, rohe)])
    assert ergebnis.gruende == () and not ergebnis.geprueft


def test_brauchbares_aus_einer_unbrauchbaren_antwort_sperrt_trotzdem(pruefe):
    ergebnis = pruefe(ki=[antwort(hinweis(), hinweis("teuer"))])
    assert [g.art for g in ergebnis.gruende] == [Art.SELTEN] and not ergebnis.geprueft


def test_die_juengste_antwort_entscheidet_ueber_die_pruefung(pruefe):
    gut, schlecht = antwort(hinweis()), Einordnung("k2", um(5), None)
    for ki in ([gut, schlecht], [schlecht, gut]):
        ergebnis = pruefe(ki=ki)
        assert not ergebnis.geprueft and [g.ausloeser for g in ergebnis.gruende] == ["k1/0"]
    assert pruefe(ki=[Einordnung("k0", um(-5), None), gut]).geprueft


def test_reihenfolge_und_wiederholung_sind_egal(pruefe):
    ki = [antwort(hinweis()), antwort(hinweis("persoenlich"), kennung="k2", minuten=3)]
    marken = [vormerkung(), vormerkung("v2", 4, "selten")]
    erster = pruefe(ki=ki, ereignisse=marken)
    assert pruefe(ki=ki[::-1] * 2, ereignisse=marken[::-1] * 2, bisher=erster.gruende) == erster


def test_alle_gruende_eines_bestands(schwellen):
    regeln = besondere_regeln_lesen(lade("besondere.toml"), {"listen": {"orte": ["Musterdorf"]}})
    buecher = [
        Buch("e1", jahr=1900),
        Buch("e2", titel="Musterdorf"),
        Buch("e3", reihe="Lampen", band="1", reihe_baende=2),
        Buch("e4", reihe="Lampen", band="2", reihe_baende=2),
    ]
    frueher = pruefe_bestand = alle_gruende(
        buecher, {"e1": [antwort(hinweis("persoenlich"))]}, {}, regeln, schwellen,
        zeitpunkte={b.exemplar: T for b in buecher}, bisher={}, katalog_offen=(), nachfotos_offen=(),
        foto_gescheitert=(), ungueltig=(),
    )
    assert {e: sorted(g.art for g in p.gruende) for e, p in pruefe_bestand.items()} == {
        "e1": ["historisch", "persoenlich"], "e2": ["regional_thematisch"],
        "e3": ["zusammenhang"], "e4": ["zusammenhang"],
    }
    # Auch ein Buch, das im Lauf fehlt, behält seine Zeilen
    spaeter = alle_gruende(
        [], {}, {}, regeln, schwellen, zeitpunkte={},
        bisher={e: p.gruende for e, p in frueher.items()}, katalog_offen=(), nachfotos_offen=(),
        foto_gescheitert=(), ungueltig=(),
    )
    assert {e: p.gruende for e, p in spaeter.items()} == {e: p.gruende for e, p in frueher.items()}
    assert not any(p.geprueft for p in spaeter.values())


def test_die_bisherigen_zeilen_duerfen_nicht_vergessen_werden(besondere_regeln, schwellen):
    with pytest.raises(TypeError):
        alle_gruende([], {}, {}, besondere_regeln, schwellen, zeitpunkte={}, katalog_offen=(),
                     nachfotos_offen=(), foto_gescheitert=(), ungueltig=())


def test_ein_neuer_text_derselben_regel_ergibt_keinen_zweiten_grund(pruefe):
    daten = lade("besondere.toml")
    regel = daten["merkmalregel"][0]
    mit = buch(merkmale=frozenset({regel["merkmale"][0]}))
    erster = pruefe(mit)
    regel["grund"] = "Neuer Wortlaut"
    (grund,) = pruefe(mit, bisher=erster.gruende, regeln=besondere_regeln_lesen(daten)).gruende
    assert grund.grund == "Neuer Wortlaut"


@pytest.mark.parametrize("kennung", ["", "bibliophiles_merkmal"])
def test_kennungen_der_regeln_sind_eindeutig(kennung):
    daten = lade("besondere.toml")
    daten["merkmalregel"][0]["kennung"] = kennung
    with pytest.raises(ValueError, match="Kennungen"):
        besondere_regeln_lesen(daten)


def test_geprueft_erst_nach_regeln_und_katalog(besondere_regeln, schwellen):
    def geprueft(buecher, offen=(), nachfotos=()):
        return alle_gruende(buecher, {"e1": [antwort()]}, {}, besondere_regeln, schwellen,
                            zeitpunkte={"e1": T}, bisher={}, katalog_offen=offen,
                            nachfotos_offen=nachfotos, foto_gescheitert=(),
                            ungueltig=())["e1"].geprueft

    assert geprueft([buch()])
    assert not geprueft([])
    assert not geprueft([buch()], {"e1"})
    assert not geprueft([buch()], nachfotos={"e1"})


def test_eine_antwort_die_nicht_mehr_gilt_behaelt_ihre_gruende_und_prueft_nichts(pruefe):
    alt = Einordnung("k9", um(0), [hinweis("bibliophil")], gilt=False)
    ergebnis = pruefe(ki=[alt])
    assert [g.quelle for g in ergebnis.gruende] == ["ki"] and not ergebnis.geprueft
    # die geltende Antwort entscheidet, auch wenn eine alte im Schlüssel nach ihr kommt
    neu = antwort(kennung="k1")
    assert pruefe(ki=[alt, neu]).geprueft
    assert not pruefe(ki=[Einordnung("k1", um(0), None), Einordnung("k9", um(0), [], gilt=False)]
                      ).geprueft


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


def test_ein_gescheitertes_nachfoto_laesst_nichts_als_geprueft_gelten(pruefe):
    """G4: Was auf ihm zu sehen war, hat niemand gesehen."""
    ergebnis = pruefe(ki=[antwort()], gescheitert={"e1"})
    assert (ergebnis.geprueft, ergebnis.hindernis) == (False, VON_HAND)


def test_eine_ausstehende_antwort_ist_kein_fall_fuer_einen_menschen(pruefe):
    """G1: Auch ohne Titel; die Antwort kann noch Gründe bringen."""
    assert pruefe(Buch("e1")).hindernis is None
    assert pruefe(Buch("e1"), ungueltig={"e1"}).hindernis == TITEL_FEHLT


def test_ohne_titel_oder_nach_ungueltigen_antworten_ist_nichts_geprueft(pruefe):
    ohne = pruefe(Buch("e1"), [antwort(hinweis())])
    assert (ohne.geprueft, ohne.hindernis) == (False, TITEL_FEHLT)
    assert [g.quelle for g in ohne.gruende] == ["ki"]  # Gefundenes sperrt trotzdem
    aufgegeben = pruefe(ungueltig={"e1"})
    assert (aufgegeben.geprueft, aufgegeben.hindernis) == (False, VON_HAND)
    unbrauchbar = pruefe(ki=[antwort(hinweis(), hinweis("teuer"))])
    assert unbrauchbar.hindernis == VON_HAND
    assert pruefe().hindernis is None
    # Eine brauchbare Antwort geht vor, auch wenn das Nachfragen aufgegeben wurde
    assert pruefe(ki=[antwort()], ungueltig={"e1"}).geprueft


def test_derselbe_grund_der_ki_steht_je_buch_nur_einmal(pruefe):
    """P7: Jedes erneute Fragen brächte sonst dieselbe Aussage als neue Zeile."""
    zettel = hinweis("persoenlich", grund="Zettel")
    erster = pruefe(ki=[antwort(zettel, dict(zettel, beleg="anders"))])
    assert [(g.ausloeser, g.beleg) for g in erster.gruende] == [("k1/0", "b")]
    neu = antwort(dict(zettel, beleg="wieder gesehen"), kennung="k2", minuten=9)
    zweiter = pruefe(ki=[neu], bisher=erster.gruende, minuten=10)
    assert zweiter.gruende == erster.gruende
    # Eine andere Art oder ein anderer Text ist ein neuer Grund
    mehr = pruefe(ki=[antwort(hinweis("bibliophil", grund="Zettel"), hinweis("persoenlich", grund="Brief"),
                              kennung="k3")], bisher=erster.gruende)
    assert len(mehr.gruende) == 3
    # Vorhandene Zeilen bleiben, auch doppelte; Vormerkungen von Hand zählen jede
    doppelt = (erster.gruende[0], replace(erster.gruende[0], ausloeser="alt/0"))
    assert len(pruefe(ki=[neu], bisher=doppelt).gruende) == 2
    von_hand = pruefe(ereignisse=[vormerkung(), vormerkung("v2", 4)])
    assert len(von_hand.gruende) == 2
