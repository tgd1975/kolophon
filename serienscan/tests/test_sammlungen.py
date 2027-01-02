"""Mehrere Sammlungen mit je einem Geräteschlüssel: wählen, anzeigen, nie vermischen."""
from pathlib import Path

import pytest

import nachgestellt
from nachgestellt import ADRESSE, ANDERE, DRITTE, ISBN, ZUFALL, Server, exemplar, plane, regal, regalkasten
from kolophon_serienscan import cli, einstellungen
from kolophon_serienscan.betrieb import Kamerabetrieb
from kolophon_serienscan.cli import parser
from kolophon_serienscan.sammlungen import Sammlungen
from kolophon_serienscan.server import Server as Anschluss
from kolophon_serienscan.sitzung import Sitzung, SitzungsFehler
from kolophon_serienscan.warteschlange import Warteschlange
from kolophon_serienscan.web import create_app


def fern(kennung, name, schluessel):
    """Eine leere Sammlung mit einem Regal. Der Server prüft, dass nur ihre eigenen Eingaben kommen."""
    server = plane(Server(), regal(1, regalkasten("R1-A")))
    server.sammlung, server.name, server.schluessel = kennung, name, schluessel
    server.datenbestand = nachgestellt.kennung(500 + len(schluessel))
    return server


class Zwei:
    def __init__(self, ordner, verbinden=True):
        self.eins, self.zwei = fern("eins", "Bibliothek", "schluessel-eins"), fern("zwei", "Keller", "schluessel-zwei-x")
        self.schlange = Warteschlange(ordner)
        self.sitzungen = [
            Sitzung(Anschluss("http://127.0.0.1:8000", f.schluessel, f.sende), self.schlange,
                    hintergrund=lambda tun: tun())
            for f in (self.eins, self.zwei)]
        if verbinden:
            for s in self.sitzungen:
                s.verbinde()
        self.sammlungen = Sammlungen(self.sitzungen, self.schlange)

    def scanne(self, isbn):
        self.sammlungen.aktiv.waehle("R1-A", None, "B1")
        self.sammlungen.halte_fest()
        self.sammlungen.lies(isbn)

    def isbns(self, server):
        return sorted(e["daten"]["isbn"] for e in server.ereignisse.values())


@pytest.fixture
def zwei(tmp_path):
    return Zwei(tmp_path / "daten")


def test_die_aktive_steht_da(zwei):
    stand = zwei.sammlungen.ansicht()
    assert stand["sammlung"]["name"] == "Bibliothek"
    assert [(s["name"], s["aktiv"]) for s in stand["sammlungen"]] == [("Bibliothek", True), ("Keller", False)]
    zwei.sammlungen.wechsle(1)
    assert zwei.sammlungen.ansicht()["sammlung"]["name"] == "Keller"


def test_was_fuer_eine_wartet_geht_nie_an_die_andere(zwei):
    zwei.eins.weg = True
    zwei.scanne(ISBN)
    zwei.sammlungen.wechsle(1)
    assert zwei.sammlungen.ansicht()["wartend"] == 0  # die Wartende ist nicht die der aktiven
    assert zwei.sammlungen.ansicht()["fremd"] == 0  # und auch keine fremde
    zwei.scanne(ANDERE)
    zwei.sammlungen.sende()
    assert (zwei.isbns(zwei.eins), zwei.isbns(zwei.zwei)) == ([], [ANDERE])
    zwei.eins.weg = False
    zwei.sammlungen.auffrischen()
    assert (zwei.isbns(zwei.eins), zwei.isbns(zwei.zwei)) == ([ISBN], [ANDERE])


def test_dieselbe_isbn_ist_in_jeder_sammlung_ein_eigenes_buch(zwei):
    zwei.scanne(ISBN)
    zwei.sammlungen.wechsle(1)
    zwei.scanne(ISBN)
    assert zwei.sammlungen.aktiv.ansicht()["meldungen"][-1]["kopf"] == "Neues Buch"


def test_die_zuletzt_gewaehlte_steht_beim_naechsten_start_vorne(zwei, tmp_path):
    zwei.sammlungen.wechsle(1)
    assert Zwei(tmp_path / "daten").sammlungen.ansicht()["sammlung"]["name"] == "Keller"


