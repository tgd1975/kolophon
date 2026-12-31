"""Was die Abschnitte des Funktionstests gemeinsam haben."""
import os
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from .. import einstellungen
from . import stand
from .app import App
from .pruefung import Pruefung, unterschiede
from .server import Server
from .umgebung import Umgebung


@dataclass
class Test:
    ordner: Path
    pruefung: Pruefung
    umgebung: Umgebung
    server: Server
    beginn: float = field(default_factory=time.monotonic)
    apps: dict[str, App] = field(default_factory=dict)
    aufnahmen: dict[str, list] = field(default_factory=dict)  # je Sammlung
    spark: object = None
    gemerkt: dict = field(default_factory=dict)

    def melde(self, text: str) -> None:
        minuten, sekunden = divmod(int(time.monotonic() - self.beginn), 60)
        print(f"[{minuten:2d}:{sekunden:02d}] {text}", flush=True)

    def neues_handy(self, sammlung: str, name: str, variablen: dict[str, str]) -> None:
        """Erzeugt einen Geräteschlüssel; die App dieser Sammlung nimmt ihn."""
        ausgabe = self.umgebung.uv("server", "kolophon-server", "schluessel-erzeugen", sammlung,
                                   "--name", name, env=variablen)
        schluessel = ausgabe.rsplit("(nur jetzt sichtbar): ", 1)[1].split()[0]
        self.apps[sammlung] = App(self.server.port, schluessel, sammlung)

    def nach_dem_anstoss(self, was: Callable[[], object]) -> list[dict]:
        """Ruft `was` auf und wartet die Läufe ab, die der Server daraufhin startet."""
        seit = self.server.anzahl_laeufe()
        was()
        return self.server.warte_auf_ruhe(seit)

    def laeufe_gut(self, kriterium: str, laeufe: list[dict], was: str) -> None:
        self.pruefung.ist(kriterium, laeufe and all(x["code"] == 0 for x in laeufe),
                          f"{was}: jeder Lauf endet mit 0, war {[x['code'] for x in laeufe]}")

    def verbinde_spark(self) -> None:
        from pyspark.sql import SparkSession

        token = einstellungen.TOKEN_VARIABLE
        os.environ[token] = self.umgebung.variablen()[token]
        self.spark = SparkSession.builder.remote(self.umgebung.e.spark_remote).create()

    def trenne_spark(self) -> None:
        if self.spark is not None:
            self.spark.stop()
            self.spark = None

    def bilder(self, sammlung: str) -> Path:
        return self.umgebung.e.bilder / sammlung.replace("-", "_")

    def bestand(self, sammlung: str) -> dict:
        """Was gespeichert ist: Tabellen, Datenbank und Dateien."""
        return {
            "tabellen": stand.tabellen(self.spark, self.umgebung.e.katalog, sammlung),
            "datenbank": stand.datenbank(self.umgebung.variablen(), sammlung),
            "dateien": stand.dateien(self.bilder(sammlung)),
        }

    def abbild(self, sammlung: str) -> dict:
        """Dazu, was der Server darüber antwortet."""
        aufnahmen = self.aufnahmen[sammlung]
        return self.bestand(sammlung) | {"antworten": stand.antworten(
            self.apps[sammlung], aufnahmen, [s for a in aufnahmen for s in a.summen])}

    def gleich(self, kriterium: str, vorher: dict, nachher: dict, was: str) -> None:
        for teil, werte in nachher.items():
            anders = unterschiede(vorher[teil], werte)
            self.pruefung.ist(kriterium, not anders, f"{was}: {teil} gleich, anders: {anders}")
