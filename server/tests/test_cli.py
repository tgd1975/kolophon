"""Verwaltung über die Befehlszeile und was vor dem Start geprüft wird."""
import json
import sys

import pytest

import daten
from nachgestellt import SpeicherImSpeicher
from pruefer import Api

from kolophon_server import cli
from kolophon_server.app import create_app
from kolophon_server.tabellen.spark import TabellenInSpark
from kolophon_server.verwaltung import Verwaltungsfehler

# Steht für den ersten Lauf der Pipeline, der stand.json schreibt
PIPELINE = """
import json, os, pathlib, sys
ordner = pathlib.Path(sys.argv[1]) / sys.argv[2]
pathlib.Path(sys.argv[1], "katalog").write_text(os.environ["KOLOPHON_KATALOG"])
(ordner / "stand.json").write_text(json.dumps({
    "datenbestand": "00000000-0000-4000-8000-000000000001", "stand": None,
    "letzte_aenderung": 0, "letzte_rueckmeldung": 0}))
"""


@pytest.fixture
def welt_cli(tmp_path, monkeypatch, capsys):
    speicher = SpeicherImSpeicher()
    monkeypatch.setattr(cli, "baue_speicher", lambda: speicher)
    for name in ("KOLOPHON_BILDER", "KOLOPHON_KATALOG", "KOLOPHON_SERVER_KONFIG"):
        monkeypatch.delenv(name, raising=False)
    (tmp_path / "grenzen.toml").write_text(
        "bild_bytes = 100\nbild_pixel = 100\nbilder_je_aufnahme = 2\njson_bytes = 1000\n")
    befehl = [sys.executable, "-c", PIPELINE, "{wurzel}", "{schema}"]
    (tmp_path / "server.toml").write_text(f"[pipeline]\nbefehl = {json.dumps(befehl)}\n")

    def rufe(*argumente):
        optionen = ["--konfig", str(tmp_path / "server.toml"),
                    "--grenzen", str(tmp_path / "grenzen.toml"),
                    "--bilder", str(tmp_path / "bilder"), "--katalog", "kolophon_test"]
        code = cli.main([*optionen, *argumente])
        aus = capsys.readouterr()
        return code, aus.out, aus.err

    rufe.speicher, rufe.ordner, rufe.optionen = speicher, tmp_path, None
    return rufe


def anlegen(rufe, kennung="probe-a", zweck="aufloesen"):
    return rufe("sammlung-anlegen", kennung, "--name", "Probe", "--zweck", zweck)


def test_der_lauf_startet_im_ordner_des_repositories(welt_cli):
    """Der mitgelieferte Befehl nennt `pipeline` relativ dazu, egal von wo der Server startet."""
    befehl = [sys.executable, "-c", "import os, sys; open(sys.argv[1] + '/ordner', 'w')"
              ".write(os.getcwd())", "{wurzel}"]
    (welt_cli.ordner / "server.toml").write_text(f"[pipeline]\nbefehl = {json.dumps(befehl)}\n")
    assert anlegen(welt_cli)[0] == 0
    assert (welt_cli.ordner / "bilder" / "ordner").read_text() == str(cli.WURZEL)


def test_der_lauf_bekommt_den_katalog_des_servers(welt_cli):
    assert anlegen(welt_cli)[0] == 0
    assert (welt_cli.ordner / "bilder" / "katalog").read_text() == "kolophon_test"


@pytest.mark.parametrize("befehl", [["/gibt/es/nicht"], [sys.executable, "-c", "raise SystemExit(1)"]],
                         ids=["fehlt", "scheitert"])
def test_sammlung_bleibt_auch_ohne_lauf(welt_cli, befehl):
    (welt_cli.ordner / "server.toml").write_text(f"[pipeline]\nbefehl = {json.dumps(befehl)}\n")
    code, aus, _ = anlegen(welt_cli)
    assert code == 0 and "ist angelegt" in aus and "nicht gelungen" in aus
    assert [s.kennung for s in welt_cli.speicher.sammlungen()] == ["probe-a"]


