from pathlib import Path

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
