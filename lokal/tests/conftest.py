import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from kolophon_lokal import (artefakte, dienste, docker, einstellungen, postgres, prozess, spark, unity_catalog,
                            voraussetzungen)

pytest_plugins = ["kolophon_lokal.pytest_fixtures"]

REPO = Path(__file__).resolve().parents[2]


@pytest.fixture
def e(tmp_path):
    """Einstellungen der Testumgebung mit eigenen Ordnern, ohne Dienste."""
    env = {
        "KOLOPHON_DATA": str(tmp_path / "daten"),
        "KOLOPHON_CACHE": str(tmp_path / "cache"),
        "KOLOPHON_CONFIG": str(tmp_path / "konfig"),
    }
    return einstellungen.lade("test", env)


class FalscherDocker:
    """Ersetzt das Programm docker: führt Container und Netze nur im Kopf."""

    def __init__(self, container=None, netze=None, kaputt=None):
        self.befehle = []
        self.umgebungen = []
        self.container = dict(container or {})  # Name -> Ausgabe von inspect
        self.netze = dict(netze or {})  # Name -> Kennzeichen
        self.kaputt = kaputt  # Meldung, wenn Docker gar nicht antwortet
        self.scheitert = set()  # erste Wörter von Befehlen, die fehlschlagen
        self._nummer = 0

    def __call__(self, argumente, env=None):
        a = list(argumente)
        self.befehle.append(a)
        self.umgebungen.append(env)

        def ok(ausgabe=""):
            return subprocess.CompletedProcess(a, 0, ausgabe, "")

        def nein(meldung):
            return subprocess.CompletedProcess(a, 1, "", meldung)

        if self.kaputt:
            return nein(self.kaputt)
        if a[0] in self.scheitert:
            return nein(f"{a[0]}: Netz nicht erreichbar")
        if a[:2] == ["container", "inspect"]:
            return ok(self.container[a[-1]]) if a[-1] in self.container else nein(
                f"Error response from daemon: No such container: {a[-1]}")
        if a[:2] == ["network", "inspect"]:
            return ok(json.dumps([{"Labels": self.netze[a[-1]]}])) if a[-1] in self.netze else nein(
                f"Error response from daemon: network {a[-1]} not found")
        if a[:2] == ["network", "create"]:
            self.netze[a[-1]] = dict(a[i + 1].split("=", 1) for i, t in enumerate(a) if t == "--label")
        elif a[:2] == ["network", "rm"]:
            self.netze.pop(a[-1])
        elif a[0] == "run":
            self._starte(a)
        elif a[0] == "stop":
            info = json.loads(self.container[a[-1]])
            info[0]["State"]["Running"] = False
            self.container[a[-1]] = json.dumps(info)
        elif a[0] == "rm":
            self.container.pop(a[-1])
        return ok()

    def _starte(self, a):
        def wert(schalter):
            return [a[i + 1] for i, t in enumerate(a) if t == schalter]

        host, port, innen = wert("-p")[0].split(":")
        self._nummer += 1
        image = next(t for t in a if "@sha256:" in t)
        self.container[wert("--name")[0]] = json.dumps([{
            "Id": str(self._nummer),
            "Config": {"Labels": dict(k.split("=", 1) for k in wert("--label")), "Image": image},
            "State": {"Running": True},
            "HostConfig": {"PortBindings": {f"{innen}/tcp": [{"HostIp": host, "HostPort": port}]}},
        }])

    def gestartet(self):
        return [b[b.index("--name") + 1] for b in self.befehle if b[0] == "run"]


@pytest.fixture
def falscher_docker():
    return FalscherDocker


@pytest.fixture
def attrappe(monkeypatch):
    """Alles, was start() außerhalb dieses Programms anfasst, ist ersetzt. Der Spark-Prozess ist ein Schläfer."""
    welt = SimpleNamespace(docker=FalscherDocker(), server=[])
    monkeypatch.setattr(docker, "ausfuehren", welt.docker)
    for name in ("pruefe_java", "pruefe_docker", "pruefe_platz", "pruefe_speicher", "pruefe_port"):
        monkeypatch.setattr(voraussetzungen, name, lambda *a, **k: None)
    monkeypatch.setattr(voraussetzungen, "finde_java", lambda: "/usr/bin/java")
    monkeypatch.setattr(artefakte, "beschaffe", lambda a, ziel, **k: [])
    monkeypatch.setattr(artefakte, "fehlen", lambda gruppe, cache: False)
    monkeypatch.setattr(unity_catalog, "antwortet", lambda e: True)
    monkeypatch.setattr(unity_catalog, "lege_katalog_an", lambda e: None)
    monkeypatch.setattr(postgres, "antwortet", lambda e: True)
    monkeypatch.setattr(dienste, "_port_offen", lambda port: True)
    monkeypatch.setattr(spark, "abfrage", lambda e: None)

    def starte(e, jars, java):
        server = subprocess.Popen(
            [sys.executable, "-c", "import time; time.sleep(60)", spark.kennung(e)], start_new_session=True)
        prozess.merke(e.spark_pidfile, server.pid, spark.kennung(e))
        welt.server.append(server)
        return server

    monkeypatch.setattr(spark, "starte", starte)
    yield welt
    for server in welt.server:
        server.kill()
        server.wait()
