"""Tabellen über Spark Connect. Adresse und Token kommen aus der Umgebung, wie in Databricks."""
import threading
from datetime import datetime

from .. import protokoll, zeit
from ..fehler import Fehler
from . import mit_namen


class TabellenInSpark:
    def __init__(self, katalog: str):
        self.katalog = katalog
        self._sitzung = None  # eine je Programm
        self._sperre = threading.Lock()

    def name(self, sammlung: str, tabelle: str) -> str:
        return f"`{self.katalog}`.`{sammlung.replace('-', '_')}`.`{tabelle}`"

    def sitzung(self):
        with self._sperre:
            if self._sitzung is None:
                from pyspark.sql import SparkSession

                self._sitzung = SparkSession.builder.getOrCreate()
            return self._sitzung

    def lies(self, sammlung, sql, parameter=None):
        text, _ = mit_namen(sql, lambda tabelle: self.name(sammlung, tabelle))
        try:
            zeilen = self.sitzung().sql(text, args=parameter or {}).collect()
        except Exception as fehler:
            # Die Meldung nennt Werte, ins Protokoll kommen nur Art und Ort
            protokoll.log.error("Tabellen nicht lesbar: %s", protokoll.ort(fehler))
            raise Fehler("nicht_bereit") from None
        return [{n: _wert(w) for n, w in z.asDict(recursive=True).items()} for z in zeilen]


def _wert(wert):
    # pyspark liefert Zeiten ohne Zone in der Ortszeit des Rechners; astimezone rechnet zurück
    return zeit.schreibe(wert.astimezone()) if isinstance(wert, datetime) else wert
