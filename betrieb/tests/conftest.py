"""Ohne systemd, Docker und uv: Beides wird nachgestellt, git ist echt."""
import os
import subprocess
from pathlib import Path

import pytest

from kolophon_betrieb import orte
from kolophon_betrieb.systemd import Systemd

# Nur das kommt aus der Shell in die Tests. Alles andere kann geheim sein, und pytest druckt bei einem Fehlschlag
# ganze Umgebungen mit
ERLAUBT = ("PATH", "HOME", "USER", "LANG", "LANGUAGE", "TERM", "TMPDIR", "XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS",
           "JAVA_HOME")


def erlaubte_umgebung():
    return {n: w for n, w in os.environ.items() if n in ERLAUBT or n.startswith(("LC_", "PYTEST_"))}


@pytest.fixture(autouse=True)
def ohne_die_umgebung_der_shell(monkeypatch):
    bleibt = erlaubte_umgebung()
    for name in [n for n in os.environ if n not in bleibt]:
        monkeypatch.delenv(name)

GIT = {"GIT_AUTHOR_NAME": "Test", "GIT_AUTHOR_EMAIL": "test@example.invalid",
       "GIT_COMMITTER_NAME": "Test", "GIT_COMMITTER_EMAIL": "test@example.invalid",
       "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1"}


def git(ordner, *args):
    return subprocess.run(["git", "-C", str(ordner), *args], check=True, capture_output=True, text=True,
                          env=erlaubte_umgebung() | GIT).stdout.strip()


class Quelle:
    """Ein Ursprung mit main und ein Arbeitsordner davon, wie Haupt-Ordner und GitHub."""

    def __init__(self, wo: Path):
        self.ursprung = wo / "ursprung"
        self.haupt = wo / "haupt"
        self.ursprung.mkdir()
        git(self.ursprung, "init", "-q", "-b", "main")
        self.commit = self.neu("erster Stand", {
            ".gitignore": "/data\n.venv/\n",
            "config/server.toml": 'beenden_sekunden = 30\n[pipeline]\nbefehl = ["uv", "run", "--project", '
                                  '"pipeline", "kolophon-pipeline", "lauf", "--sammlung", "{sammlung}"]\n'
                                  'nachfrist_sekunden = 30\n',
            "config/ki.toml": 'schluessel_variable = "MISTRAL_API_KEY"\n',
            "betrieb/pyproject.toml": "[project]\n",
            "marke.txt": "eins\n",
        })
        subprocess.run(["git", "clone", "-q", str(self.ursprung), str(self.haupt)], check=True,
                       env=erlaubte_umgebung() | GIT)

    def neu(self, betreff, dateien):
        for name, inhalt in dateien.items():
            datei = self.ursprung / name
            datei.parent.mkdir(parents=True, exist_ok=True)
            datei.write_text(inhalt)
        git(self.ursprung, "add", "-A")
        git(self.ursprung, "commit", "-q", "-m", betreff)
        return git(self.ursprung, "rev-parse", "HEAD")


class NachgestelltesUv:
    """Merkt sich die Aufrufe und legt an, was `uv sync` anlegen würde."""

    def __init__(self):
        self.aufrufe = []
        self.scheitert = False

    def __call__(self, argumente):
        self.aufrufe.append(argumente)
        if self.scheitert:
            return 1, "kein Netz"
        projekt = Path(argumente[argumente.index("--project") + 1])
        (projekt / ".venv" / "bin").mkdir(parents=True, exist_ok=True)
        return 0, ""


class NachgestelltesSystemctl:
    """So viel von `systemctl --user`, wie der Betrieb braucht."""

    def __init__(self, ordner: Path):
        self.ordner = ordner
        self.aktiv = set()
        self.eingeschaltet = set()
        self.aufrufe = []
        self.werte = {}
        self.scheitert = set()

    def __call__(self, argumente):
        assert argumente[:2] == ["systemctl", "--user"], argumente
        befehl, *rest = argumente[2:]
        namen = [r for r in rest if not r.startswith("-")]
        self.aufrufe.append((befehl, *rest))
        aus = ""
        if befehl in self.scheitert:
            return subprocess.CompletedProcess(argumente, 1, "", "geht nicht")
        if befehl == "start":
            self.aktiv.update(namen)
        elif befehl == "stop":
            self.aktiv.difference_update(namen)
        elif befehl == "enable":
            self.eingeschaltet.update(namen)
        elif befehl == "disable":
            self.eingeschaltet.difference_update(namen)
            if "--now" in rest:
                self.aktiv.difference_update(namen)
        elif befehl == "show":
            name = namen[-1]
            werte = {"ActiveState": "active" if name in self.aktiv else "inactive", "SubState": "",
                     "MainPID": "0", "NRestarts": "0", "ActiveEnterTimestampMonotonic": "0"}
            werte.update(self.werte.get(name, {}))
            aus = "".join(f"{k}={v}\n" for k, v in werte.items())
        return subprocess.CompletedProcess(argumente, 0, aus, "")

    def befehle(self):
        return [a[0] for a in self.aufrufe if a[0] != "show"]


@pytest.fixture
def quelle(tmp_path):
    return Quelle(tmp_path)


@pytest.fixture
def uv():
    return NachgestelltesUv()


@pytest.fixture
def systemctl(tmp_path):
    return NachgestelltesSystemctl(tmp_path / "units")


@pytest.fixture
def systemd(systemctl):
    return Systemd(systemctl, ordner=systemctl.ordner)


@pytest.fixture
def inst(tmp_path, quelle):
    return orte.Installation(
        ziel=tmp_path / "betrieb", name="kolophon-probe", umgebung="test", wurzel=quelle.haupt / "data",
        repo=quelle.haupt, port=18765,
        variablen={"KOLOPHON_CONFIG": str(tmp_path / "konfig"), "KOLOPHON_CACHE": str(tmp_path / "cache")},
    )