def test_ohne_server_steht_beim_start_die_erste_und_nichts_ist_fremd(tmp_path):
    zwei = Zwei(tmp_path / "daten", verbinden=False)
    stand = zwei.sammlungen.ansicht()
    assert stand["sammlung"] is None and stand["fremd"] == 0
    assert [s["name"] for s in stand["sammlungen"]] == [None, None]


def test_die_schlussmeldung_zaehlt_ueber_alle(zwei):
    zwei.eins.weg = zwei.zwei.weg = True
    zwei.scanne(ISBN)
    zwei.sammlungen.wechsle(1)
    zwei.scanne(ANDERE)
    assert zwei.sammlungen.rest() == {"wartend": 2, "zweifel": 0, "fremd": 0}


def test_ohne_den_zweiten_schluessel_ist_sein_eintrag_fremd(zwei):
    zwei.zwei.weg = True
    zwei.sammlungen.wechsle(1)
    zwei.scanne(ISBN)
    nur_eine = Sammlungen(zwei.sitzungen[:1], zwei.schlange)
    assert nur_eine.ansicht()["fremd"] == 1 and nur_eine.rest()["fremd"] == 1


def test_beim_beenden_senden_alle(zwei):
    zwei.eins.weg = True
    zwei.scanne(ISBN)
    zwei.sammlungen.wechsle(1)
    zwei.eins.weg = False
    zwei.sammlungen.sende()
    assert zwei.isbns(zwei.eins) == [ISBN]


def test_eine_sammlung_mit_fehler_haelt_die_andere_nicht_auf(zwei, monkeypatch):
    zwei.zwei.weg = True
    zwei.sammlungen.wechsle(1)
    zwei.scanne(ISBN)
    zwei.zwei.weg = False

    def kaputt():
        raise ValueError("kaputt")

    monkeypatch.setattr(zwei.sitzungen[0], "auffrischen", kaputt)
    zwei.sammlungen.auffrischen()
    assert zwei.isbns(zwei.zwei) == [ISBN]


def test_das_fach_wird_je_sammlung_gemerkt(zwei):
    zwei.scanne(ISBN)
    zwei.sammlungen.wechsle(1)
    assert zwei.sammlungen.ansicht()["gemerktes_fach"] is None
    zwei.sammlungen.aktiv.waehle("R1-A", None, "B2")
    zwei.sammlungen.wechsle(0)
    assert zwei.sammlungen.ansicht()["gemerktes_fach"] == "B1"


def test_antwortet_die_zuletzt_gewaehlte_erst_beim_scannen_wechselt_nichts(tmp_path):
    Zwei(tmp_path / "daten").sammlungen.wechsle(1)
    spaeter = Zwei(tmp_path / "daten", verbinden=False)
    spaeter.sitzungen[0].verbinde()
    spaeter.scanne(ISBN)
    spaeter.sitzungen[1].verbinde()  # erst jetzt antwortet der Server für die zweite
    spaeter.sammlungen.lies(ANDERE)
    spaeter.sammlungen.sende()
    assert spaeter.isbns(spaeter.eins) == sorted([ISBN, ANDERE]) and spaeter.isbns(spaeter.zwei) == []


# Über die Seite


@pytest.fixture
def seite(zwei, konfig):
    from fastapi.testclient import TestClient
    from kunstkamera import Kunstkamera

    betrieb = Kamerabetrieb(
        konfig, lambda: Kunstkamera([nachgestellt.LEER]), zwei.schlange, zwei.sammlungen.lies,
        ocr=lambda bild: [], hefte=zwei.sammlungen, fragen=zwei.sammlungen, noch=zwei.sammlungen.liegt_noch)
    app = create_app(zwei.sammlungen, betrieb, konfig, port=8765, zufall=ZUFALL)
    client = TestClient(app, base_url=ADRESSE)
    client.get(f"/start?zufall={ZUFALL}")
    client.headers["Origin"] = ADRESSE
    yield client
    betrieb.aus()


def test_eine_alte_seite_startet_nicht_in_der_falschen_sammlung(zwei, seite):
    seite.post("/api/sammlung", json={"nummer": 1})
    wahl = {"kasten": "R1-A", "raum": None, "boden": "B1"}
    antwort = seite.post("/api/start", json={**wahl, "sammlung": "eins"})
    assert antwort.status_code == 409 and "andere Sammlung" in antwort.json()["meldung"]
    assert seite.get("/api/stand").json()["phase"] == "wahl"
    assert seite.post("/api/start", json={**wahl, "sammlung": "zwei"}).status_code == 200
    stand = seite.get("/api/stand").json()
    assert (stand["phase"], stand["sammlung"]["name"], stand["ort"]["boden"]) == ("scannen", "Keller", "B1")


