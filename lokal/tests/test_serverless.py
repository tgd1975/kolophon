import pytest

from conftest import REPO
from kolophon_lokal import serverless


def _befunde(tmp_path, name, text):
    (tmp_path / name).write_text(text)
    return serverless.pruefe([tmp_path])


@pytest.mark.parametrize("code", [
    "spark.sparkContext.parallelize([1])",
    "from pyspark import SparkContext",
    "from pyspark.rdd import RDD",
    "n = df.rdd.getNumPartitions()",
    "df.checkpoint()",
    "df.localCheckpoint()",
    "df.cache()",
    "df.persist(StorageLevel.DISK_ONLY)",
    "df.unpersist()",
    "spark.catalog.cacheTable('t')",
    "spark.catalog.clearCache()",
    "df.createGlobalTempView('v')",
    "df.createOrReplaceGlobalTempView('v')",
    "spark.table('global_temp.v')",
    "spark.sql('CACHE TABLE t')",
    "spark.sql('cache lazy table t')",
    "spark.sql(f'UNCACHE TABLE {t}')",
    "spark.sql('CLEAR CACHE')",
    "spark.sql('REFRESH TABLE t')",
    "spark.sql('CREATE OR REPLACE GLOBAL TEMPORARY VIEW v AS SELECT 1')",
    "spark.sql('SELECT ${env:HOME}')",
    "spark.conf.set('spark.sql.autoBroadcastJoinThreshold', -1)",
    "spark.sql('SET spark.executor.memory = 4g')",
    "SparkSession.builder.master('local[4]').getOrCreate()",
    "SparkSession.builder.config('spark.jars', 'x').getOrCreate()",
    "q = df.writeStream.trigger(processingTime='1 minute').toTable('t')",
    "q = df.writeStream.trigger(continuous='1 second').toTable('t')",
    "q = df.writeStream.option('a', 'b').toTable('t')",
    "spark.read.csv('dbfs:/x')",
    "x = spark._jvm.java.lang.System",
])
def test_verbotenes_wird_gemeldet(tmp_path, code):
    befunde = _befunde(tmp_path, "schritt.py", f"# Kopf\n{code}\n")
    assert [b.zeile for b in befunde][:1] == [2], code


@pytest.mark.parametrize("code", [
    "df = spark.table('kolophon_test.bronze.fotos').where('lesbar')",
    "spark.sql('MERGE INTO a USING b ON a.id = b.id WHEN NOT MATCHED THEN INSERT *')",
    "df.createOrReplaceTempView('neu')",
    "spark.conf.set('spark.sql.shuffle.partitions', '4')",
    "from functools import cache\n\n@cache\ndef f():\n    return 1",
    "import functools\ng = functools.cache(len)",
    '"""Serverless kennt kein CACHE TABLE und keine global_temp.-Views."""',
    "q = df.writeStream.trigger(availableNow=True).toTable('t')",
    "df.cache()  # serverless-ok: ist kein DataFrame",
])
def test_erlaubtes_bleibt_still(tmp_path, code):
    assert _befunde(tmp_path, "schritt.py", code + "\n") == []


def test_sql_dateien(tmp_path):
    befunde = _befunde(
        tmp_path, "schritt.sql",
        "-- CACHE TABLE nur im Kommentar\n/* CLEAR CACHE\n */\nSELECT 1;\nCACHE TABLE t;\nSELECT * FROM global_temp.v;\n",
    )
    assert [b.zeile for b in befunde] == [5, 6]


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
