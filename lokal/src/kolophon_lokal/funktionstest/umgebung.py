"""Die Testumgebung des Funktionstests: eigener Datenordner, eigene Passwörter, nie `echt`."""
import os
import socket
import subprocess
from pathlib import Path

from .. import einstellungen
from . import sperre

REPOSITORY = Path(__file__).resolve().parents[4]
_HAKEN = Path(__file__).resolve().parent / "haken"
# Nichts davon erbt ein Kindprozess vom Aufrufer: Sonst zeigte er womöglich auf den echten Bestand
_FREMD = ("KOLOPHON_", "SPARK_", "PG", "MISTRAL_", "PYTHONPATH", "VIRTUAL_ENV")


class Umgebung:
    def __init__(self, arbeitsordner: Path, name: str):
        self.arbeitsordner = arbeitsordner
        self.basis = {n: w for n, w in os.environ.items() if not n.startswith(_FREMD)}
        self.basis["KOLOPHON_CONFIG"] = str(arbeitsordner / "konfig")
        self.e = einstellungen.lade("test", self.basis, wurzel=arbeitsordner / name)

    def variablen(self) -> dict[str, str]:
        """Für Server, Pipeline und Sicherung, samt Token. Nie ausgeben."""
        return {**self.basis, **self.e.umgebungsvariablen()}

    def variablen_des_servers(self) -> dict[str, str]:
        """Dazu der Haken: Die Pipeline, die der Server startet, erbt ihn."""
        return self.variablen() | {sperre.VARIABLE: str(self.arbeitsordner), "PYTHONPATH": str(_HAKEN)}

    def belegte_ports(self) -> list[int]:
        belegt = []
        for port in (self.e.spark_port, self.e.uc_port, self.e.pg_port):
            with socket.socket() as s:
                s.settimeout(1)
                if s.connect_ex(("127.0.0.1", port)) == 0:
                    belegt.append(port)
        return belegt

    def uv(self, projekt: str, *befehl: str, env: dict | None = None,
           eingabe: str | None = None) -> str:
        """Ein Befehl eines Projekts; die Ausgabe steht im Ergebnis und in `befehle.log`."""
        ergebnis = subprocess.run(
            ["uv", "run", "--project", str(REPOSITORY / projekt), "--frozen", *befehl],
            env=env or self.variablen(), cwd=REPOSITORY, input=eingabe,
            text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=1800)
        with (self.arbeitsordner / "befehle.log").open("a", encoding="utf-8") as datei:
            datei.write(f"$ {projekt}: {' '.join(befehl)}\n{ergebnis.stdout}\n")
        if ergebnis.returncode != 0:
            raise RuntimeError(f"{' '.join(befehl[:2])} endete mit {ergebnis.returncode}:\n"
                               f"{ergebnis.stdout[-3000:]}")
        return ergebnis.stdout

    def lokal(self, was: str) -> None:
        self.uv("lokal", "kolophon-lokal", was, "--umgebung", "test", "--wurzel", str(self.e.wurzel),
                env=self.basis)
