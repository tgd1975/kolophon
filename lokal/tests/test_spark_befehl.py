import stat
import subprocess
from pathlib import Path

import pytest

from kolophon_lokal import spark


def test_befehl_hat_die_festen_einstellungen(e):
    b = spark.befehl(e, [Path("/j/a.jar"), Path("/j/b.jar")])
    conf = dict(b[i + 1].split("=", 1) for i, a in enumerate(b) if a == "--conf")
    assert b[b.index("--master") + 1] == "local[4]"
    assert b[b.index("--driver-memory") + 1] == "1200m"
    assert b[b.index("--name") + 1] == "kolophon-test-spark"
    assert b[b.index("--jars") + 1] == "/j/a.jar,/j/b.jar"
    assert conf["spark.connect.grpc.binding.address"] == "127.0.0.1"
    assert conf["spark.connect.grpc.binding.port"] == str(e.spark_port)
    assert conf["spark.driver.host"] == conf["spark.driver.bindAddress"] == "127.0.0.1"
    assert conf["spark.sql.session.timeZone"] == "UTC"
    assert conf["spark.sql.ansi.enabled"] == "true"
    assert conf["spark.ui.enabled"] == "false"
    assert conf[f"spark.sql.catalog.{e.katalog}.uri"] == f"http://127.0.0.1:{e.uc_port}"


def test_umgebung_des_prozesses_bleibt_frei_von_fremden_spark_variablen(e):
    env = spark.umgebung(e, "/j17", {"SPARK_REMOTE": "sc://x", "SPARK_CONF_DIR": "/y", "PYSPARK_X": "1", "PATH": "/bin"})
    assert "SPARK_REMOTE" not in env and "PYSPARK_X" not in env
    assert env["SPARK_LOCAL_IP"] == "127.0.0.1"
    assert env["SPARK_CONF_DIR"] != "/y"
    assert env["TZ"] == "UTC"
    assert env["SPARK_LOCAL_DIRS"].startswith(str(e.cache))
    assert env["PATH"] == "/bin"


def test_delta_ist_die_vorgabe_wie_in_databricks(e):
    b = spark.befehl(e, [])
    conf = dict(b[i + 1].split("=", 1) for i, a in enumerate(b) if a == "--conf")
    assert conf["spark.sql.sources.default"] == "delta"
    assert conf["spark.databricks.delta.properties.defaults.feature.catalogManaged"] == "supported"
    assert conf["spark.sql.warehouse.dir"] == str(e.warehouse)


def test_token_geht_nur_ueber_die_umgebung_an_den_server(e):
    env = spark.umgebung(e, "/j17", {"SPARK_CONNECT_AUTHENTICATE_TOKEN": "fremd"})
    token = env["SPARK_CONNECT_AUTHENTICATE_TOKEN"]
    assert token == e.spark_tokendatei.read_text() and token != "fremd" and len(token) >= 32
    assert stat.S_IMODE(e.spark_tokendatei.stat().st_mode) == 0o600
    assert spark.umgebung(e, "/j17", {})["SPARK_CONNECT_AUTHENTICATE_TOKEN"] == token
    assert not [teil for teil in spark.befehl(e, []) if token in teil or "authenticate" in teil]


def test_startabfrage_laeuft_getrennt_mit_frist_und_token_nur_in_der_umgebung(e, monkeypatch):
    e.konfig.mkdir(parents=True)
    e.spark_tokendatei.write_text("geheimnis-fuer-den-test")
    monkeypatch.setenv("SPARK_REMOTE", "sc://fremd")
    aufrufe = []

    def laeuft(argumente, **k):
        aufrufe.append((argumente, k))
        return subprocess.CompletedProcess(argumente, len(aufrufe) - 1, "", "Traceback\nKatalog fehlt\n")

    monkeypatch.setattr(spark.subprocess, "run", laeuft)
    spark.abfrage(e)
    argumente, k = aufrufe[0]
    assert k["env"]["SPARK_REMOTE"] == e.spark_remote
    assert k["env"]["SPARK_CONNECT_AUTHENTICATE_TOKEN"] == "geheimnis-fuer-den-test"
    assert "geheimnis-fuer-den-test" not in " ".join(argumente)
    assert k["timeout"] > 0
    with pytest.raises(spark.SparkFehler, match="Katalog fehlt"):
        spark.abfrage(e)
