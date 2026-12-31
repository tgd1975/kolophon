"""Was .gitignore vom Repository fernhalten muss, falls ein Ordner darin landet."""
import subprocess

import pytest

from conftest import REPO


def _ausgeschlossen(pfad):
    return subprocess.run(
        ["git", "-c", "core.excludesFile=/dev/null", "check-ignore", "-q", "--no-index", pfad], cwd=REPO
    ).returncode == 0


@pytest.mark.parametrize("pfad", [
    "data", "x/laufzeit/verbindung.env", "x/spark-test.token", "x/postgres-test.pgpass", "x/postgres-test.passwort",
    "x/unitycatalog/etc/conf/token.txt",
])
def test_ausgeschlossen(pfad):
    assert _ausgeschlossen(pfad)


@pytest.mark.parametrize("pfad", [".env.example", "lokal/src/kolophon_lokal/geheim.py"])
def test_nicht_ausgeschlossen(pfad):
    assert not _ausgeschlossen(pfad)
