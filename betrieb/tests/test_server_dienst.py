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


def test_belegter_port_wird_genannt_und_niemand_beendet(inst, lage, monkeypatch):
    signale = []
    monkeypatch.setattr(os, "kill", lambda *a: signale.append(a))
    monkeypatch.setattr(os, "killpg", lambda *a: signale.append(a))
    anderer = socket.socket()
    anderer.bind(("127.0.0.1", inst.port))
    anderer.listen()
    gruende = []

    def schlafe(sekunden):
        gruende.append(zustand.grund(inst, "server"))
        with socket.create_connection(("127.0.0.1", inst.port), timeout=5):
            pass  # der andere nimmt noch Verbindungen an
        if len(gruende) == 3:
            anderer.close()

    _starte(inst, lage, schlafe)
    assert len(gruende) == 3 and not signale
    assert str(inst.port) in gruende[0] and f"PID {os.getpid()}" in gruende[0]


def test_mistral_datei_mit_bom(inst, lage, tmp_path):
    (tmp_path / "konfig" / "mistral.env").write_bytes(b"\xef\xbb\xbfMISTRAL_API_KEY=" + SCHLUESSEL.encode())
    assert _starte(inst, lage)["env"]["MISTRAL_API_KEY"] == SCHLUESSEL


@pytest.mark.parametrize("inhalt", [f"MISTRAL_API_KEY={SCHLUESSEL}\n".encode("utf-16"), b"# K\xfcrzel\n"],
                         ids=["utf-16", "latin-1"])
def test_mistral_datei_ohne_utf8_haelt_nichts_auf(inst, lage, tmp_path, capsys, inhalt):
    (tmp_path / "konfig" / "mistral.env").write_bytes(inhalt)
    assert "MISTRAL_API_KEY" not in _starte(inst, lage)["env"]
    aus = capsys.readouterr().out
    assert "UTF-8" in aus and SCHLUESSEL not in aus


def test_nur_die_variable_aus_ki_toml_und_nur_aus_der_datei(inst, lage, tmp_path, monkeypatch):
    datei = tmp_path / "konfig" / "mistral.env"
    datei.write_text(f"MISTRAL_API_KEY={SCHLUESSEL}\nLD_PRELOAD=/tmp/x.so\nPGHOST=anderswo\n")
    datei.chmod(0o644)
    monkeypatch.setenv("LD_PRELOAD", "")
    env = _starte(inst, lage)["env"]
    assert env["MISTRAL_API_KEY"] == SCHLUESSEL and env["LD_PRELOAD"] == "" and env["PGHOST"] == "127.0.0.1"
    assert datei.stat().st_mode & 0o777 == 0o600
    datei.unlink()
    monkeypatch.setenv("MISTRAL_API_KEY", "aus-der-umgebung-von-systemd")
    assert "MISTRAL_API_KEY" not in _starte(inst, lage)["env"]  # sonst sagte `status` etwas anderes


@pytest.mark.parametrize("kaputt", ["beenden_sekunden = = 1\n", "[pipeline]\nbefehl = ['uv', 'run']\n",
                                    "[a.b]\nc = 1\n", "[[a]]\nc = 1\n"],
                         ids=["syntax", "befehl", "tiefer", "liste"])
def test_kaputte_konfiguration_wird_als_grund_genannt(inst, lage, kaputt):
    (lage / "config" / "server.toml").write_text(kaputt)
    zustand.setze_grund(inst, "server", "Wartet auf die Umgebung.")
    with pytest.raises(ValueError):
        server_dienst.starte(inst, lage, schlafe=lambda s: None, ersetze=lambda *a: None)
    assert "server.toml" in zustand.grund(inst, "server")
