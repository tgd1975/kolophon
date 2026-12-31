import pytest

from conftest import REPO
from kolophon_lokal import serverless


def _befunde(tmp_path, name, text):
    (tmp_path / name).write_text(text)
    return serverless.pruefe([tmp_path])


RDD, CACHE, CHECKPOINT = serverless._RDD, serverless._CACHE, serverless._CHECKPOINT
GLOBAL, CONF, TRIGGER = serverless._GLOBAL, serverless._CONF, serverless._TRIGGER
REFRESH = "REFRESH TABLE gibt es dort nicht"
MASTER = "die Sitzung stellt dort Databricks bereit; kein master()"


@pytest.mark.parametrize("code, grund", [
    ("spark.sparkContext.parallelize([1])", RDD),
    ("from pyspark import SparkContext", RDD),
    ("from pyspark import SparkConf", RDD),
    ("from pyspark.sql import SQLContext", RDD),
    ("from pyspark.sql import HiveContext", RDD),
    ("from pyspark.rdd import RDD", RDD),
    ("import pyspark.rdd", RDD),
    ("pyspark.SparkContext.getOrCreate()", RDD),
    ("ps.sql.SQLContext(x)", RDD),
    ("n = df.rdd.getNumPartitions()", RDD),
    ("x = spark._jvm.java.lang.System", RDD),
    ("x = spark._jsc.hadoopConfiguration()", RDD),
    ("x = df._jdf.queryExecution()", RDD),
    ("x = spark._sc", RDD),
    ("x = spark._jsparkSession", RDD),
    ("df.checkpoint()", CHECKPOINT),
    ("df.localCheckpoint()", CHECKPOINT),
    ("df.cache()", CACHE),
    ("df.persist(StorageLevel.DISK_ONLY)", CACHE),
    ("df.unpersist()", CACHE),
    ("spark.catalog.cacheTable('t')", CACHE),
    ("spark.catalog.uncacheTable('t')", CACHE),
    ("spark.catalog.clearCache()", CACHE),
    ("spark.catalog.refreshTable('t')", REFRESH),
    ("df.createGlobalTempView('v')", GLOBAL),
    ("df.createOrReplaceGlobalTempView('v')", GLOBAL),
    ("spark.table('global_temp.v')", GLOBAL),
    ("spark.sql('CACHE TABLE t')", CACHE),
    ("spark.sql('cache lazy table t')", CACHE),
    ("spark.sql(f'UNCACHE TABLE {t}')", CACHE),
    ("spark.sql('CLEAR CACHE')", CACHE),
    ("spark.sql('REFRESH TABLE t')", REFRESH),
    ("spark.sql('CREATE OR REPLACE GLOBAL TEMPORARY VIEW v AS SELECT 1')", GLOBAL),
    ("spark.sql('''CREATE GLOBAL TEMPORARY\nVIEW v AS SELECT 1''')", GLOBAL),
    ("spark.sql(sqlQuery='cache table t')", CACHE),
    ("spark.sql('cache table ' + t)", CACHE),
    ("spark.sql('cache ' + 'table t')", CACHE),
    ("spark.sql('cache table {}'.format(t))", CACHE),
    ("spark.sql('cache table %s' % t)", CACHE),
    ("spark.sql('SELECT ${env:HOME}')", "Hive-Variablen ${...} gibt es dort nicht"),
    ("spark.sql('SELECT 1; SET spark.executor.memory = 4g')", CONF),
    ("spark.sql('SET spark.executor.memory = 4g')", CONF),
    ("spark.conf.set('spark.sql.autoBroadcastJoinThreshold', -1)", CONF),
    ("spark.conf.set(key='spark.executor.memory', value='1g')", CONF),
    ("SparkSession.builder.config('spark.jars', 'x').getOrCreate()", CONF),
    ("SparkSession.builder.config(key='spark.jars', value='x')", CONF),
    ("SparkSession.builder.config(map={'spark.jars': 'x'})", CONF),
    ("SparkSession.builder.master('local[4]').getOrCreate()", MASTER),
    ("q = df.writeStream.trigger(processingTime='1 minute').toTable('t')", TRIGGER),
    ("q = df.writeStream.trigger(continuous='1 second').toTable('t')", TRIGGER),
    ("q = df.writeStream.trigger(once=True).toTable('t')", "trigger(once=True) ist dort veraltet; availableNow=True nehmen"),
    ("q = df.writeStream.option('a', 'b').toTable('t')", TRIGGER),
    ("spark.read.csv('dbfs:/x')", "DBFS ist dort eingeschränkt; Dateien liegen im Volume"),
])
def test_verbotenes_wird_mit_grund_gemeldet(tmp_path, code, grund):
    befunde = _befunde(tmp_path, "schritt.py", f"# Kopf\n{code}\n")
    assert [(b.zeile, b.grund) for b in befunde][:1] == [(2, grund)], code


