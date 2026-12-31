"""Ordner, Ports und Namen je Umgebung. Alles Weitere leitet sich daraus ab."""
import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

UMGEBUNGEN = ("test", "echt")
HOST = "127.0.0.1"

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
        return f"sc://{HOST}:{self.spark_port}"

    @property
    def uc_url(self):
        return f"http://{HOST}:{self.uc_port}"

    def container(self, dienst):
        return f"kolophon-{self.umgebung}-{dienst}"

    @property
    def netz(self):
        return self.container("netz")

    def verbindung(self):
        """Umgebungsvariablen für Pipeline und Server. Das Passwort steht nur in PGPASSFILE."""
        return {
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
    return Einstellungen(
        umgebung=umgebung,
        wurzel=Path(wurzel).resolve(),
        cache=ordner("KOLOPHON_CACHE", lambda: Path.home() / ".cache" / "kolophon"),
        konfig=ordner("KOLOPHON_CONFIG", lambda: Path.home() / ".config" / "kolophon"),
        spark_port=port("SPARK_PORT"),
        uc_port=port("UC_PORT"),
        pg_port=port("PG_PORT"),
        katalog=vorgabe["katalog"],
    )
