"""Läuft im Prozess der Pipeline: nachgestelltes Modell, nachgestellte Kataloge, kein Netz.

Nur `haken/sitecustomize.py` ruft das auf. `sperre` prüft, ob es wirklich die Testumgebung ist.
Aus dem Arbeitsordner kommen die künstlichen Bilder samt Wahrheit (`kasten-*/`), die Seiten eines
einzelnen Buchs (`buch/`) und, falls vorhanden, die Datei `halt`: Dann bleibt der Lauf beim
dritten Aufruf des Modells stehen, damit der Test ihn abbrechen kann.
"""
import json
import os
import socket
import sys
import time
from pathlib import Path

from . import sperre

PROTOKOLL = "pipeline.log"
LAEUFE = "laeufe.jsonl"
_REPOSITORY = Path(__file__).resolve().parents[4]
_HIER = ("127.0.0.1", "::1", "localhost")
_HALT_HOECHSTENS = 600


def einrichten() -> None:
    ordner = sperre.arbeitsordner(os.environ)
    _ins_protokoll(ordner / PROTOKOLL)
    _ohne_netz()
    os.environ.pop("MISTRAL_API_KEY", None)
    sys.path.append(str(_REPOSITORY / "pipeline" / "tests"))  # dort stehen die Nachstellungen
    from kolophon_pipeline import cli

    benutzt: dict = {}
    echt_ausfuehren, echt_main = cli._ausfuehren, cli.main

    def ausfuehren(args):
        sperre.pruefe_wurzel(ordner, args.wurzel or os.environ.get("KOLOPHON_BILDER"))
        return echt_ausfuehren(args)

    def main(argumente=None):
        args = cli._argumente(argumente)
        _vermerke(ordner, art="start", sammlung=args.sammlung, befehl=_aufrufer())
        code = None
        try:
            code = echt_main(argumente)
            return code
        finally:
            _vermerke(ordner, art="ende", code=code,
                      modell=len(benutzt["modell"].aufrufe) if benutzt else 0,
                      kataloge=len(benutzt["kataloge"].abrufe) if benutzt else 0)

    cli._anschluesse = lambda konfig: _anschluesse(ordner, konfig, benutzt)
    cli._ausfuehren, cli.main = ausfuehren, main
    print("Funktionstest: Modell und Kataloge sind nachgestellt, es geht nichts ins Netz.",
          file=sys.stderr, flush=True)


def _aufrufer() -> list[str]:
    """Womit die Pipeline gestartet wurde: die Befehlszeile des `uv run` darüber."""
    return Path(f"/proc/{os.getppid()}/cmdline").read_bytes().decode().split("\0")[:-1]


def _ins_protokoll(datei: Path) -> None:
    """Der Server verwirft die Ausgabe der Läufe; für die Fehlersuche bleibt sie so erhalten."""
    griff = os.open(datei, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
    os.dup2(griff, 1)
    os.dup2(griff, 2)
    os.close(griff)


def _vermerke(ordner: Path, **werte) -> None:
    with (ordner / LAEUFE).open("a", encoding="utf-8") as datei:
        datei.write(json.dumps({"pid": os.getpid(), **werte}) + "\n")


def _ohne_netz() -> None:
    """Zusätzlich zu den Nachstellungen: Python-Sockets kommen nur bis zum eigenen Rechner."""
    echt_connect, echt_adressen = socket.socket.connect, socket.getaddrinfo

    def connect(self, adresse):
        if self.family in (socket.AF_INET, socket.AF_INET6) and adresse[0] not in _HIER:
            raise OSError("Funktionstest: kein Netz")
        return echt_connect(self, adresse)

    def getaddrinfo(host, *args, **kwargs):
        if host is not None and host not in _HIER:
            raise OSError("Funktionstest: kein Netz")
        return echt_adressen(host, *args, **kwargs)

    socket.socket.connect, socket.getaddrinfo = connect, getaddrinfo


def _anschluesse(ordner: Path, konfig, benutzt: dict):
    import nachgestellt
    from kolophon_pipeline import ids
    from kolophon_pipeline.vorbereiten import fuer_modell

    kasten = [b for k in sorted(ordner.glob("kasten-*")) for b in nachgestellt.lade(k)]
    buch = json.loads((ordner / "buch" / "buch.json").read_text(encoding="utf-8"))
    modell = nachgestellt.Modell(kasten, konfig)
    for name, antwort in buch["seiten"].items():
        inhalt = (ordner / "buch" / f"{name}.jpg").read_bytes()
        modell.seiten[ids.sha256(fuer_modell(inhalt, konfig))] = antwort
    _anhaltbar(modell, ordner)
    benutzt.update(modell=modell, kataloge=_kataloge(nachgestellt, kasten, buch))
    return modell, benutzt["kataloge"]


def _anhaltbar(modell, ordner: Path) -> None:
    echt = modell.frage

    def frage(anfrage):
        if len(modell.aufrufe) >= 2 and (ordner / "halt").exists():
            (ordner / "haelt").write_text(str(os.getpid()), encoding="utf-8")
            ende = time.monotonic() + _HALT_HOECHSTENS
            while (ordner / "halt").exists() and time.monotonic() < ende:
                time.sleep(0.2)
        return echt(anfrage)

    modell.frage = frage


def _kataloge(nachgestellt, kasten: list, buch: dict):
    """Je Titel zwei Ausgaben: Mit nur einer gälte nach config/schwellen.toml jedes Buch als
    selten und wäre gesperrt."""

    class Kataloge(nachgestellt.Kataloge):
        def __call__(self, url):
            status, text = super().__call__(url)
            if "openlibrary.org" not in url or "isbn=" in url:
                return status, text
            antwort = json.loads(text)
            for werk in list(antwort["docs"]):
                zweite = json.loads(json.dumps(werk))
                ausgabe = zweite["editions"]["docs"][0]
                ausgabe.update(key=ausgabe["key"] + "9", publisher=["Zweiter erfundener Verlag"],
                               isbn=[nachgestellt.isbn_zu(werk["title"] + " (zweite Ausgabe)")])
                antwort["docs"].append(zweite)
            return status, json.dumps(antwort, ensure_ascii=False)

    kataloge = Kataloge(kasten)
    kataloge.buecher[buch["titel"]] = {"titel": buch["titel"], "autor": buch["autor"],
                                       "sprache": "de"}
    return kataloge
