import os
import socket
import tomllib

import pytest

from kolophon_betrieb import server_dienst, zustand

SCHLUESSEL = "erfundener-schluessel-nur-im-test"


class Ersetzt(Exception):
    pass


@pytest.fixture
def lage(inst, tmp_path):
    programm = inst.programm("a" * 40)
    (programm / "config").mkdir(parents=True)
    (programm / "config" / "server.toml").write_text(
        'backend = "lokal"\nmindestens_frei_bytes = 5\n[pipeline]\nbefehl = ["uv", "run", "--project", "pipeline", '
        '"--frozen", "kolophon-pipeline", "lauf", "--sammlung", "{sammlung}"]\nzeitgrenze_sekunden = 9\n')
    (programm / "config" / "ki.toml").write_text('schluessel_variable = "MISTRAL_API_KEY"\n')
    konfig = tmp_path / "konfig"
    konfig.mkdir()
    (konfig / "mistral.env").write_text(f"# Kommentar\nexport MISTRAL_API_KEY='{SCHLUESSEL}'\n")
    zustand.melde_bereit(inst)
    return programm


def _starte(inst, programm, schlafe=lambda s: None):
    gemerkt = {}

    def ersetze(pfad, argumente, env):
        gemerkt.update(pfad=pfad, argumente=argumente, env=env)
        raise Ersetzt

    with pytest.raises(Ersetzt):
        server_dienst.starte(inst, programm, schlafe=schlafe, ersetze=ersetze)
    return gemerkt


def _frei():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(autouse=True)
def freier_port(request):
    import dataclasses
    if "inst" in request.fixturenames:
        inst = request.getfixturevalue("inst")
        object.__setattr__(inst, "port", _frei())


def test_server_direkt_aus_der_kopie_ohne_geheimnisse_in_der_befehlszeile(inst, lage):
    gemerkt = _starte(inst, lage)
    assert gemerkt["pfad"] == str(lage / "server" / ".venv" / "bin" / "kolophon-server")
    befehl = " ".join(gemerkt["argumente"])
    assert f"start --anmeldung geraeteschluessel --port {inst.port}" in befehl
    env = gemerkt["env"]
    assert env["MISTRAL_API_KEY"] == SCHLUESSEL and env["KOLOPHON_KATALOG"] == "kolophon_test"
    token = env["SPARK_CONNECT_AUTHENTICATE_TOKEN"]
    assert token and token not in befehl and SCHLUESSEL not in befehl
    for datei in inst.ziel.rglob("*"):
        if datei.is_file():
            text = datei.read_text(errors="replace")
            assert token not in text and SCHLUESSEL not in text, datei


def test_ohne_mistral_datei_startet_der_server_trotzdem(inst, lage, tmp_path, monkeypatch):
    monkeypatch.delenv("MISTRAL_API_KEY", raising=False)
    (tmp_path / "konfig" / "mistral.env").unlink()
    assert "MISTRAL_API_KEY" not in _starte(inst, lage)["env"]


def test_kaputte_zeile_in_der_mistral_datei_haelt_den_server_nicht_auf(inst, lage, tmp_path):
    (tmp_path / "konfig" / "mistral.env").write_text(f"OFFEN='ohne Ende\nMISTRAL_API_KEY={SCHLUESSEL}\n")
    assert _starte(inst, lage)["env"]["MISTRAL_API_KEY"] == SCHLUESSEL


def test_pipeline_ohne_uv_und_mit_protokoll(inst, lage):
    gemerkt = _starte(inst, lage)
    konfig = gemerkt["argumente"][gemerkt["argumente"].index("--konfig") + 1]
    with open(konfig, "rb") as datei:
        daten = tomllib.load(datei)
    assert daten["pipeline"]["befehl"] == [
        str(lage / "pipeline" / ".venv" / "bin" / "kolophon-pipeline"), "lauf", "--sammlung", "{sammlung}"]
    assert daten["pipeline"]["zeitgrenze_sekunden"] == 9 and daten["mindestens_frei_bytes"] == 5
    assert os.path.isabs(daten["pipeline"]["protokoll"])
    assert os.path.isdir(os.path.dirname(daten["pipeline"]["protokoll"]))


def test_wartet_auf_die_umgebung(inst, lage):
    zustand.nicht_mehr_bereit(inst)
    gruende = []

    def schlafe(sekunden):
        gruende.append(zustand.grund(inst, "server"))
        zustand.melde_bereit(inst)

    _starte(inst, lage, schlafe)
    assert "Umgebung" in gruende[0] and zustand.grund(inst, "server") == ""


def test_belegter_port_wird_genannt_und_niemand_beendet(inst, lage):
    anderer = socket.socket()
    anderer.bind(("127.0.0.1", inst.port))
    anderer.listen()
    gruende = []

    def schlafe(sekunden):
        gruende.append(zustand.grund(inst, "server"))
        assert anderer.fileno() >= 0
        if len(gruende) == 3:
            anderer.close()

    _starte(inst, lage, schlafe)
    assert len(gruende) == 3
    assert str(inst.port) in gruende[0] and f"PID {os.getpid()}" in gruende[0]