@pytest.mark.parametrize("code, zeile, grund", [
    ("q = 'cache table t'\nspark.sql(q)", 2, CACHE),
    ("q = 'cache table '\nspark.sql(q + name)", 2, CACHE),
    ("K = 'spark.executor.memory'\nspark.conf.set(K, '1g')", 2, CONF),
    ("c = spark.conf\nc.set('spark.executor.memory', '1g')", 2, CONF),
    ("w = df.writeStream\nw.start()", 2, TRIGGER),
    ("w = df.writeStream.option('a', 'b')\nw.toTable('t')", 2, TRIGGER),
])
def test_umwege_ueber_variablen(tmp_path, code, zeile, grund):
    befunde = _befunde(tmp_path, "schritt.py", code + "\n")
    assert grund in [b.grund for b in befunde if b.zeile >= zeile - 1], befunde


@pytest.mark.parametrize("code", [
    "df = spark.table('kolophon_test.bronze.fotos').where('lesbar')",
    "spark.sql('MERGE INTO a USING b ON a.id = b.id WHEN NOT MATCHED THEN INSERT *')",
    "df.createOrReplaceTempView('neu')",
    "spark.sql(\"SELECT '--' AS x; SELECT 1\")",
    "from functools import cache\n\n@cache\ndef f():\n    return 1",
    "import functools\ng = functools.cache(len)",
    '"""Serverless kennt kein CACHE TABLE und keine global_temp.-Views."""',
    "q = df.writeStream.trigger(availableNow=True).toTable('t')",
    "w = df.writeStream.trigger(availableNow=True)\nw.start()",
    "w = df.writeStream\nw = w.trigger(availableNow=True)\nw.toTable('t')",
    "w = df.writeStream\nw.trigger(availableNow=True)\nw.start()",
    "faden.start()",
    "c = spark.conf\nc.set('spark.sql.ansi.enabled', 'true')",
    "SparkSession.builder.config(map={'spark.sql.ansi.enabled': 'true'})",
    "df.cache()  # serverless-ok: ist kein DataFrame",
])
def test_erlaubtes_bleibt_still(tmp_path, code):
    assert _befunde(tmp_path, "schritt.py", code + "\n") == []


@pytest.mark.parametrize("schluessel", sorted([
    "spark.databricks.execution.timeout", "spark.sql.legacy.timeParserPolicy", "spark.sql.session.timeZone",
    "spark.sql.shuffle.partitions", "spark.sql.ansi.enabled", "spark.sql.files.maxPartitionBytes",
]))
def test_erlaubte_einstellungen(tmp_path, schluessel):
    code = f"spark.conf.set('{schluessel}', '1')\nspark.sql('SET {schluessel} = 1')\n"
    assert _befunde(tmp_path, "schritt.py", code) == []


def test_sql_dateien(tmp_path):
    befunde = _befunde(
        tmp_path, "schritt.sql",
        "-- CACHE TABLE nur im Kommentar\n/* CLEAR CACHE\n */\nSELECT 1;\nCACHE TABLE t;\nSELECT * FROM global_temp.v;\n",
    )
    assert [(b.zeile, b.grund) for b in befunde] == [(5, CACHE), (6, GLOBAL)]


@pytest.mark.parametrize("sql, zeile, grund", [
    ("SELECT 1;\nCACHE\n  TABLE t;\n", 2, CACHE),
    ("CREATE OR REPLACE GLOBAL TEMPORARY\nVIEW v AS SELECT 1;\n", 1, GLOBAL),
    ("SELECT 1; SET spark.executor.memory = 4g;\n", 1, CONF),
    ("SELECT 1;\nSET\n  spark.executor.memory = 4g;\n", 2, CONF),
    ("SELECT '--' AS a; CACHE TABLE t;\n", 1, CACHE),
    ("SELECT '/*'; CACHE TABLE t; SELECT '*/';\n", 1, CACHE),
    ("SELECT 'it''s -- x'; CLEAR CACHE;\n", 1, CACHE),
])
def test_sql_ueber_zeilen_und_anweisungen(tmp_path, sql, zeile, grund):
    befunde = _befunde(tmp_path, "schritt.sql", sql)
    assert [(b.zeile, b.grund) for b in befunde] == [(zeile, grund)]


def test_unlesbares_python_ist_ein_befund(tmp_path):
    assert _befunde(tmp_path, "kaputt.py", "def (:\n")


def test_befehlszeile(tmp_path, capsys):
    (tmp_path / "a.py").write_text("df.cache()\n")
    assert serverless.main([str(tmp_path)]) == 1
    assert "a.py:1" in capsys.readouterr().out
    assert serverless.main([str(tmp_path / "gibt-es-nicht")]) == 2


def test_pipeline_ist_serverless_tauglich():
    pipeline = REPO / "pipeline"
    if not pipeline.is_dir():
        pytest.skip("pipeline/ gibt es noch nicht")
    assert serverless.pruefe([pipeline]) == []


def test_sicherung_ist_serverless_tauglich():
    """Sie liest und schreibt dieselben Tabellen, in Phase 2 auch in Databricks."""
    assert serverless.pruefe([REPO / "sicherung" / "src"]) == []