def test_ein_wechsel_beendet_das_scannen(zwei, seite):
    seite.post("/api/start", json={"kasten": "R1-A", "raum": None, "boden": "B1", "sammlung": "eins"})
    assert seite.post("/api/sammlung", json={"nummer": 1}).status_code == 200
    stand = seite.get("/api/stand").json()
    assert stand["phase"] == "wahl" and not stand["kamera"]["laeuft"]
    assert seite.post("/api/sammlung", json={"nummer": 9}).status_code == 409


def test_regal_anlegen_ueber_die_seite(zwei, seite):
    entwurf = {"wohnung": "Wohnung 1", "zimmer": "Zimmer 2", "name": "Regal 2", "sammlung": "eins",
               "kaesten": [{"kasten": None, "buchstabe": None, "spalte": 1, "ebene": 1, "aufsatz": False,
                            "faecher": [None, None]}]}
    assert seite.post("/api/regal", json=entwurf).status_code == 200
    assert [r["name"] for r in seite.get("/api/stand").json()["regale"]] == ["Regal 1", "Regal 2"]
    assert seite.post("/api/regal", json={**entwurf, "sammlung": "zwei"}).status_code == 409
    umstellen = {**entwurf, "name": "Regal 3", "kaesten": [{**entwurf["kaesten"][0], "kasten": "R1-A"}]}
    antwort = seite.post("/api/regal", json=umstellen)
    assert antwort.status_code == 409 and antwort.json()["umstellen"] is True
    assert seite.post("/api/regal", json={**umstellen, "umstellen": True}).status_code == 200


def test_nach_dem_wechsel_ist_der_bestand_frisch(zwei, seite):
    zwei.zwei.exemplare.append(exemplar(1, kasten="R1-A"))  # seit dem Verbinden dazugekommen
    seite.post("/api/sammlung", json={"nummer": 1})
    assert seite.get("/api/stand").json()["regale"][0]["kaesten"][0]["faecher"][0]["buecher"] == 1


@pytest.mark.parametrize("pfad,daten", [
    ("/api/start", {"kasten": "R1-A", "raum": None, "boden": "B1"}),
    ("/api/regal", {"wohnung": "Wohnung 1", "zimmer": "Zimmer 1", "name": "x", "kaesten": []}),
    ("/api/regal/entfernen", {"regal": "x"}),
    ("/api/fragen", {"kasten": "R1-A", "raum": None})])
def test_ohne_angabe_der_sammlung_geschieht_nichts(zwei, seite, pfad, daten):
    assert seite.post(pfad, json=daten).status_code == 422
    assert seite.post(pfad, json={**daten, "sammlung": None}).status_code == 422
    assert seite.get("/api/stand").json()["phase"] == "wahl"


def test_entfernen_und_wegklicken_ueber_die_seite(zwei, seite):
    (r,) = seite.get("/api/stand").json()["regale"]
    zwei.eins.ablehnen = "plan_widerspruechlich"
    assert seite.post("/api/regal/entfernen", json={"regal": r["regal"], "sammlung": "eins"}).status_code == 200
    zwei.sammlungen.sende()
    (a,) = seite.get("/api/stand").json()["abgelehnt"]
    assert (a["art"], a["name"]) == ("regal_entfernt", "Regal 1")
    assert seite.post("/api/abgelehnt/weg", json={"kennung": a["kennung"]}).status_code == 200
    assert seite.get("/api/stand").json()["abgelehnt"] == []


# Schlüsseldateien


def test_jede_schluesseldatei_im_ordner_zaehlt(tmp_path):
    for name in ("serienscan.token", "serienscan-keller.token", "anderes.token", "mistral.env"):
        (tmp_path / name).write_text("erfunden")
    gefunden = einstellungen.schluesseldateien(None, {}, tmp_path)
    assert [p.name for p in gefunden] == ["serienscan.token", "serienscan-keller.token"]


def test_genannte_dateien_gehen_vor(tmp_path):
    argumente = parser().parse_args(["--schluesseldatei", "a", "--schluesseldatei", "b"])
    assert [p.name for p in einstellungen.schluesseldateien(argumente.schluesseldatei, {}, tmp_path)] == ["a", "b"]


