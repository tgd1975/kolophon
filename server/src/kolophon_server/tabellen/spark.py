"""Tabellen über Spark Connect. Adresse und Token kommen aus der Umgebung, wie in Databricks.

Der lokale Spark (4.1.0 mit Delta 4.3.0) bindet keine Parameter: Der Parser von Delta lässt
sie fallen. Deshalb gehen die Werte als einzeilige Tabelle mit, also als Daten und nie im
SQL-Text, und ein LIMIT setzt das DataFrame.

Ohne erreichbaren Spark versuchte es der Client minutenlang. Deshalb prüft jedes Lesen zuerst den
Port, wiederholt nur kurz und gibt nach der Frist der Anfrage auf. Ein aufgegebenes Lesen läuft
weiter; offen sind nie mehr als `offen_hoechstens`, weitere enden sofort.
"""
import os
import queue
import re
import socket
import threading
from collections.abc import Callable
from datetime import datetime
from urllib.parse import urlsplit

from .. import protokoll, zeit
from ..fehler import Fehler
from ..speicher import schema_name
from . import frist, mit_namen

# So meldet Spark Connect, dass es die Sitzung nicht mehr gibt, etwa nach einem Neustart
_SITZUNG_WEG = ("SESSION_CHANGED", "SESSION_CLOSED", "SESSION_NOT_FOUND", "NO_ACTIVE_SESSION")
_LIMIT = re.compile(r"\s+LIMIT :([a-z_]+)$")
_PARAMETER = re.compile(r":([a-z_]+)")
# So lange darf der Aufbau der Verbindung zum Port dauern
_SEKUNDEN_BIS_ZUM_PORT = 2
_WIEDERHOLUNGEN = 2  # vom Client selbst: Vorgabe wären 15 mit bis zu einer Minute Pause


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


def _pruefe_erreichbar() -> None:
    adresse = urlsplit(os.environ.get("SPARK_REMOTE", ""))
    if adresse.scheme == "sc":
        socket.create_connection(
            (adresse.hostname, adresse.port or 15002), _SEKUNDEN_BIS_ZUM_PORT).close()


def _mit_frist(sekunden: float, aufgabe: Callable, fertig: Callable):
    """Das Ergebnis, sonst TimeoutError. Die Aufgabe läuft dann verlassen weiter: In einem Faden,
    den niemand abwartet, hält sie weder die Anfrage noch das Ende des Servers auf. `fertig` läuft
    an ihrem wirklichen Ende, und zwar bevor der Aufrufer das Ergebnis hat: Sein nächstes Lesen
    braucht den Platz schon."""
    ausgang: queue.SimpleQueue = queue.SimpleQueue()

    def arbeite():
        ergebnis = fehler = None
        try:
            ergebnis = aufgabe()
        except BaseException as gefangen:  # auch er gehört dem Aufrufer
            fehler = gefangen
        fertig()
        ausgang.put((ergebnis, fehler))

    try:
        threading.Thread(target=arbeite, daemon=True).start()
    except BaseException:  # ohne Faden gäbe niemand den Platz zurück
        fertig()
        raise
    try:
        ergebnis, fehler = ausgang.get(timeout=sekunden)
    except queue.Empty:
        raise TimeoutError from None
    if fehler is not None:
        raise fehler
    return ergebnis


class TabellenInSpark:
    def __init__(self, katalog: str, zeitgrenze: float = 15, offen_hoechstens: int = 8):
        self.katalog = katalog
        self.zeitgrenze = zeitgrenze  # Sekunden für alle Lesevorgänge einer Anfrage
        self.offen_hoechstens = offen_hoechstens
        self._plaetze = threading.BoundedSemaphore(offen_hoechstens)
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
        from pyspark.sql.connect.client.retries import DefaultPolicy

        # Sie schreiben bei Fehlern Abfrage, Plan und Werte mit
        for name in ("SQLQueryContextLogger", "DataFrameQueryContextLogger"):
            PySparkLogger.getLogger(name).disabled = True
        sitzung = SparkSession.builder.getOrCreate()
        sitzung.client.set_retry_policies([DefaultPolicy(max_retries=_WIEDERHOLUNGEN)])
        return sitzung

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
            zeilen = self._begrenzt(lambda: self._frage_spark(text, werte, hoechstens))
        except Exception as fehler:
            # Die Meldung nennt Werte, ins Protokoll kommen nur Art und Ort
            protokoll.log.error("Tabellen nicht lesbar: %s", protokoll.ort(fehler))
            raise Fehler("nicht_bereit") from None
        return [{n: _wert(w) for n, w in z.asDict(recursive=True).items()} for z in zeilen]

    def _begrenzt(self, aufgabe: Callable) -> list:
        sekunden = frist.rest(self.zeitgrenze)
        if sekunden <= 0 or not self._plaetze.acquire(blocking=False):
            raise TimeoutError
        return _mit_frist(sekunden, aufgabe, self._plaetze.release)

    def _frage_spark(self, text: str, werte: dict, hoechstens: int | None) -> list:
        _pruefe_erreichbar()
        sitzung = self.sitzung()
        try:
            return _frage(sitzung, text, werte, hoechstens)
        except Exception as fehler:
            if not any(zeichen in str(fehler) for zeichen in _SITZUNG_WEG):
                raise
            # Lesen lässt sich wiederholen: einmal mit neuer Sitzung
            self._verwirf(sitzung)
            return _frage(self.sitzung(), text, werte, hoechstens)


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
