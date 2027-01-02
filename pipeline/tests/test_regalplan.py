"""Der Regalplan läuft durch die Pipeline, ohne ein Buch anzufassen (contracts/, „Regalplan“)."""
import uuid

REGAL = "00000000-0000-4000-8000-0000000000f1"
KASTEN = {"kasten": "K01", "buchstabe": "A", "spalte": 1, "ebene": 1, "aufsatz": False,
          "umriss": {"foto": "a" * 64, "x": 0.1, "y": 0.2, "breite": 0.7, "hoehe": 0.3},
          "faecher": [{"boden": "OBEN"}, {"boden": "B1"}]}
PLAN = {"regal": REGAL, "wohnung": "Nordwohnung", "zimmer": "Lesezimmer", "name": "Fensterregal",
        "kaesten": [KASTEN]}


def _buecher(welt):
    """Alles, was zu Büchern gehört, und was die App davon sieht."""
    tabellen = ("exemplare", "standorte", "ausgaben", "vorschlaege", "korrekturen", "verkauf",
                "isbn_listen", "besondere", "pakete", "aenderungen", "rueckmeldungen", "kennzahlen")
    return {name: sorted(map(repr, welt.zeilen(name))) for name in tabellen}


def _plan(welt):
    return [welt.ereignis("regal_beschrieben", PLAN, kennung=str(uuid.UUID(int=1))),
            welt.ereignis("regal_entfernt", {"regal": REGAL}, kennung=str(uuid.UUID(int=2)),
                          zeit="2026-11-02T11:00:00Z")]


def test_die_buecher_bleiben_wie_sie_sind(welt):
    welt.lege_ab()
    welt.lauf()
    vorher = _buecher(welt)
    assert vorher["exemplare"] and vorher["verkauf"]
    ereignisse = _plan(welt)
    welt.lauf()
    assert _buecher(welt) == vorher
    assert {z["ereignis"] for z in welt.zeilen("ereignisse")} == set(ereignisse)
    assert set(ereignisse) <= {z["ereignis"] for z in welt.zeilen("verarbeitet")}
    assert not list((welt.ablage.ordner(welt.sammlung) / "abgelegt").iterdir())


def test_ein_zweiter_lauf_aendert_nichts(welt):
    welt.lege_ab()
    welt.lauf()
    _plan(welt)
    welt.lauf()
    vorher, aufrufe = welt.abzug(), len(welt.modell.aufrufe)
    welt.uhr.weiter(hours=1)
    welt.lauf()
    assert welt.abzug() == vorher and len(welt.modell.aufrufe) == aufrufe


def test_ein_plan_in_einer_leeren_sammlung(welt):
    _plan(welt)
    welt.lauf()
    assert not welt.zeilen("exemplare") and not welt.zeilen("rueckmeldungen")
    assert welt.stand()["stand"] is not None
    vorher = welt.abzug()
    welt.lauf()
    assert welt.abzug() == vorher
