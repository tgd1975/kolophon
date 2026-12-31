"""Wird von test_dienste.py aufgerufen: ein Test, wie ihn Pipeline oder Server schreiben würden."""


def test_sitzung_und_schema(spark, testschema):
    assert spark.sql("SELECT 1 AS n").collect()[0].n == 1
    spark.sql(f"CREATE TABLE {testschema}.t (n INT) USING DELTA").collect()
    assert spark.table(f"{testschema}.t").count() == 0


def test_code_der_pipeline_braucht_nichts_lokales(spark, testschema):
    from pyspark.sql import SparkSession

    sitzung = SparkSession.builder.getOrCreate()  # wie in Databricks: Adresse und Token kommen aus der Umgebung
    sitzung.createDataFrame([(1,)], "n int").write.saveAsTable(f"{testschema}.u")
    assert spark.table(f"{testschema}.u").count() == 1
