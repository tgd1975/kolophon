import pytest

from kolophon_betrieb import cli


@pytest.mark.parametrize("befehl", ["status", "aktualisieren", "zurueck", "entfernen"])
def test_nicht_eingerichtet(befehl, tmp_path, capsys):
    assert cli.main([befehl, "--ziel", str(tmp_path / "nichts")]) == 1
    assert "nicht eingerichtet" in "".join(capsys.readouterr()).lower()
    assert not (tmp_path / "nichts").exists()


def test_befehle(capsys):
    with pytest.raises(SystemExit):
        cli.main(["--help"])
    hilfe = capsys.readouterr().out
    for befehl in ("einrichten", "aktualisieren", "zurueck", "status", "entfernen"):
        assert befehl in hilfe
