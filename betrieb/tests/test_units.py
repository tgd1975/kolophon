import dataclasses

from kolophon_betrieb import units


def _texte(inst, tmp_path):
    programm = inst.programm("a" * 40)
    (programm / "config").mkdir(parents=True)
    (programm / "config" / "server.toml").write_text(
        "beenden_sekunden = 40\n[pipeline]\nnachfrist_sekunden = 50\n")
    texte = units.texte(inst, programm)
    return programm, texte[inst.unit("umgebung")], texte[inst.unit("server")]


def test_die_dienste_laufen_nur_aus_der_programmkopie_und_ohne_uv(inst, tmp_path):
    programm, *texte = _texte(inst, tmp_path)
    for text in texte:
        befehle = [z.split("=", 1)[1] for z in text.splitlines() if z.startswith(("ExecStart=", "ExecStopPost="))]
        assert befehle
        for befehl in befehle:
            assert befehl.startswith(f'"{programm}/betrieb/.venv/bin/kolophon-betrieb" dienst ')
        assert str(inst.repo) not in text
        assert "uv run" not in text and "snap" not in text


def test_keine_zugangsdaten_in_den_dienstdateien(inst, tmp_path):
    _, *texte = _texte(inst, tmp_path)
    for text in texte:
        for wort in ("TOKEN", "MISTRAL", "PGPASS", "Environment=KOLOPHON", "mistral.env"):
            assert wort not in text


def test_reihenfolge_und_gemeinsamer_neustart(inst, tmp_path):
    _, umgebung, server = _texte(inst, tmp_path)
    for zeile in ("PartOf=", "Wants=", "After="):
        assert f"{zeile}{inst.unit('umgebung')}" in server.splitlines()
    assert "WantedBy=default.target" in umgebung and "WantedBy=default.target" in server


def test_neustart_mit_wachsendem_abstand(inst, tmp_path):
    _, *texte = _texte(inst, tmp_path)
    for text in texte:
        zeilen = text.splitlines()
        assert "Restart=always" in zeilen and "StartLimitIntervalSec=0" in zeilen
        assert any(z.startswith("RestartSteps=") for z in zeilen)
        assert any(z.startswith("RestartMaxDelaySec=") for z in zeilen)


def test_beenden_laesst_dem_server_zeit_fuer_bezahltes(inst, tmp_path):
    """mixed: SIGTERM nur an den Server. Er schickt der Pipeline selbst Strg+C."""
    _, umgebung, server = _texte(inst, tmp_path)
    assert "KillMode=mixed" in server.splitlines()
    assert "TimeoutStopSec=150" in server.splitlines()  # 40 + 50 + 60 Reserve
    assert "KillMode=control-group" in umgebung.splitlines()


def test_anderer_name_andere_bezuege(inst, tmp_path):
    inst = dataclasses.replace(inst, name="anders")
    _, _, server = _texte(inst, tmp_path)
    assert "PartOf=anders-umgebung.service" in server
