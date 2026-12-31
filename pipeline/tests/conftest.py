import shutil
import socket

import pytest

from hilfen import Welt, baue_kasten


@pytest.fixture(scope="session")
def kasten_vorlage(tmp_path_factory):
    """Der künstliche Testkasten, einmal je Testlauf gezeichnet."""
    return baue_kasten(tmp_path_factory.mktemp("kasten"))


@pytest.fixture(scope="session")
def kleiner_kasten(tmp_path_factory):
    """Ein Boden mit zwei Fotos, für Fälle, die viele Läufe brauchen."""
    return baue_kasten(tmp_path_factory.mktemp("klein"), 3, boeden=1, bilder_je_boden=2)


@pytest.fixture
def welt(tmp_path, kleiner_kasten):
    w = Welt(tmp_path / "ablage", kleiner_kasten)
    yield w
    shutil.rmtree(tmp_path / "ablage", ignore_errors=True)


@pytest.fixture(autouse=True, scope="session")
def keine_eigenen_listen(tmp_path_factory):
    """Kein Test liest data/: Die eigenen Listen sind für alle eine leere Datei im Temporären."""
    datei = tmp_path_factory.mktemp("eigene") / "besondere.toml"
    datei.write_text("", encoding="utf-8")
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("KOLOPHON_BESONDERE", str(datei))
        yield datei


@pytest.fixture(autouse=True)
def kein_netz(request, monkeypatch):
    """Ohne die Marke `dienste` baut kein Test eine Verbindung auf."""
    if request.node.get_closest_marker("dienste"):
        return

    def zu(*args, **kwargs):
        raise AssertionError("Dieser Test greift aufs Netz zu")

    monkeypatch.setattr(socket.socket, "connect", zu)
    monkeypatch.setattr(socket.socket, "connect_ex", zu)
    # Auch keine Namensauflösung: Sie ginge schon vor jeder Verbindung ins Netz
    monkeypatch.setattr(socket, "getaddrinfo", zu)
