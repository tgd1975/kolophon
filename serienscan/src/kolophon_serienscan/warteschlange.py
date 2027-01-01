"""Was gescannt ist, steht sofort auf der Platte: je Eintrag eine Datei unter data/serienscan/.

`offen/` wartet auf den Menschen oder den Server. Was der Server angenommen hat oder kennt, liegt
in `gesendet/`, bis die Pipeline danach gelaufen ist (abgleich.py): Ein neuer Start wüsste sonst
nichts davon. Endgültig Abgelehntes liegt in `abgelehnt/`. Hefte ohne ISBN liegen in `hefte/`,
bis ein Mensch sie abhakt; sie werden nie gesendet.
"""
import fcntl
import json
import os
import threading
import uuid
from pathlib import Path
from typing import IO

_ORDNER = ("offen", "gesendet", "abgelehnt", "hefte")


class Belegt(Exception):
    pass


def sperre(ordner: Path) -> IO:
    """Solange das Ergebnis offen ist, gehört der Ordner diesem Programm.

    Eine Dateisperre des Systems: Sie endet mit dem Programm, auch nach einem Absturz.
    """
    ordner.mkdir(parents=True, exist_ok=True)
    ordner.chmod(0o700)
    datei = os.fdopen(os.open(ordner / "sperre", os.O_WRONLY | os.O_CREAT, 0o600), "w")
    try:
        fcntl.flock(datei, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        datei.close()
        raise Belegt(f"Der Serien-Scan läuft schon mit dem Datenordner {ordner}.") from None
    return datei


def _schreibe(ziel: Path, inhalt: str) -> None:
    """Ganz oder gar nicht, auch bei einem Stromausfall."""
    neu = ziel.with_name(ziel.name + ".neu")
    with open(os.open(neu, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as datei:
        datei.write(inhalt)
        datei.flush()
        os.fsync(datei.fileno())
    os.replace(neu, ziel)
    _sichere_ordner(ziel.parent)


def _sichere_ordner(ordner: Path) -> None:
    griff = os.open(ordner, os.O_RDONLY)
    try:
        os.fsync(griff)
    finally:
        os.close(griff)


class Warteschlange:
    def __init__(self, ordner: Path):
        self._ordner = ordner
        ordner.mkdir(parents=True, exist_ok=True)
        ordner.chmod(0o700)
        for name in _ORDNER:
            (ordner / name).mkdir(mode=0o700, exist_ok=True)
        self._sperre = threading.RLock()
        self._inhalt = {name: self._lies(ordner / name) for name in _ORDNER}

    @staticmethod
    def _lies(ordner: Path) -> dict[str, dict]:
        """Was sich nicht lesen lässt, bleibt liegen und zählt nicht."""
        eintraege = {}
        for datei in ordner.glob("*.json"):
            try:
                eintrag = json.loads(datei.read_text(encoding="utf-8"))
                eintraege[eintrag["kennung"]] = eintrag
            except (OSError, ValueError, KeyError, TypeError):
                print(f"Nicht lesbar, bleibt liegen: {datei}", flush=True)
        return eintraege

    def _datei(self, ordner: str, kennung: str) -> Path:
        return self._ordner / ordner / f"{uuid.UUID(kennung)}.json"

    def _liste(self, ordner: str) -> list[dict]:
        with self._sperre:
            eintraege = self._inhalt[ordner].values()
            return [dict(e) for e in sorted(eintraege, key=lambda e: (e.get("angelegt", ""), e["kennung"]))]

    def offen(self) -> list[dict]:
        return self._liste("offen")

    def gesendet(self) -> list[dict]:
        return self._liste("gesendet")

    def abgelehnt(self) -> list[dict]:
        return self._liste("abgelehnt")

    def hefte(self) -> list[dict]:
        return self._liste("hefte")

    def lege(self, eintrag: dict, ordner: str = "offen") -> None:
        with self._sperre:
            kennung = eintrag["kennung"]
            _schreibe(self._datei(ordner, kennung), json.dumps(eintrag, ensure_ascii=False, indent=1))
            self._inhalt[ordner][kennung] = dict(eintrag)

    def erledigt(self, kennung: str, abgelehnt: bool = False) -> None:
        ziel = "abgelehnt" if abgelehnt else "gesendet"
        with self._sperre:
            os.replace(self._datei("offen", kennung), self._datei(ziel, kennung))
            _sichere_ordner(self._ordner / ziel)
            self._inhalt[ziel][kennung] = self._inhalt["offen"].pop(kennung)

    def entferne(self, kennung: str, ordner: str = "offen") -> None:
        """Nur, was der Mensch verwirft oder abhakt; ein Heft auch, wenn es doch eine ISBN hat."""
        with self._sperre:
            self._datei(ordner, kennung).unlink(missing_ok=True)
            self._inhalt[ordner].pop(kennung, None)

    def vergiss(self, kennung: str) -> None:
        """Gesendetes, das im Bestand des Servers angekommen ist."""
        with self._sperre:
            self._datei("gesendet", kennung).unlink(missing_ok=True)
            self._inhalt["gesendet"].pop(kennung, None)

    def geraet(self) -> str:
        """Kennung dieses Rechners. Der Server bindet den Geräteschlüssel an sie."""
        datei = self._ordner / "geraet"
        if not datei.exists():
            _schreibe(datei, str(uuid.uuid4()))
        return str(uuid.UUID(datei.read_text(encoding="utf-8").strip()))

    def _einstellungen(self) -> dict:
        try:
            return json.loads((self._ordner / "einstellungen.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def gemerkt(self, name: str):
        return self._einstellungen().get(name)

    def merke(self, name: str, wert) -> None:
        with self._sperre:
            _schreibe(self._ordner / "einstellungen.json",
                      json.dumps({**self._einstellungen(), name: wert}, ensure_ascii=False))
