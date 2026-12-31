"""Wird von test_dienste.py aufgerufen: ein Test, wie ihn Pipeline oder Server schreiben würden."""


def test_sitzung_und_schema(spark, testschema):
    assert spark.sql("SELECT 1 AS n").collect()[0].n == 1
    spark.sql(
        f"CREATE TABLE {testschema}.t (n INT) USING DELTA TBLPROPERTIES ('delta.feature.catalogManaged'='supported')"
    ).collect()
    assert spark.table(f"{testschema}.t").count() == 0
