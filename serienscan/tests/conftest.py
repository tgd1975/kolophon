import socket
import tomllib
from pathlib import Path

import cv2
import pytest

import nachgestellt

WURZEL = Path(__file__).resolve().parents[2]
cv2.setNumThreads(2)


@pytest.fixture(autouse=True)
def kein_netz(monkeypatch):
    """Kein Test baut eine Verbindung auf: Server und Kataloge sind nachgestellt."""

    def zu(*args, **kwargs):
        raise AssertionError("Dieser Test greift aufs Netz zu")

    monkeypatch.setattr(socket.socket, "connect", zu)
    monkeypatch.setattr(socket, "getaddrinfo", zu)


@pytest.fixture(scope="session")
def konfig():
    with (WURZEL / "config" / "serienscan.toml").open("rb") as datei:
        return tomllib.load(datei)


@pytest.fixture
def welt(tmp_path):
    """Verbunden, der Kasten K01 ist gewählt."""
    return nachgestellt.Welt(tmp_path / "daten", nachgestellt.kasten()).start()