def test_migrationsstand_als_json(welt_cli):
    anlegen(welt_cli)
    code, aus, _ = welt_cli("migrationsstand")
    assert code == 0
    assert json.loads(aus) == {"offen": [], "zu_neu": [], "sammlungen": ["probe-a"], "daten": False}


def test_sammlung_anlegen(welt_cli):
    assert anlegen(welt_cli)[0] == 0
    ordner = welt_cli.ordner / "bilder" / "probe_a"
    assert sorted(p.name for p in ordner.iterdir()) == [
        "bilder", "eingang", "ereignisse", "stand.json"]
    assert anlegen(welt_cli)[0] == 0  # wiederholbar
    code, _, fehler = anlegen(welt_cli, zweck="bibliothek")
    assert code == 1 and "gibt es schon" in fehler


@pytest.mark.parametrize("kennung", ["Probe", "a b", "../weg", "probe_a", ""])
def test_ungueltige_kennung(welt_cli, kennung):
    code, _, fehler = anlegen(welt_cli, kennung)
    assert code == 1 and fehler
    assert welt_cli.speicher.sammlungen() == []


def test_schluessel_einmal_im_klartext_und_sperrbar(welt_cli):
    anlegen(welt_cli)
    code, aus, _ = welt_cli("schluessel-erzeugen", "probe-a", "--name", "Handy")
    assert code == 0
    angaben = dict(z.split(": ", 1) for z in aus.strip().splitlines())
    kennung, klartext = angaben["Kennung"], angaben["Geräteschlüssel (nur jetzt sichtbar)"]
    assert len(klartext) >= 43  # 32 zufällige Byte
    assert klartext not in repr(vars(welt_cli.speicher))

    args = cli.parser().parse_args([
        "--bilder", str(welt_cli.ordner / "bilder"), "--katalog", "k",
        "--grenzen", str(welt_cli.ordner / "grenzen.toml"),
        "--konfig", str(welt_cli.ordner / "server.toml"), "migrieren"])
    api = Api(create_app(cli.baue_dienste(args), anmeldung="geraeteschluessel"), klartext)
    assert api.get("/v1/info").status_code == 200

    _, liste, _ = welt_cli("schluessel-liste")
    assert kennung in liste and "Handy" in liste and klartext not in liste
    assert "gesperrt" not in liste
    assert welt_cli("schluessel-sperren", kennung)[0] == 0
    assert "gesperrt" in welt_cli("schluessel-liste", "probe-a")[1]
    assert api.get("/v1/info").status_code == 401


def test_unbekanntes(welt_cli):
    assert welt_cli("schluessel-erzeugen", "fehlt", "--name", "x")[0] == 1
    assert welt_cli("schluessel-sperren", daten.kennung("fehlt"))[0] == 1


def test_migrieren(welt_cli):
    code, aus, _ = welt_cli("migrieren")
    assert code == 0 and aus


def test_ohne_ordner_der_bilder(welt_cli, capsys):
    code = cli.main(["sammlung-anlegen", "probe-a", "--name", "x", "--zweck", "aufloesen"])
    assert code == 1 and "KOLOPHON_BILDER" in capsys.readouterr().err


def test_vor_dem_start(welt, monkeypatch):
    monkeypatch.setenv("SPARK_REMOTE", "sc://localhost:1")
    welt.pipeline.laeufe.clear()
    cli.bereite_start_vor(welt.dienste)
    # holt nach, was vor einem Abbruch liegen blieb
    assert welt.pipeline.laeufe == ["probe-a", "probe-b", "regal"]


def test_start_braucht_spark(welt, monkeypatch):
    monkeypatch.delenv("SPARK_REMOTE", raising=False)
    welt.dienste.tabellen = TabellenInSpark("kolophon_test")
    with pytest.raises(Verwaltungsfehler, match="SPARK_REMOTE"):
        cli.bereite_start_vor(welt.dienste)


