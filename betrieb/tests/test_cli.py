import dataclasses
import os
import socket
from pathlib import Path

import pytest
from kolophon_lokal.dienste import Zustand

from kolophon_betrieb import cli, zustand
from kolophon_betrieb.fehler import Abgelehnt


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


def _laeuft(monkeypatch, ja):
    monkeypatch.setattr(cli.dienste, "status", lambda e: [Zustand("spark", ja, 1), Zustand("postgres", False, 2)])


def test_im_weg_nennt_eine_von_hand_gestartete_umgebung_und_den_port(inst, monkeypatch):
    _laeuft(monkeypatch, True)
    with socket.socket() as anderer:
        anderer.bind(("127.0.0.1", 0))
        anderer.listen()
        meldungen = cli.im_weg(dataclasses.replace(inst, port=anderer.getsockname()[1]))
    assert "kolophon-lokal stop --umgebung test" in meldungen[0]
    assert f"PID {os.getpid()}" in meldungen[1] and len(meldungen) == 2


def test_die_selbst_gestartete_umgebung_ist_nicht_im_weg(inst, monkeypatch):
    _laeuft(monkeypatch, True)
    zustand.merke_selbst_gestartet(inst)
    assert cli.im_weg(inst) == []


def test_nur_die_bekannten_dienste(inst):
    """Was weder `server` noch `umgebung` ist, darf nicht aufräumen."""
    zustand.merke_selbst_gestartet(inst)
    with pytest.raises(Abgelehnt):
        cli._dienst(inst, "ordner")
    assert zustand.selbst_gestartet(inst)


@pytest.mark.parametrize("von_hand,alle_laufen,erwartet", [(True, True, True), (True, False, False),
                                                           (False, True, False)],
                         ids=["von-hand", "halb", "eigene-noch-nicht-bereit"])
def test_warte_bereit(inst, monkeypatch, von_hand, alle_laufen, erwartet):
    """Ob eine Migration ansteht, lässt sich erst fragen, wenn die Umgebung fertig ist."""
    monkeypatch.setattr(cli.dienste, "status", lambda e: [Zustand("spark", True, 1), Zustand("pg", alle_laufen, 2)])
    monkeypatch.setattr(cli.time, "sleep", lambda s: None)
    if not von_hand:
        zustand.merke_selbst_gestartet(inst)  # der Dienst startet sie gerade: Auf seine Meldung warten
    assert cli.warte_bereit(inst, frist=0) is erwartet


def test_warte_bereit_auf_die_meldung_des_dienstes(inst, monkeypatch):
    zustand.merke_selbst_gestartet(inst)
    monkeypatch.setattr(cli.time, "sleep", lambda s: zustand.melde_bereit(inst))
    assert cli.warte_bereit(inst, frist=60) is True


def _neu(*argumente):
    return cli.neue_installation(cli._parser().parse_args(["einrichten", *argumente]))


def test_test_und_echt_werden_nie_verwechselt(tmp_path, monkeypatch):
    monkeypatch.setenv("KOLOPHON_CACHE", str(tmp_path / "cache"))
    monkeypatch.setenv("KOLOPHON_TEST_PG_PORT", "1")
    monkeypatch.setenv("KOLOPHON_ECHT_PG_PORT", "2")
    probe, echt = _neu("--umgebung", "test"), _neu()
    assert (probe.umgebung, probe.lokal().pg_port) == ("test", 1)
    assert (echt.umgebung, echt.lokal().pg_port) == ("echt", 2)
    assert "KOLOPHON_ECHT_PG_PORT" not in probe.variablen


def test_datenordner(tmp_path, monkeypatch):
    haupt = cli.einstellungen.haupt_ordner(Path(cli.__file__).parent)
    assert _neu().wurzel == haupt / "data" and _neu().repo == haupt
    monkeypatch.setenv("KOLOPHON_DATA", str(tmp_path / "a"))
    assert _neu().wurzel == tmp_path / "a"
    assert _neu("--wurzel", str(tmp_path / "b")).wurzel == tmp_path / "b"


@pytest.mark.parametrize("welcher,gerufen", [("umgebung", "laufe"), ("umgebung-ende", "ende")])
def test_dienst_startet_oder_raeumt_auf(inst, monkeypatch, welcher, gerufen):
    for name, rc in (("laufe", 11), ("ende", 12)):
        monkeypatch.setattr(cli.umgebung_dienst.Umgebungsdienst, name, lambda self, rc=rc: rc)
    assert cli._dienst(inst, welcher) == {"laufe": 11, "ende": 12}[gerufen]


def _programm(datei, rc):
    datei.parent.mkdir(parents=True)
    datei.write_text(f"#!/bin/sh\necho kaputt >&2\nexit {rc}\n")
    datei.chmod(0o755)


def test_fehler_der_programme_aus_der_kopie_kommen_an(inst):
    inst = dataclasses.replace(inst, aktuell="abc")
    for baustein in ("lokal", "betrieb"):
        _programm(inst.programm("abc") / baustein / ".venv" / "bin" / f"kolophon-{baustein}", 7)
    assert cli._lokal(inst, "start") == (7, "kaputt\n")
    assert cli._delegiere(inst, "abc") == 7
