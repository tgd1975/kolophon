"""Befehlszeile: Server und Kamera verbinden, die Seite ausliefern und im Browser öffnen."""
import argparse
import os
import secrets
import signal
import socket
import sys
import threading
import webbrowser
from pathlib import Path
from urllib.parse import urlsplit

import cv2
import uvicorn

from . import alles, ausgabe, einstellungen, kamera, rechenwege
from .betrieb import Kamerabetrieb
from .auswertung import Messprotokoll, bericht
from .katalog import Nachschlagen
from .leistung import Leistung
from .sammlungen import Sammlungen
from .server import Server, ServerFehler, ist_eigener_rechner, transport
from .sitzung import Sitzung
from .warteschlange import Belegt, Warteschlange, sperre
from .web import create_app


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="kolophon-serienscan", description="Bücher mit der Webcam nacheinander scannen")
    p.add_argument("--server", default="http://127.0.0.1:8000",
                   help="Adresse des Servers; http nur für den eigenen Rechner")
    p.add_argument("--schluesseldatei", type=Path, action="append",
                   help="Geräteschlüssel, nur für dich lesbar, je Sammlung eine Angabe; ohne: alle "
                        f"{einstellungen.SCHLUESSELDATEI.stem}*.token in "
                        f"{einstellungen.SCHLUESSELDATEI.parent} (oder {einstellungen.SCHLUESSEL_VARIABLE})")
    p.add_argument("--daten", type=Path, default=einstellungen.WURZEL / "data" / "serienscan",
                   help="Warteschlange und Gemerktes")
    p.add_argument("--port", type=int, default=8765, help="der Seite, immer nur auf 127.0.0.1")
    p.add_argument("--kamera", type=int, help="Nummer aus --liste")
    p.add_argument("--liste", action="store_true", help="Kameras zeigen und aufhören")
    p.add_argument("--auswertung", action="store_true",
                   help="zeigen, wie lange das Erkennen gedauert hat und woran es lag, und aufhören")
    p.add_argument("--kein-browser", action="store_true", help="die Seite nicht selbst öffnen")
    p.add_argument("--alles", action="store_true",
                   help="lokale Umgebung und Server mitstarten, falls sie nicht laufen, und nur das "
                        "selbst Gestartete beenden")
    p.add_argument("--umgebung", choices=("test", "echt"),
                   help="mit --alles: welcher Datenbestand (ohne Angabe: echt). Genannt wird ein schon "
                        "laufender Server nur benützt, wenn er nachweislich zu ihm gehört")
    return p


def _nebenher(sammlungen: Sammlungen, pause: float, ende: threading.Event) -> None:
    """Liegengebliebenes senden, gleich nach jedem Scan und sonst in Abständen."""
    while not ende.is_set():
        sammlungen.neues.wait(pause)
        sammlungen.neues.clear()
        try:
            sammlungen.auffrischen()
        except Exception as fehler:  # der Faden darf nicht enden, nichts geht verloren
            print(f"Senden: {type(fehler).__name__}", flush=True)


def _geordnet_beenden(nummer, rahmen) -> None:
    for weiteres in (signal.SIGTERM, signal.SIGHUP):  # Das Aufräumen läuft zu Ende
        signal.signal(weiteres, signal.SIG_IGN)
    raise SystemExit(0)


def schlussmeldung(rest: dict) -> list[str]:
    """Was beim Beenden noch liegt."""
    saetze = (
        ("wartend", "Eingabe wartet noch und geht beim nächsten Start hinaus.",
         "Eingaben warten noch und gehen beim nächsten Start hinaus."),
        ("zweifel", "Frage ist offen und steht beim nächsten Start wieder da.",
         "Fragen sind offen und stehen beim nächsten Start wieder da."),
        ("fremd", "Eintrag einer anderen Sammlung oder eines anderen Datenbestands liegt im "
                  "Datenordner und wird nicht gesendet.",
         "Einträge einer anderen Sammlung oder eines anderen Datenbestands liegen im "
         "Datenordner und werden nicht gesendet."),
    )
    zeilen = [f"{rest[art]} {eins if rest[art] == 1 else viele}" for art, eins, viele in saetze if rest[art]]
    if anzahl := rest.get("auswahl"):  # sie zählen bei den Zweifeln mit
        zeilen.append(f"Davon {anzahl} {'Auswahl' if anzahl == 1 else 'Auswahlen'} zwischen mehreren ISBN.")
    return zeilen


