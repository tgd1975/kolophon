"""Tabellen über Spark Connect. Adresse und Token kommen aus der Umgebung, wie in Databricks.

Der lokale Spark (4.1.0 mit Delta 4.3.0) bindet keine Parameter: Der Parser von Delta lässt
sie fallen. Deshalb gehen die Werte als einzeilige Tabelle mit, also als Daten und nie im
SQL-Text, und ein LIMIT setzt das DataFrame.
"""
import os
import re
import threading
from datetime import datetime

from .. import protokoll, zeit
from ..fehler import Fehler
from ..speicher import schema_name
from . import mit_namen

# So meldet Spark Connect, dass es die Sitzung nicht mehr gibt, etwa nach einem Neustart
_SITZUNG_WEG = ("SESSION_CHANGED", "SESSION_CLOSED", "SESSION_NOT_FOUND", "NO_ACTIVE_SESSION")
_LIMIT = re.compile(r"\s+LIMIT :([a-z_]+)$")
_PARAMETER = re.compile(r":([a-z_]+)")


def binde(sql: str, parameter: dict | None) -> tuple[str, dict, int | None]:
    """SQL-Text mit Verweisen auf `{werte}`, die Werte dazu und die Zahl für LIMIT."""
    werte = dict(parameter or {})
    hoechstens = None
    treffer = _LIMIT.search(sql)
    if treffer:
        hoechstens = werte.pop(treffer[1], None)
        if type(hoechstens) is not int:
            raise ValueError("LIMIT braucht eine ganze Zahl")
        sql = sql[:treffer.start()]
    genannt = set(_PARAMETER.findall(sql))
    if genannt != set(werte):
        raise ValueError("Parameter und SQL-Text passen nicht zusammen")
    return _PARAMETER.sub(lambda t: f"(SELECT `{t[1]}` FROM {{werte}})", sql), werte, hoechstens


class TabellenInSpark:
    def __init__(self, katalog: str):
        self.katalog = katalog
        self._sitzung = None  # eine je Programm, neu erst, wenn Spark sie nicht mehr kennt
        self._sperre = threading.Lock()

    def fehlt(self) -> str | None:
        """Was in der Umgebung fehlt, um die Tabellen zu erreichen."""
        if not os.environ.get("SPARK_REMOTE"):
            return "SPARK_REMOTE ist nicht gesetzt (lokal/README.md)."
        return None

    def name(self, sammlung: str, tabelle: str) -> str:
        return f"`{self.katalog}`.`{schema_name(sammlung)}`.`{tabelle}`"

    def sitzung(self):
        with self._sperre:
            if self._sitzung is None:
                self._sitzung = self._neue_sitzung()
            return self._sitzung

    def _neue_sitzung(self):
        from pyspark.logger import PySparkLogger
        from pyspark.sql import SparkSession

        # Sie schreiben bei Fehlern Abfrage, Plan und Werte mit
        for name in ("SQLQueryContextLogger", "DataFrameQueryContextLogger"):
            PySparkLogger.getLogger(name).disabled = True
        return SparkSession.builder.getOrCreate()

    def _verwirf(self, sitzung) -> None:
        with self._sperre:
            if self._sitzung is not sitzung:
                return  # ein anderer Faden war schneller
            self._sitzung = None
        try:
            sitzung.stop()  # sonst gibt getOrCreate dieselbe wieder
        except Exception as fehler:
            protokoll.log.warning("Alte Sitzung nicht beendet: %s", protokoll.ort(fehler))

    def lies(self, sammlung, sql, parameter=None):
        text, _ = mit_namen(sql, lambda tabelle: self.name(sammlung, tabelle))
        text, werte, hoechstens = binde(text, parameter)
        try:
            sitzung = self.sitzung()
            try:
                zeilen = _frage(sitzung, text, werte, hoechstens)
            except Exception as fehler:
                if not any(zeichen in str(fehler) for zeichen in _SITZUNG_WEG):
                    raise
                # Lesen lässt sich wiederholen: einmal mit neuer Sitzung
                self._verwirf(sitzung)
                zeilen = _frage(self.sitzung(), text, werte, hoechstens)
        except Exception as fehler:
            # Die Meldung nennt Werte, ins Protokoll kommen nur Art und Ort
            protokoll.log.error("Tabellen nicht lesbar: %s", protokoll.ort(fehler))
            raise Fehler("nicht_bereit") from None
        return [{n: _wert(w) for n, w in z.asDict(recursive=True).items()} for z in zeilen]


def _frage(sitzung, text: str, werte: dict, hoechstens: int | None) -> list:
    if werte:
        tabelle = sitzung.createDataFrame([tuple(werte.values())], list(werte))
        ergebnis = sitzung.sql(text, werte=tabelle)
    else:
        ergebnis = sitzung.sql(text)
    if hoechstens is not None:
        ergebnis = ergebnis.limit(hoechstens)
    return ergebnis.collect()


def _wert(wert):
    # pyspark liefert Zeiten ohne Zone in der Ortszeit des Rechners; astimezone rechnet zurück
    return zeit.schreibe(wert.astimezone()) if isinstance(wert, datetime) else wert
