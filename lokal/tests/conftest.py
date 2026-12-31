import subprocess
from pathlib import Path

import pytest

from kolophon_lokal import einstellungen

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
    """Ersetzt den Aufruf von docker: merkt sich Befehle und antwortet aus einer Tabelle."""

    def __init__(self, container=None):
        self.befehle = []
        self.container = dict(container or {})

    def __call__(self, argumente, env=None):
        self.befehle.append(list(argumente))
        if argumente[:2] == ["container", "inspect"]:
            name = argumente[-1]
            if name in self.container:
                return subprocess.CompletedProcess(argumente, 0, self.container[name], "")
            return subprocess.CompletedProcess(argumente, 1, "", "No such container")
        return subprocess.CompletedProcess(argumente, 0, "", "")


@pytest.fixture
def falscher_docker():
    return FalscherDocker
