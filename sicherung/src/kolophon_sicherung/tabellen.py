"""Die Delta-Tabellen über Spark Connect, lokal wie in Databricks. Nur, was Serverless kann."""
import pyarrow
from kolophon_pipeline.speicher_spark import SparkSpeicher


def _name(*teile: str) -> str:
    return ".".join("`" + t.replace("`", "``") + "`" for t in teile)


class SparkTabellen:
    def __init__(self, spark, katalog: str):
        self.spark, self.katalog = spark, katalog
        # Anlegen und Schreiben genau so wie die Pipeline
        self._speicher = SparkSpeicher(spark, katalog)

    def _schemas(self) -> list[str]:
        return [z[0] for z in self.spark.sql(f"SHOW SCHEMAS IN {_name(self.katalog)}").collect()]

    def _tabellen(self, schema: str) -> list[str]:
        zeilen = self.spark.sql(f"SHOW TABLES IN {_name(self.katalog, schema)}").collect()
        return sorted(z.tableName for z in zeilen if not z.isTemporary)

    def vorhandene(self, schema: str) -> dict[str, list[list[str]]]:
        """Je Tabelle im Schema die Spalten mit Typ, so wie sie dastehen."""
        if schema not in self._schemas():
            return {}
        return {
            name: [[spalte.lower(), typ.upper()]
                   for spalte, typ in self.spark.table(_name(self.katalog, schema, name)).dtypes]
            for name in self._tabellen(schema)
        }

    def lesen(self, schema: str, tabelle: str) -> pyarrow.Table:
        return self.spark.table(_name(self.katalog, schema, tabelle)).toArrow()

    def anlegen(self, schema: str) -> None:
        self._speicher.anlegen(schema)

    def einfuegen(self, schema: str, tabelle: str, zeilen: list[dict]) -> None:
        self._speicher.einfuegen(schema, tabelle, zeilen)

    def belegt(self) -> list[str]:
        """Alle Tabellen im Katalog, als schema.tabelle."""
        return [f"{schema}.{tabelle}" for schema in self._schemas() if schema != "information_schema"
                for tabelle in self._tabellen(schema)]