def _eigener_rechner(adresse: str) -> bool:
    teile = urlsplit(adresse)
    return teile.scheme == "http" and teile.hostname in ("127.0.0.1", "localhost") and bool(teile.port)


def _gueltige(server: list[Server], dateien: list[Path], genannt: bool) -> list[Server]:
    """Die Anschlüsse, deren Schlüssel gilt; leer: Es startet nichts.

    Ein genannter Schlüssel, der nicht gilt, hält alles auf. Von den selbst gefundenen wird er
    übergangen, solange ein anderer gilt: Er kann zum anderen Datenbestand gehören.
    """
    gueltig, ungueltig = [], []
    for stelle, (einer, datei) in enumerate(zip(server, dateien)):
        try:
            einer.info()
        except ServerFehler as fehler:
            if fehler.status == 401:
                ungueltig.append(datei)
                continue
        except Exception:
            print("Der Server ist nicht erreichbar. Die Seite startet trotzdem.", file=sys.stderr)
            gueltig += server[stelle:]
            break
        gueltig.append(einer)
    abbrechen = bool(ungueltig) and (genannt or not gueltig)
    for datei in ungueltig:
        print(f"Fehler: Der Geräteschlüssel gilt nicht ({datei})." if abbrechen else
              f"Der Geräteschlüssel gilt nicht und bleibt außen vor ({datei}).", file=sys.stderr)
    return [] if abbrechen else gueltig


def _sitzungen(server: list[Server], schlange: Warteschlange, nachschlagen: Nachschlagen) -> list[Sitzung]:
    """Je Schlüssel eine Sitzung; zwei Schlüssel derselben Sammlung wären eine zu viel."""
    sperre_, neues = threading.RLock(), threading.Event()
    sitzungen, bekannt = [], set()
    for einer in server:
        sitzung = Sitzung(einer, schlange, nachschlagen=nachschlagen, reihenname=nachschlagen.reihe,
                          sperre=sperre_, neues=neues)
        sitzung.verbinde()
        if sitzung.herkunft in bekannt:
            print(f"Zwei Schlüssel für die Sammlung {sitzung.sammlung['name']}: Es gilt der erste.")
            continue
        bekannt |= {sitzung.herkunft} - {None}
        sitzungen.append(sitzung)
    return sitzungen


def _scanne(args, konfig: dict, server: list[Server], dateien: list[Path], stecker: socket.socket) -> int:
    """Vom ersten Gespräch mit dem Server bis zum Ende der Seite."""
    if not (server := _gueltige(server, dateien, bool(args.schluesseldatei))):
        return 1
    cv2.setNumThreads(konfig["lesen"]["faeden_opencv"])
    schlange = Warteschlange(args.daten)
    nachschlagen = Nachschlagen(konfig["kataloge"], konfig["katalog"]["zeitlimit_sekunden"])
    sammlungen = Sammlungen(_sitzungen(server, schlange, nachschlagen), schlange)
    betrieb = Kamerabetrieb(
        konfig, lambda: kamera.oeffne(args.kamera, konfig["kamera"]), schlange, sammlungen.lies,
        hefte=sammlungen, fragen=sammlungen, noch=sammlungen.liegt_noch,
        miss=Messprotokoll(args.daten / "messung"),
        leistung=Leistung(konfig["rechner"]["energieprofil"]))
    ende = threading.Event()
    threading.Thread(target=_nebenher, daemon=True,
                     args=(sammlungen, konfig["server"]["erneut_senden_sekunden"], ende)).start()

    zufall = secrets.token_urlsafe(32)
    url = f"http://127.0.0.1:{args.port}/start?zufall={zufall}"
    print(f"Serien-Scan: {url}\nBeenden mit Strg+C.", flush=True)
    if not args.kein_browser:
        threading.Timer(1.0, webbrowser.open, [url]).start()
    app = create_app(sammlungen, betrieb, konfig, port=args.port, zufall=zufall)
    # uvicorn gibt SIGTERM nach seinem Ende weiter; ohne eigene Antwort entfiele das Aufräumen
    signal.signal(signal.SIGTERM, _geordnet_beenden)
    try:
        # Kein Zugriffsprotokoll: Es enthielte den Zufallswert
        seite = uvicorn.Server(uvicorn.Config(
            app, access_log=False, server_header=False, proxy_headers=False, log_level="warning",
            timeout_graceful_shutdown=2))
        if signal.getsignal(signal.SIGHUP) is _geordnet_beenden:  # mit --alles: nicht mitten heraus
            signal.signal(signal.SIGHUP, lambda *_: setattr(seite, "should_exit", True))
        seite.run(sockets=[stecker])
    except KeyboardInterrupt:
        pass
    finally:
        betrieb.aus()
        ende.set()
        sammlungen.sende()
        for satz in schlussmeldung(sammlungen.rest()):
            print(satz)
    return 0


