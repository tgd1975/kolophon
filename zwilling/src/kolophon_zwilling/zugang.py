"""Der Weg zu den Tabellen und Bildern einer Sammlung. Nur lesend."""
import os
import re
import socket
from collections.abc import Collection
from pathlib import Path
from urllib.parse import urlsplit

from kolophon_core.lebenslauf import GEBRAUCHT
from kolophon_pipeline import einstellungen
from kolophon_pipeline.ablage import UNVOLLSTAENDIG, OrdnerAblage, schema_name
from kolophon_pipeline.tabellen import Tabellen

from .ordner import Abgelehnt

# So heißen Bilder laut contracts/. Anderes, etwa aus einer fremden Sicherung, wird nie geöffnet
_BILD = re.compile(r"bilder/(klein/)?[0-9a-f]{64}\.(jpg|png|webp)")

_UMGEBUNG = ('Zuerst die lokale Umgebung: kolophon-lokal start --umgebung echt, dann eval '
             '"$(uv run --project lokal kolophon-lokal status --umgebung echt --env)". '
             "Siehe zwilling/README.md.")


class Zugang:
    """Die lokale Umgebung, so wie `kolophon-lokal status --env` sie beschreibt."""

    def __init__(self, wurzel: Path | None = None):
        try:
            self._werte = einstellungen.lesen(wurzel=wurzel)
        except einstellungen.Fehlt as fehler:
            raise Abgelehnt(f"Umgebung unvollständig, {fehler}. {_UMGEBUNG}") from None
        self.wurzel = self._werte.bilder.resolve()
        self.config, self.prompts = self._werte.config, self._werte.prompts

    def speicher(self):
        from kolophon_pipeline.speicher_spark import SparkSpeicher
        from pyspark.sql import SparkSession

        adresse = urlsplit(os.environ.get("SPARK_REMOTE", ""))
        try:
            socket.create_connection((adresse.hostname, adresse.port or 15002), timeout=3).close()
        except OSError:
            raise Abgelehnt(f"Spark antwortet nicht. {_UMGEBUNG}") from None
        return SparkSpeicher(SparkSession.builder.getOrCreate(), self._werte.katalog)


def ist_bild(datei: str) -> bool:
    return _BILD.fullmatch(datei) is not None


def zeilen(speicher, sammlung: str, gebraucht: Collection[str] = GEBRAUCHT) -> dict[str, list[dict]]:
    """Jede Tabelle eines Lebenslaufs, gelesen nur die gebrauchten. Angelegt oder geändert wird nichts."""
    tabellen = Tabellen(speicher, schema_name(sammlung))
    return {name: tabellen.lesen(name) if name in gebraucht else [] for name in GEBRAUCHT}


def ablage(zugang, sammlung: str) -> OrdnerAblage:
    lager = OrdnerAblage(zugang.wurzel)
    if not lager.ordner(sammlung).is_dir():
        raise Abgelehnt("Diese Sammlung gibt es hier nicht.")
    if (lager.ordner(sammlung) / UNVOLLSTAENDIG).exists():
        raise Abgelehnt("Die Sammlung trägt noch die Marke einer Wiederherstellung (sicherung/README.md).")
    return lager
