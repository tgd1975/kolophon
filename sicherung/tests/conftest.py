import hashlib
import json
import uuid
from dataclasses import dataclass
from pathlib import Path
import shutil
import subprocess
import tempfile

import pytest

import erfunden
from attrappen import Datenbank, Tabellen
from kolophon_sicherung import sichern
from kolophon_sicherung.orte import Orte

PASSWORT = "nur für den Test: richtig 7"
MARKE = "Unverschlüsselt-darf-das-nirgends-stehen"


@pytest.fixture(autouse=True)
def keine_eigenen_listen(monkeypatch):
    """Kein Test liest die eigenen Listen des Besitzers."""
    monkeypatch.delenv("KOLOPHON_BESONDERE", raising=False)


@pytest.fixture(autouse=True)
def eigenes_gnupghome(monkeypatch):
    """GnuPG nie im Ordner des Benutzers; kurzer Pfad, weil Sockets darin liegen."""
    ordner = tempfile.mkdtemp(prefix="kg-")
    monkeypatch.setenv("GNUPGHOME", ordner)
    yield Path(ordner)
    for was in ("--kill", "all"), ("--remove-socketdir",):
        subprocess.run(["gpgconf", "--homedir", ordner, *was], capture_output=True)
    shutil.rmtree(ordner, ignore_errors=True)


def kennung(name) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_OID, str(name)))


def schreibe(pfad: Path, inhalt: bytes | str) -> None:
    pfad.parent.mkdir(parents=True, exist_ok=True)
    pfad.write_bytes(inhalt.encode() if isinstance(inhalt, str) else inhalt)


@dataclass
class Umgebung:
    orte: Orte
    tabellen: Tabellen
    datenbank: Datenbank
    ziel: Path  # für Sicherungen

    def sichere(self, sammlung="probe-a", passwort=PASSWORT, melde=lambda text: None) -> Path:
        return sichern.sichere(sammlung, self.orte, self.tabellen, self.datenbank, self.ziel, passwort,
                               melde)

    def dateien(self) -> dict[str, bytes]:
        """Alle sichtbaren Dateien der Umgebung."""
        wurzel = self.orte.bilder.parents[1]
        return {
            p.relative_to(wurzel).as_posix(): p.read_bytes()
            for p in wurzel.rglob("*") if p.is_file() and not p.name.startswith(".")
        }


def leer(ordner: Path, **datenbank) -> Umgebung:
    orte = Orte(ordner / "data" / "test" / "bilder", ordner / "data" / "besondere.toml")
    orte.bilder.mkdir(parents=True)
    ziel = ordner / "datentraeger"
    ziel.mkdir()
    return Umgebung(orte, Tabellen(), Datenbank(**datenbank), ziel)


def fuelle(u: Umgebung, sammlung="probe-a", tabellen=("fotos", "exemplare", "aenderungen", "verkauf")):
    """Eine erfundene Sammlung in allen Teilen."""
    ordner = u.orte.sammlung(sammlung)
    bild = f"{MARKE} {sammlung} Bild".encode()
    sha = hashlib.sha256(bild).hexdigest()
    aufnahme, ereignis = kennung(f"{sammlung}-a"), kennung(f"{sammlung}-e")
    schreibe(ordner / "bilder" / f"{sha}.jpg", bild)
    schreibe(ordner / "bilder" / "klein" / f"{sha}.jpg", b"klein")
    schreibe(ordner / "eingang" / f"{aufnahme}.json", "{}")
    schreibe(ordner / "ereignisse" / f"{ereignis}.json", "{}")
    schreibe(ordner / "abgelegt" / "kaputt.json", "{")
    schreibe(ordner / "stand.json", json.dumps({
        "datenbestand": kennung(sammlung), "stand": "2026-11-03T12:00:00Z",
        "letzte_aenderung": 7, "letzte_rueckmeldung": 3}))
    schreibe(ordner / ".lauf.lock", "")
    schreibe(u.orte.pilot(sammlung) / "vorlage" / "K01.B1.csv", f"{MARKE};richtig\n")
    d = u.datenbank
    d.angewendet = list(d.angewendet) or ["0001_anfang.sql"]
    d.zeilen["sammlungen"].append({"kennung": sammlung, "name": "Probe", "zweck": "aufloesen"})
    d.zeilen["aufnahmen"].append({"sammlung": sammlung, "aufnahme": aufnahme, "inhalt": "{}",
                                  "abschluss": "{}", "fertig": True})
    d.zeilen["bilder"].append({"sammlung": sammlung, "bild": kennung(f"{sammlung}-b"),
                               "aufnahme": aufnahme, "sha256": sha, "endung": "jpg"})
    d.zeilen["ereignisse"].append({"sammlung": sammlung, "kennung": ereignis, "art": "vorgemerkt",
                                   "inhalt": "{}", "empfangen": "2026-11-03T12:00:00Z"})
    u.tabellen.schemas[sammlung.replace("-", "_")] = {name: erfunden.zeilen(name) for name in tabellen}
    return u


@pytest.fixture
def quelle(tmp_path):
    u = leer(tmp_path / "quelle")
    schreibe(u.orte.besondere, f"# {MARKE}\n")
    return fuelle(u)


@pytest.fixture
def neu(tmp_path):
    return leer(tmp_path / "neu")