def test_start_braucht_alle_migrationen(welt, monkeypatch):
    monkeypatch.setenv("SPARK_REMOTE", "sc://localhost:1")
    monkeypatch.setattr(welt.speicher, "ausstehende", lambda: ["0002_neu.sql"])
    welt.pipeline.laeufe.clear()
    with pytest.raises(Verwaltungsfehler, match="migrieren"):
        cli.bereite_start_vor(welt.dienste)
    assert welt.pipeline.laeufe == []


def test_mitgelieferte_konfiguration():
    from kolophon_server import einstellungen, grenzen

    assert grenzen.lade(cli.WURZEL / "config" / "grenzen.toml").bild_bytes > 0

    werte = einstellungen.lade(cli.WURZEL / "config" / "server.toml")
    assert werte.backend == "lokal" and werte.basispfad == ""
    assert " ".join(werte.pipeline_befehl) == (
        "uv run --project pipeline --frozen kolophon-pipeline lauf --sammlung {sammlung} "
        "--schema {schema} --zweck {zweck} --wurzel {wurzel}")
    assert werte.pipeline_zeitgrenze_sekunden > 0 and werte.mindestens_frei_bytes > 0
    assert werte.bilder_gleichzeitig == 4
    # Die App gibt nach 30 s auf (apps/, ApiKlient.kt): Bis dahin muss die 503 bei ihr sein
    assert werte.tabellen_zeitgrenze_sekunden < 30 and werte.upload_stueck_sekunden < 30


def test_eigene_konfiguration_kommt_in_den_diensten_an(tmp_path):
    (tmp_path / "server.toml").write_text(
        "tabellen_zeitgrenze_sekunden = 7\ntabellen_offen_hoechstens = 5\n"
        "[pipeline]\nnachfrist_sekunden = 3\n")
    dienste = cli.baue_dienste(cli.parser().parse_args(
        ["--konfig", str(tmp_path / "server.toml"), "--bilder", str(tmp_path / "bilder"),
         "--katalog", "k", "migrieren"]))
    assert (dienste.tabellen.zeitgrenze, dienste.tabellen.offen_hoechstens) == (7, 5)
    assert dienste.pipeline.nachfrist == 3


@pytest.mark.parametrize("inhalt", [
    '[pipeline]\nprotokoll = "lauf.log"', "[pipeline]\nzeitgrenze_sekunden = 0",
    "mindestens_frei_bytes = -1", "bilder_gleichzeitig = 0", "upload_sekunden = 0",
    "upload_stueck_sekunden = 0", "tabellen_offen_hoechstens = 0", "beenden_sekunden = 0",
], ids=["relativ", "zeitgrenze", "platz", "gleichzeitig", "upload", "stueck", "offen", "beenden"])
def test_unsinnige_konfiguration(tmp_path, inhalt):
    from kolophon_server import einstellungen

    (tmp_path / "server.toml").write_text(inhalt)
    with pytest.raises(ValueError):
        einstellungen.lade(tmp_path / "server.toml")


@pytest.mark.parametrize("daten_da, ausstehend, code", [
    (True, ["0002_neu.sql"], 1), (False, ["0002_neu.sql"], 0), (True, [], 0),
], ids=["daten", "leer", "aktuell"])
def test_migrieren_verlangt_bei_daten_vorher_eine_sicherung(welt_cli, daten_da, ausstehend, code):
    welt_cli.speicher.offen = list(ausstehend)
    welt_cli.speicher.hat_daten = lambda: daten_da
    ergebnis, _, fehler = welt_cli("migrieren")
    assert ergebnis == code and welt_cli.speicher.offen == ([] if code == 0 else ausstehend)
    assert ("kolophon-sicherung migrieren" in fehler) == (code == 1)
