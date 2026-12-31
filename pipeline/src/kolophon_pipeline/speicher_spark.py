"""Tabellen über Spark Connect, lokal wie in Databricks. Nur, was Serverless kann."""
import logging
import re
import uuid
from datetime import UTC, datetime, timedelta

import kolophon_contracts as vertrag
from pyspark.logger import PySparkLogger

_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_EPOCHE = datetime(1970, 1, 1, tzinfo=UTC)


# pyspark schreibt bei einem Fehler Meldung, Abfrage, Plan und damit Werte ins Protokoll
_PROTOKOLLE_MIT_WERTEN = (
    "SQLQueryContextLogger", "DataFrameQueryContextLogger", "pyspark.sql.connect.client.logging",
)


def ohne_werte_im_protokoll() -> None:
    for name in _PROTOKOLLE_MIT_WERTEN:
        PySparkLogger.getLogger(name).disabled = True


def _sicher(name: str) -> str:
    if not _NAME.fullmatch(name):
        raise ValueError("unzulässiger Name für Katalog, Schema oder Tabelle")
    return f"`{name}`"


class SparkSpeicher:
    def __init__(self, spark, katalog: str):
        ohne_werte_im_protokoll()
        self.spark, self.katalog = spark, katalog

    def _voll(self, schema: str, tabelle: str) -> str:
        return ".".join(map(_sicher, (self.katalog, schema, tabelle)))

    def anlegen(self, schema: str) -> None:
        ziel = f"{_sicher(self.katalog)}.{_sicher(schema)}"
        self.spark.sql(f"CREATE SCHEMA IF NOT EXISTS {ziel}").collect()
        da = {z.tableName for z in self.spark.sql(f"SHOW TABLES IN {ziel}").collect()}
        for name in vertrag.tabellen():
            if name in da:
                continue
            spalten = ", ".join(
                f"{_sicher(s['name'])} {s['typ']}{' NOT NULL' if s['pflicht'] else ''}"
                for s in vertrag.tabelle(name)["spalten"]
            )
            self.spark.sql(
                f"CREATE TABLE IF NOT EXISTS {self._voll(schema, name)} ({spalten}) USING DELTA"
            ).collect()

    def lesen(self, schema: str, tabelle: str) -> list[dict]:
        spalten = vertrag.tabelle(tabelle)["spalten"]
        # Zeiten als Zahl: Sonst hängt das Ergebnis von der Zeitzone des Rechners ab
        auswahl = [
            f"unix_micros({_sicher(s['name'])}) AS {_sicher(s['name'])}"
            if s["typ"] == "TIMESTAMP" else _sicher(s["name"])
            for s in spalten
        ]
        zeiten = [s["name"] for s in spalten if s["typ"] == "TIMESTAMP"]
        zeilen = []
        for roh in self.spark.table(self._voll(schema, tabelle)).selectExpr(*auswahl).collect():
            werte = roh.asDict()
            for name in zeiten:
                if werte[name] is not None:
                    werte[name] = _EPOCHE + timedelta(microseconds=werte[name])
            zeilen.append(werte)
        return zeilen

    def einfuegen(self, schema: str, tabelle: str, zeilen: list[dict]) -> None:
        self._merge(schema, tabelle, zeilen, "WHEN NOT MATCHED THEN INSERT *")

    def aendern(self, schema: str, tabelle: str, zeilen: list[dict]) -> None:
        self._merge(schema, tabelle, zeilen,
                    "WHEN MATCHED THEN UPDATE SET * WHEN NOT MATCHED THEN INSERT *")

    def loeschen(self, schema: str, tabelle: str, zeilen: list[dict]) -> None:
        self._merge(schema, tabelle, zeilen, "WHEN MATCHED THEN DELETE")

    def _merge(self, schema: str, tabelle: str, zeilen: list[dict], was: str) -> None:
        definition = vertrag.tabelle(tabelle)
        spalten = definition["spalten"]
        typen = ", ".join(
            f"{_sicher(s['name'])} {'BIGINT' if s['typ'] == 'TIMESTAMP' else s['typ']}" for s in spalten
        )
        daten = [
            tuple(
                (z[s["name"]] - _EPOCHE) // timedelta(microseconds=1)
                if s["typ"] == "TIMESTAMP" and z[s["name"]] is not None else z[s["name"]]
                for s in spalten
            )
            for z in zeilen
        ]
        auswahl = [
            f"timestamp_micros({_sicher(s['name'])}) AS {_sicher(s['name'])}"
            if s["typ"] == "TIMESTAMP" else _sicher(s["name"])
            for s in spalten
        ]
        sicht = f"neu_{uuid.uuid4().hex}"
        self.spark.createDataFrame(daten, typen).selectExpr(*auswahl).createOrReplaceTempView(sicht)
        gleich = " AND ".join(f"ziel.{_sicher(s)} = neu.{_sicher(s)}" for s in definition["schluessel"])
        try:
            self.spark.sql(
                f"MERGE INTO {self._voll(schema, tabelle)} AS ziel USING {sicht} AS neu ON {gleich} {was}"
            ).collect()
        finally:
            self.spark.catalog.dropTempView(sicht)