def test_der_schluessel_aus_der_umgebung_gilt_allein(tmp_path):
    (tmp_path / "serienscan.token").write_text("erfunden")
    umgebung = {einstellungen.SCHLUESSEL_VARIABLE: "aus-der-umgebung"}
    assert len(einstellungen.schluesseldateien(None, umgebung, tmp_path)) == 1


def test_ohne_datei_nennt_die_meldung_die_uebliche(tmp_path):
    assert [p.name for p in einstellungen.schluesseldateien(None, {}, tmp_path)] == ["serienscan.token"]


def test_ein_gefundener_schluessel_der_nicht_gilt_haelt_die_anderen_nicht_auf(capsys):
    """Etwa der Schlüssel zum anderen Datenbestand, der im selben Ordner liegt."""
    gut = fern("eins", "Bibliothek", "schluessel-eins")
    anschluesse = [Anschluss("http://127.0.0.1:8000", "gilt-nicht", gut.sende),
                   Anschluss("http://127.0.0.1:8000", gut.schluessel, gut.sende)]
    dateien = [Path("serienscan-alt.token"), Path("serienscan.token")]
    assert cli._gueltige(anschluesse, dateien, genannt=False) == anschluesse[1:]
    assert "bleibt außen vor (serienscan-alt.token)" in capsys.readouterr().err
    # Genannt oder ohne einen gültigen startet nichts
    assert cli._gueltige(anschluesse, dateien, genannt=True) == []
    assert cli._gueltige(anschluesse[:1], dateien[:1], genannt=False) == []
    assert "Fehler: Der Geräteschlüssel gilt nicht" in capsys.readouterr().err


def test_zwei_schluessel_derselben_sammlung_gelten_einmal(tmp_path, capsys):
    class Kataloge:
        reihe = None

    eins = fern("eins", "Bibliothek", "schluessel-eins")
    anschluss = Anschluss("http://127.0.0.1:8000", eins.schluessel, eins.sende)
    sitzungen = cli._sitzungen([anschluss, anschluss], Warteschlange(tmp_path), Kataloge())
    assert len(sitzungen) == 1 and "gilt der erste" in capsys.readouterr().out


class Gestoppt(Exception):
    """Hier würde es weitergehen: Der Schlüssel darf hinaus."""


def bis_zum_datenordner(monkeypatch, tmp_path, *argumente) -> bool:
    """Ob `main` so weit kommt, dass ein Schlüssel an den Server ginge."""
    def sperre(ordner):
        raise Gestoppt

    monkeypatch.setattr(cli, "sperre", sperre)
    try:
        cli.main(["--daten", str(tmp_path / "daten"), *argumente])
    except Gestoppt:
        return True
    return False


def test_ein_gefundener_schluessel_geht_nur_an_den_eigenen_rechner(tmp_path, monkeypatch, capsys):
    datei = tmp_path / "serienscan.token"
    datei.write_text("erfunden")
    datei.chmod(0o600)
    monkeypatch.setattr(einstellungen, "schluesseldateien", lambda genannt, umgebung: genannt or [datei])
    anderswo = ["--server", "https://anderswo.invalid"]
    assert not bis_zum_datenordner(monkeypatch, tmp_path, *anderswo)
    assert "--schluesseldatei" in capsys.readouterr().err
    assert bis_zum_datenordner(monkeypatch, tmp_path, *anderswo, "--schluesseldatei", str(datei))
    assert bis_zum_datenordner(monkeypatch, tmp_path, "--server", "http://localhost:8000")
    monkeypatch.setenv(einstellungen.SCHLUESSEL_VARIABLE, "ausdruecklich")
    assert bis_zum_datenordner(monkeypatch, tmp_path, *anderswo)


@pytest.mark.parametrize("inhalt", ["zwei worte\n", "", "gehéim123"])
def test_die_meldung_nennt_die_datei_und_nie_den_inhalt(tmp_path, capsys, inhalt):
    datei = tmp_path / "serienscan-kaputt.token"
    datei.write_text(inhalt, encoding="utf-8")
    datei.chmod(0o600)
    assert cli.main(["--daten", str(tmp_path / "daten"), "--schluesseldatei", str(datei)]) == 1
    meldung = capsys.readouterr().err
    assert "serienscan-kaputt.token" in meldung
    assert not any(wort in meldung for wort in inhalt.split())
