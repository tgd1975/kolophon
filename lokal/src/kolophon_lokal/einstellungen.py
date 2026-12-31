"""Ordner, Ports und Namen je Umgebung. Alles Weitere leitet sich daraus ab."""
import os
import re
import shlex
import subprocess
from dataclasses import dataclass
from pathlib import Path

from . import geheim

UMGEBUNGEN = ("test", "echt")
HOST = "127.0.0.1"
TOKEN_VARIABLE = "SPARK_CONNECT_AUTHENTICATE_TOKEN"
# Docker trennt Einbindungen mit ":", Spark Pakete mit "," und die Java-Optionen mit Leerraum.
_VERBOTEN_IN_PFADEN = re.compile(r"""[:,"'\s]""")

# Vorgaben je Umgebung. Änderbar mit KOLOPHON_<UMGEBUNG>_SPARK_PORT, …_UC_PORT, …_PG_PORT.
_VORGABEN = {
    "test": {"SPARK_PORT": 15102, "UC_PORT": 18180, "PG_PORT": 15532, "katalog": "kolophon_test"},
    "echt": {"SPARK_PORT": 15002, "UC_PORT": 18080, "PG_PORT": 15432, "katalog": "kolophon"},
}


class EinstellungsFehler(Exception):
    pass


@dataclass(frozen=True)
class Einstellungen:
    umgebung: str
    wurzel: Path
    cache: Path
    konfig: Path
    spark_port: int
    uc_port: int
    pg_port: int
    katalog: str
    eigene_listen: Path | None = None  # aus KOLOPHON_BESONDERE; sonst die Datei im Datenordner

    @property
    def datenordner(self):
        return self.wurzel / self.umgebung

    @property
    def bilder(self):
        """Entspricht dem Volume in Databricks."""
        return self.datenordner / "bilder"

    @property
    def tabellen(self):
        return self.datenordner / "tabellen"

    @property
    def uc_ordner(self):
        return self.datenordner / "unitycatalog"

    @property
    def pg_ordner(self):
        return self.datenordner / "postgres"

    @property
    def laufzeit(self):
        return self.datenordner / "laufzeit"

    @property
    def spark_pidfile(self):
        return self.laufzeit / "spark.json"

    @property
    def warehouse(self):
        """Ablage des eingebauten Katalogs von Spark; die Tabellen der Pipeline liegen in Unity Catalog."""
        return self.datenordner / "warehouse"

    @property
    def spark_tokendatei(self):
        return self.konfig / f"spark-{self.umgebung}.token"

    @property
    def logs(self):
        return self.cache / "logs" / self.umgebung

    @property
    def tmp(self):
        return self.cache / "tmp" / self.umgebung

    @property
    def pg_passwortdatei(self):
        return self.konfig / f"postgres-{self.umgebung}.passwort"

    @property
    def pgpassdatei(self):
        return self.konfig / f"postgres-{self.umgebung}.pgpass"

    @property
    def pg_benutzer(self):
        return "kolophon"

    @property
    def pg_datenbank(self):
        return self.katalog

    @property
    def spark_remote(self):
        # "localhost", nicht 127.0.0.1: Nur so schickt der Client das Token ohne TLS.
        return f"sc://localhost:{self.spark_port}"

    @property
    def uc_url(self):
        return f"http://{HOST}:{self.uc_port}"

    def container(self, dienst):
        return f"kolophon-{self.umgebung}-{dienst}"

    @property
    def netz(self):
        return self.container("netz")

    def verbindung(self):
        """Umgebungsvariablen für Pipeline und Server ohne Geheimnisse.

        Das Passwort steht nur in PGPASSFILE, das Token von Spark kommt in `env_zeilen` und
        `umgebungsvariablen` dazu.
        """
        # Besondere Bücher: auch aus einem Worktree die Datei des Haupt-Ordners. Was genannt ist,
        # geht vor; fehlt es, bricht die Pipeline ab.
        listen = self.eigene_listen
        if listen is None and (self.wurzel / "besondere.toml").is_file():
            listen = self.wurzel / "besondere.toml"
        return ({} if listen is None else {"KOLOPHON_BESONDERE": str(listen)}) | {
            "SPARK_REMOTE": self.spark_remote,
            "KOLOPHON_KATALOG": self.katalog,
            "KOLOPHON_BILDER": str(self.bilder),
            "KOLOPHON_UC_URL": self.uc_url,
            "PGHOST": HOST,
            "PGPORT": str(self.pg_port),
            "PGUSER": self.pg_benutzer,
            "PGDATABASE": self.pg_datenbank,
            "PGPASSFILE": str(self.pgpassdatei),
        }

    def env_zeilen(self):
        """Für die Shell. Die Zeilen verweisen auf die Datei des Tokens, sie enthalten es nicht."""
        zeilen = [f"export {name}={shlex.quote(wert)}\n" for name, wert in self.verbindung().items()]
        zeilen.append(f'export {TOKEN_VARIABLE}="$(cat {shlex.quote(str(self.spark_tokendatei))})"\n')
        return "".join(zeilen)

    def umgebungsvariablen(self):
        """Alles für os.environ, samt Token. Nicht ausgeben und nicht in Dateien schreiben."""
        return {**self.verbindung(), TOKEN_VARIABLE: geheim.stelle_bereit(self.spark_tokendatei)}


def haupt_ordner(start):
    """Ordner des Haupt-Arbeitsverzeichnisses, auch wenn `start` in einem Worktree liegt."""
    lauf = subprocess.run(
        ["git", "-C", str(start), "rev-parse", "--path-format=absolute", "--git-common-dir"],
        capture_output=True, text=True,
    )
    if lauf.returncode != 0:
        raise EinstellungsFehler(f"{start} gehört zu keinem Git-Repository. Datenordner mit KOLOPHON_DATA angeben.")
    return Path(lauf.stdout.strip()).parent


def lade(umgebung="test", umgebungsvariablen=None, *, wurzel=None):
    env = os.environ if umgebungsvariablen is None else umgebungsvariablen
    if umgebung not in UMGEBUNGEN:
        raise ValueError(f"Unbekannte Umgebung {umgebung!r}, möglich sind {' und '.join(UMGEBUNGEN)}")
    vorgabe = _VORGABEN[umgebung]

    def ordner(name, sonst):
        return Path(env[name]).expanduser().resolve() if env.get(name) else sonst()

    def port(name):
        return int(env.get(f"KOLOPHON_{umgebung.upper()}_{name}") or vorgabe[name])

    if wurzel is None:
        wurzel = ordner("KOLOPHON_DATA", lambda: haupt_ordner(Path(__file__).parent) / "data")
    pfade = {
        "wurzel": Path(wurzel).resolve(),
        "cache": ordner("KOLOPHON_CACHE", lambda: Path.home() / ".cache" / "kolophon"),
        "konfig": ordner("KOLOPHON_CONFIG", lambda: Path.home() / ".config" / "kolophon"),
    }
    for pfad in pfade.values():
        if _VERBOTEN_IN_PFADEN.search(str(pfad)):
            raise EinstellungsFehler(f"Der Pfad {str(pfad)!r} enthält Zeichen, die Docker oder Java falsch lesen "
                                     "(Leerraum, Doppelpunkt, Beistrich, Anführungszeichen). Anderen Ordner wählen.")
    return Einstellungen(
        umgebung=umgebung,
        **pfade,
        spark_port=port("SPARK_PORT"),
        uc_port=port("UC_PORT"),
        pg_port=port("PG_PORT"),
        katalog=vorgabe["katalog"],
        eigene_listen=ordner("KOLOPHON_BESONDERE", lambda: None),
    )
