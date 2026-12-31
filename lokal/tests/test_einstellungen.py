import subprocess
from pathlib import Path

import pytest

from kolophon_lokal import einstellungen


def test_test_ist_vorgabe_und_von_echt_getrennt(tmp_path):
    env = {"KOLOPHON_DATA": str(tmp_path)}
    test = einstellungen.lade(umgebungsvariablen=env)
    echt = einstellungen.lade("echt", env)
    assert test.umgebung == "test"
    assert test.datenordner == tmp_path / "test"
    assert echt.datenordner == tmp_path / "echt"
    assert test.katalog != echt.katalog
    ports = [test.spark_port, test.uc_port, test.pg_port, echt.spark_port, echt.uc_port, echt.pg_port]
    assert len(set(ports)) == 6
    assert test.pg_datenbank != echt.pg_datenbank
    assert test.pg_passwortdatei != echt.pg_passwortdatei


def test_unbekannte_umgebung_wird_abgelehnt():
    with pytest.raises(ValueError):
        einstellungen.lade("produktiv", {})


def test_vorgabe_liegt_im_haupt_ordner_auch_aus_einem_worktree(tmp_path):
    haupt = tmp_path / "haupt"
    haupt.mkdir()
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "core.hooksPath=/dev/null"]
    subprocess.run([*git, "init", "-q"], cwd=haupt, check=True)
    subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", "x"], cwd=haupt, check=True)
    subprocess.run([*git, "worktree", "add", "-q", str(tmp_path / "zweig")], cwd=haupt, check=True)
    assert einstellungen.haupt_ordner(tmp_path / "zweig") == haupt


def test_vorgaben_ohne_umgebungsvariablen():
    e = einstellungen.lade("test", {})
    assert e.wurzel.name == "data"
    assert (e.wurzel.parent / ".git").is_dir(), "Haupt-Ordner, kein Worktree"
    assert e.cache == Path.home() / ".cache" / "kolophon"
    assert e.konfig == Path.home() / ".config" / "kolophon"


def test_ohne_repository_braucht_es_die_angabe(tmp_path):
    with pytest.raises(einstellungen.EinstellungsFehler, match="KOLOPHON_DATA"):
        einstellungen.haupt_ordner(tmp_path)


def test_wurzel_und_ports_sind_waehlbar(tmp_path):
    env = {"KOLOPHON_DATA": str(tmp_path / "egal"), "KOLOPHON_TEST_SPARK_PORT": "23456"}
    e = einstellungen.lade("test", env, wurzel=tmp_path / "gewaehlt")
    assert e.wurzel == tmp_path / "gewaehlt"
    assert e.spark_port == 23456
    assert e.spark_remote == "sc://localhost:23456", "nur so verbindet der Client mit Token ohne TLS"
    assert einstellungen.lade("echt", env).spark_port != 23456


def test_verbindung_fuer_pipeline_und_server_ohne_passwort(e):
    v = e.verbindung()
    assert v["SPARK_REMOTE"] == e.spark_remote
    assert v["KOLOPHON_KATALOG"] == e.katalog
    assert v["KOLOPHON_BILDER"] == str(e.bilder)
    assert v["KOLOPHON_UC_URL"] == f"http://127.0.0.1:{e.uc_port}"
    assert (v["PGHOST"], v["PGPORT"], v["PGDATABASE"]) == ("127.0.0.1", str(e.pg_port), e.pg_datenbank)
    assert v["PGPASSFILE"] == str(e.pgpassdatei)
    assert "PGPASSWORD" not in v

    assert "SPARK_CONNECT_AUTHENTICATE_TOKEN" not in v


def test_eigene_listen_kommen_aus_dem_datenordner_wenn_es_sie_gibt(tmp_path):
    """Auch aus einem Worktree gilt die Datei des Haupt-Ordners; ohne sie wird nichts genannt."""
    env = {"KOLOPHON_DATA": str(tmp_path)}
    for umgebung in einstellungen.UMGEBUNGEN:
        assert "KOLOPHON_BESONDERE" not in einstellungen.lade(umgebung, env).verbindung()
    (tmp_path / "besondere.toml").write_text("")
    for umgebung in einstellungen.UMGEBUNGEN:
        v = einstellungen.lade(umgebung, env).verbindung()
        assert v["KOLOPHON_BESONDERE"] == str(tmp_path / "besondere.toml")


def test_eine_genannte_datei_geht_vor_auch_wenn_sie_fehlt(tmp_path):
    """Dann bricht die Pipeline ab, statt still ohne die Listen zu laufen."""
    (tmp_path / "besondere.toml").write_text("")
    env = {"KOLOPHON_DATA": str(tmp_path), "KOLOPHON_BESONDERE": str(tmp_path / "andere.toml")}
    assert einstellungen.lade(umgebungsvariablen=env).verbindung()["KOLOPHON_BESONDERE"] == str(
        tmp_path / "andere.toml")


def test_env_zeilen_verweisen_auf_die_tokendatei(e):
    e.konfig.mkdir(parents=True)
    e.spark_tokendatei.write_text("geheimnis-fuer-den-test")
    zeilen = e.env_zeilen()
    assert "geheimnis-fuer-den-test" not in zeilen
    assert f'export SPARK_CONNECT_AUTHENTICATE_TOKEN="$(cat {e.spark_tokendatei})"' in zeilen
    lauf = subprocess.run(["sh", "-c", zeilen + 'printf %s "$SPARK_CONNECT_AUTHENTICATE_TOKEN"'],
                          capture_output=True, text=True, check=True)
    assert lauf.stdout == "geheimnis-fuer-den-test"


DATENPFADE = ["datenordner", "bilder", "tabellen", "uc_ordner", "pg_ordner", "warehouse", "laufzeit", "spark_pidfile"]
ANDERE_PFADE = ["logs", "tmp", "pg_passwortdatei", "pgpassdatei", "spark_tokendatei"]


def test_kein_pfad_und_kein_name_gehoert_beiden_umgebungen(tmp_path):
    env = {"KOLOPHON_DATA": str(tmp_path)}
    test, echt = einstellungen.lade("test", env), einstellungen.lade("echt", env)
    for name in DATENPFADE + ANDERE_PFADE:
        assert getattr(test, name) != getattr(echt, name), name
    for e in (test, echt):
        for name in DATENPFADE:
            assert getattr(e, name).is_relative_to(e.datenordner), name

    def namen(e):
        return {e.container("unitycatalog"), e.container("postgres"), e.netz}

    assert not namen(test) & namen(echt)


@pytest.mark.parametrize("name", ["a b", "a:b", "a,b", 'a"b', "a'b", "a\nb", "a\tb"])
@pytest.mark.parametrize("variable", ["KOLOPHON_DATA", "KOLOPHON_CACHE", "KOLOPHON_CONFIG"])
def test_pfade_die_docker_oder_java_zerlegen_wuerden_werden_abgelehnt(tmp_path, variable, name):
    env = {"KOLOPHON_DATA": str(tmp_path), variable: f"{tmp_path}/{name}"}
    with pytest.raises(einstellungen.EinstellungsFehler, match="Zeichen"):
        einstellungen.lade("test", env)
