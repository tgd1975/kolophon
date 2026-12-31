"""Die Befehlszeile: Passwort nie als Argument, Fehler ohne Werte."""
import io
import socket

import psycopg
import pytest

from conftest import MARKE, PASSWORT
from kolophon_pipeline.ablage import Unvollstaendig
from kolophon_sicherung import cli
from kolophon_sicherung.fehler import Abgelehnt


def eingabe(monkeypatch, text):
    monkeypatch.setattr("sys.stdin", io.StringIO(text))


def test_pruefen(quelle, monkeypatch, capsys):
    datei = quelle.sichere()
    eingabe(monkeypatch, PASSWORT + "\n")
    assert cli.main(["pruefen", str(datei)]) == 0
    aus = capsys.readouterr().out
    assert "in Ordnung" in aus and "probe-a" in aus and PASSWORT not in aus


def test_falsches_passwort_ergibt_eine_meldung_ohne_werte(quelle, monkeypatch, capsys):
    datei = quelle.sichere()
    eingabe(monkeypatch, "falsch\n")
    assert cli.main(["pruefen", str(datei)]) == 1
    aus = capsys.readouterr()
    assert "falsches Passwort" in aus.err and "falsch\n" not in aus.err and MARKE not in aus.err


@pytest.mark.parametrize("argumente", [
    ["sichern", "probe-a", "--ziel", "x", "--passwort", "geheim"],
    ["pruefen", "x", "--passwort", "geheim"],
    ["wiederherstellen", "x", "--passwort=geheim"],
])
def test_kein_argument_fuer_das_passwort(argumente):
    with pytest.raises(SystemExit):
        cli.main(argumente)


def test_ohne_umgebung(monkeypatch, capsys, tmp_path):
    for name in ("SPARK_REMOTE", "KOLOPHON_KATALOG", "KOLOPHON_BILDER"):
        monkeypatch.delenv(name, raising=False)
    assert cli.main(["sichern", "probe-a", "--ziel", str(tmp_path)]) == 1
    assert "kolophon-lokal status" in capsys.readouterr().err


@pytest.mark.parametrize("befehl, geht", [("wiederherstellen", True), ("sichern", False),
                                          ("migrieren", False)])
def test_genannte_listendatei_darf_nur_beim_einspielen_fehlen(tmp_path, monkeypatch, befehl, geht):
    """Sie steckt in der Sicherung und entsteht erst dabei."""
    for name, wert in {"SPARK_REMOTE": "sc://localhost:1", "KOLOPHON_KATALOG": "k",
                       "KOLOPHON_BILDER": str(tmp_path / "bilder"),
                       "KOLOPHON_BESONDERE": str(tmp_path / "fehlt.toml")}.items():
        monkeypatch.setenv(name, wert)
    if geht:
        assert cli._einstellungen(befehl).katalog == "k"
    else:
        with pytest.raises(Abgelehnt, match="KOLOPHON_BESONDERE"):
            cli._einstellungen(befehl)


@pytest.mark.parametrize("fehler, meldung", [
    (RuntimeError("Titel: ein-geheimer-Wert"), "Abgebrochen: RuntimeError"),
    (psycopg.OperationalError("password=ein-geheimer-Wert"), "PostgreSQL ist nicht erreichbar"),
    (Unvollstaendig("probe-a"), "Die Sammlung probe-a trägt noch die Marke"),
], ids=["unbekannt", "postgres", "marke"])
def test_eine_ausnahme_verraet_keine_werte(monkeypatch, capsys, fehler, meldung):
    def kaputt(args):
        raise fehler

    monkeypatch.setattr(cli, "_ausfuehren", kaputt)
    assert cli.main(["pruefen", "x"]) == 1
    aus = capsys.readouterr()
    assert meldung in aus.err and "ein-geheimer-Wert" not in aus.err + aus.out


def test_spark_nicht_erreichbar(monkeypatch):
    with socket.socket() as frei:
        frei.bind(("127.0.0.1", 0))
        port = frei.getsockname()[1]
    monkeypatch.setenv("SPARK_REMOTE", f"sc://127.0.0.1:{port}")
    with pytest.raises(Abgelehnt, match="Spark antwortet nicht"):
        cli._pruefe_spark()
