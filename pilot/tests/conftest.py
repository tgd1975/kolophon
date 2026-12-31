import io
import json
import shutil
import socket
from pathlib import Path

import pytest
from kolophon_lokal.regalbilder import erzeuge_kasten
from PIL import Image

import nachgestellt
from hilfen import Speicher
from kolophon_pilot import cli
from kolophon_pipeline import konfiguration, lauf
from kolophon_pipeline.ablage import OrdnerAblage

WURZEL = Path(__file__).resolve().parents[2]
SAMMLUNG = "pilot"


@pytest.fixture(autouse=True)
def kein_netz(request, monkeypatch):
    """Ohne die Marke `dienste` baut kein Test eine Verbindung auf."""
    if request.node.get_closest_marker("dienste"):
        return

    def zu(*args, **kwargs):
        raise AssertionError("Dieser Test greift aufs Netz zu")

    monkeypatch.setattr(socket.socket, "connect", zu)
    monkeypatch.setattr(socket.socket, "connect_ex", zu)
    monkeypatch.setattr(socket, "getaddrinfo", zu)


def jpeg(farbe=(200, 100, 50), maße=(40, 60), **angaben) -> bytes:
    puffer = io.BytesIO()
    Image.new("RGB", maße, farbe).save(puffer, "JPEG", **angaben)
    return puffer.getvalue()


def lege(ordner: Path, pfad: str, inhalt: bytes) -> Path:
    ziel = ordner / pfad
    ziel.parent.mkdir(parents=True, exist_ok=True)
    ziel.write_bytes(inhalt)
    return ziel


@pytest.fixture(scope="session")
def testkasten(tmp_path_factory):
    """Der künstliche Testkasten als Fotoordner: ein Kasten mit zwei Böden."""
    roh = tmp_path_factory.mktemp("roh")
    erzeuge_kasten(7).speichere(roh)
    bilder = nachgestellt.lade(roh)
    ordner = tmp_path_factory.mktemp("fotos")
    for b in bilder:
        lege(ordner, f"K01/B{b['boden']}/{b['name']}.jpg", b["inhalt"])
    return ordner, bilder


class Welt:
    """Anschluss für die Tests: Tabellen im Speicher, nachgestelltes Modell und Kataloge."""

    def __init__(self, ordner: Path, kasten: list[dict]):
        self.wurzel = ordner / "bilder"
        self.speicher = Speicher()
        self.kasten = kasten
        self.konfig = konfiguration.laden(WURZEL / "config", WURZEL / "prompts")
        self.ablage = OrdnerAblage(self.wurzel)
        self.kataloge = nachgestellt.Kataloge(kasten)
        self.aufrufe: list = []
        self.laeufe = 0
        self.fragen: list[str] = []
        # Ersetzt die Antwort des Modells, wenn sie etwas anderes als None liefert; darf auch werfen
        self.stoerung = None

    def bereit(self):
        return None

    def tabellen(self):
        return self.speicher

    def modell(self, sammlung):
        """Kennt die gespeicherten Bilder: Beim Einlesen werden sie neu geschrieben."""
        gespeichert = []
        for name in self.ablage.dateien(sammlung, "eingang"):
            datei = json.loads(self.ablage.lesen(sammlung, f"eingang/{name}"))
            gespeichert += [self.ablage.lesen(sammlung, b["datei"]) for b in datei["bilder"]]
        kasten = [{**b, "inhalt": inhalt} for b, inhalt in zip(self.kasten, gespeichert, strict=True)]
        modell = nachgestellt.Modell(kasten, self.konfig)
        modell.aufrufe = self.aufrufe
        echt = modell.frage

        def frage(anfrage):
            anders = self.stoerung and self.stoerung(anfrage)
            return anders or echt(anfrage)

        modell.frage = frage
        return modell

    def lauf(self, sammlung):
        self.laeufe += 1
        k = lauf.kontext(sammlung, speicher=self.speicher, ablage=self.ablage, konfig=self.konfig,
                         modell=self.modell(sammlung), abruf=self.kataloge, schlaf=lambda s: None)
        lauf.lauf(k)
        return 0

    def befehl(self, *argumente, antwort="ja") -> int:
        def eingabe(frage=""):
            self.fragen.append(frage)
            if antwort is None:
                raise EOFError
            return antwort

        return cli.main([str(a) for a in argumente], anschluss=self, eingabe=eingabe)

    def zeilen(self, tabelle):
        return self.speicher.lesen(SAMMLUNG, tabelle)

    def dateien(self) -> dict:
        return {str(p.relative_to(self.wurzel.parent)): p.read_bytes()
                for p in self.wurzel.parent.rglob("*") if p.is_file()}

    @property
    def pilot(self) -> Path:
        return self.wurzel.parent / "pilot" / SAMMLUNG


@pytest.fixture
def regeln(tmp_path, monkeypatch):
    """Eine Kopie von config/, in der ein Test Werte ändert: regeln("ki.toml", "alt", "neu")."""
    ziel = tmp_path / "regeln"
    shutil.copytree(WURZEL / "config", ziel)
    monkeypatch.setenv("KOLOPHON_REGELN", str(ziel))

    def aendere(datei, alt, neu):
        text = (ziel / datei).read_text(encoding="utf-8")
        assert alt in text, alt
        (ziel / datei).write_text(text.replace(alt, neu), encoding="utf-8")

    return aendere


@pytest.fixture
def welt(tmp_path, testkasten):
    w = Welt(tmp_path / "data", testkasten[1])
    yield w
    shutil.rmtree(tmp_path / "data", ignore_errors=True)
