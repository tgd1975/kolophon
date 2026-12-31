"""Spark Connect als Java-Prozess aus dem Python-Paket pyspark, gebunden an 127.0.0.1."""
import os
import subprocess
import sys
from importlib import util
from pathlib import Path

from . import geheim, prozess
from .einstellungen import TOKEN_VARIABLE

LOG4J = """rootLogger.level = warn
rootLogger.appenderRef.stderr.ref = console
appender.console.type = Console
appender.console.name = console
appender.console.target = SYSTEM_ERR
appender.console.layout.type = PatternLayout
appender.console.layout.pattern = %d{yyyy-MM-dd HH:mm:ss} %p %c{1}: %m%n
"""


class SparkFehler(Exception):
    pass


def spark_home():
    gefunden = util.find_spec("pyspark")
    ordner = Path(gefunden.origin).parent if gefunden else None
    if not ordner or not (ordner / "bin" / "spark-submit").exists():
        raise SparkFehler("Das Paket pyspark mit dem Spark-Server fehlt. "
                          "kolophon-lokal mit 'uv run --project lokal kolophon-lokal' aufrufen.")
    return ordner


def kennung(e):
    return f"kolophon-{e.umgebung}-spark"


def befehl(e, jars):
    java_optionen = (
        f"-Djava.io.tmpdir={e.tmp} -Dderby.system.home={e.tmp} "
        "-Djava.net.preferIPv4Stack=true -Duser.timezone=UTC"
    )
    conf = {
        "spark.connect.grpc.binding.address": "127.0.0.1",
        "spark.connect.grpc.binding.port": e.spark_port,
        "spark.driver.host": "127.0.0.1",
        "spark.driver.bindAddress": "127.0.0.1",
        "spark.sql.extensions": "io.delta.sql.DeltaSparkSessionExtension",
        "spark.sql.catalog.spark_catalog": "org.apache.spark.sql.delta.catalog.DeltaCatalog",
        f"spark.sql.catalog.{e.katalog}": "io.unitycatalog.spark.UCSingleCatalog",
        f"spark.sql.catalog.{e.katalog}.uri": e.uc_url,
        f"spark.sql.catalog.{e.katalog}.token": "ohne-anmeldung",  # der Anschluss verlangt irgendeinen Wert
        "spark.sql.warehouse.dir": e.warehouse,
        # Wie in Databricks: Tabellen ohne Angabe sind Delta. Unity Catalog verlangt für verwaltete Tabellen
        # außerdem catalogManaged; als Vorgabe hier muss der Code der Pipeline es nicht nennen.
        "spark.sql.sources.default": "delta",
        "spark.databricks.delta.properties.defaults.feature.catalogManaged": "supported",
        "spark.sql.session.timeZone": "UTC",
        "spark.sql.ansi.enabled": "true",
        "spark.sql.shuffle.partitions": 4,
        "spark.ui.enabled": "false",
    }
    return [
        str(spark_home() / "bin" / "spark-submit"),
        "--class", "org.apache.spark.sql.connect.service.SparkConnectServer",
        "--name", kennung(e),
        "--master", "local[4]",
        "--driver-memory", "1200m",
        "--driver-java-options", java_optionen,
        "--jars", ",".join(str(j) for j in jars),
        *(teil for name, wert in conf.items() for teil in ("--conf", f"{name}={wert}")),
        "spark-internal",
    ]


def umgebung(e, java_home, basis=None):
    env = {k: v for k, v in (os.environ if basis is None else basis).items()
           if not k.startswith(("SPARK_", "PYSPARK_"))}
    env.update(
        JAVA_HOME=str(java_home), TZ="UTC", SPARK_LOCAL_IP="127.0.0.1", SPARK_LOCAL_DIRS=str(e.tmp),
        SPARK_CONF_DIR=str(e.laufzeit / "spark-conf"),
    )
    # Nur über die Umgebung: In der Befehlszeile (--conf) sähe es jeder am Rechner.
    env[TOKEN_VARIABLE] = geheim.stelle_bereit(e.spark_tokendatei)
    return env


def starte(e, jars, java):
    """Startet den Server losgelöst vom Aufrufer und merkt sich seine Kennung."""
    conf = e.laufzeit / "spark-conf"
    for ordner in (conf, e.tmp, e.logs):
        ordner.mkdir(parents=True, exist_ok=True)
    (conf / "log4j2.properties").write_text(LOG4J)
    env = umgebung(e, Path(java).resolve().parents[1])
    # Python-Funktionen rechnet der Server mit demselben Python wie dieses Programm.
    env["PYSPARK_PYTHON"] = sys.executable
    with (e.logs / "spark.log").open("wb") as log:
        server = subprocess.Popen(
            befehl(e, jars), env=env, cwd=e.tmp, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
            start_new_session=True,
        )
    prozess.merke(e.spark_pidfile, server.pid, kennung(e))
    return server


def protokoll(e, zeilen=20):
    datei = e.logs / "spark.log"
    return "\n".join(datei.read_text(errors="replace").splitlines()[-zeilen:]) if datei.exists() else ""


_FRAGE = """import sys
from pyspark.sql import SparkSession
sitzung = SparkSession.builder.getOrCreate()
sitzung.sql(f"SHOW SCHEMAS IN {sys.argv[1]}").collect()
sitzung.stop()
"""


def abfrage(e):
    """Stellt über Spark Connect eine Frage an den Katalog; scheitert, wenn etwas dazwischen fehlt.

    In einem eigenen Prozess: so wie Pipeline und Server sich verbinden, mit Frist, und ohne eine Sitzung im
    Aufrufer zu hinterlassen. Deren Aufräumen kann in pyspark den Aufrufer verklemmen.
    """
    env = {k: v for k, v in os.environ.items() if not k.startswith(("SPARK_", "PYSPARK_"))}
    env["SPARK_REMOTE"] = e.spark_remote
    env[TOKEN_VARIABLE] = e.spark_tokendatei.read_text()
    lauf = subprocess.run([sys.executable, "-c", _FRAGE, e.katalog], env=env, capture_output=True, text=True,
                          timeout=180)
    if lauf.returncode != 0:
        zeilen = lauf.stderr.strip().splitlines()
        raise SparkFehler(zeilen[-1] if zeilen else "Die Abfrage ist ohne Meldung gescheitert")
