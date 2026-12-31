"""Die Befehlszeile: Passwort nie als Argument, Fehler ohne Werte."""
import io

import pytest

from conftest import MARKE, PASSWORT
from kolophon_sicherung import cli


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