def main(argumente: list[str] | None = None) -> int:
    with ausgabe.nachsichtig():
        return _befehl(parser().parse_args(argumente))


def _befehl(args) -> int:
    if args.liste:
        for nummer, name in kamera.kameras():
            print(nummer, name)
        return 0
    if not einstellungen.daten_erlaubt(args.daten):
        print("Fehler: Im Repository darf --daten nur unter data/ liegen.", file=sys.stderr)
        return 1
    if args.auswertung:
        print(bericht(args.daten / "messung"))
        return 0
    if args.alles and not _eigener_rechner(args.server):
        print("Fehler: --alles startet den Server am eigenen Rechner: --server http://127.0.0.1:<port>.",
              file=sys.stderr)
        return 1
    if not (args.schluesseldatei or einstellungen.SCHLUESSEL_VARIABLE in os.environ
            or ist_eigener_rechner(args.server)):
        print("Fehler: Für einen anderen Server die Schlüsseldatei nennen (--schluesseldatei). Von selbst "
              "gefundene Schlüssel gehen nur an den eigenen Rechner.", file=sys.stderr)
        return 1
    try:
        konfig = einstellungen.konfiguration()
        rechenwege.pruefe(konfig["lesen"].get("ocr_wege", ["onnxruntime"]))
        dateien = einstellungen.schluesseldateien(args.schluesseldatei, os.environ)
        sende = transport(konfig["server"]["zeitlimit_sekunden"])
        server = [Server(args.server, einstellungen.schluessel(d, os.environ), sende) for d in dateien]
    except (einstellungen.Fehlt, ValueError) as fehler:
        print(f"Fehler: {fehler}", file=sys.stderr)
        return 1

    try:
        halter = sperre(args.daten)  # bis zum Ende offen halten
    except Belegt as fehler:
        print(f"Fehler: {fehler}", file=sys.stderr)
        return 1
    stecker = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    stecker.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        stecker.bind(("127.0.0.1", args.port))
    except OSError:
        print(f"Fehler: Port {args.port} ist belegt. Läuft der Serien-Scan schon? Sonst --port.",
              file=sys.stderr)
        return 1

    dienste = None
    if args.alles:
        dienste = alles.Dienste(args.umgebung or "echt", urlsplit(args.server).port,
                                args.daten / "server.log", genannt=args.umgebung is not None)
        # Auch beim Schließen des Terminals aufräumen
        signal.signal(signal.SIGTERM, _geordnet_beenden)
        signal.signal(signal.SIGHUP, _geordnet_beenden)
    try:
        if dienste:
            dienste.starte()
        return _scanne(args, konfig, server, dateien, stecker)
    except alles.StartFehler as fehler:
        print(f"Fehler: {fehler}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 0
    finally:
        if dienste:
            for nummer in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
                signal.signal(nummer, signal.SIG_IGN)  # Das Aufräumen läuft zu Ende
            dienste.beende()
        halter.close()


if __name__ == "__main__":
    sys.exit(main())
