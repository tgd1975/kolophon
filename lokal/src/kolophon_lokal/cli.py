"""Befehl kolophon-lokal: start, stop, status."""
import argparse
import shlex
import sys

from . import dienste, docker, einstellungen, postgres, spark
from .artefakte import PruefsummenFehler

FEHLER = (dienste.StartFehler, docker.DockerFehler, einstellungen.EinstellungsFehler, postgres.PostgresFehler,
          spark.SparkFehler, PruefsummenFehler, OSError)


def _parser():
    gemeinsam = argparse.ArgumentParser(add_help=False)
    gemeinsam.add_argument("--umgebung", choices=einstellungen.UMGEBUNGEN, default="test",
                           help="Datenbestand (Vorgabe: test)")
    gemeinsam.add_argument("--wurzel", help="Datenordner statt data/ im Haupt-Ordner (auch: KOLOPHON_DATA)")
    parser = argparse.ArgumentParser(prog="kolophon-lokal", description="Lokale Umgebung von Kolophon")
    befehle = parser.add_subparsers(dest="befehl", required=True)
    befehle.add_parser("start", parents=[gemeinsam], help="Dienste starten und warten, bis sie antworten")
    befehle.add_parser("stop", parents=[gemeinsam], help="selbst gestartete Dienste beenden, Daten bleiben")
    status = befehle.add_parser("status", parents=[gemeinsam], help="Zustand der Dienste")
    status.add_argument("--env", action="store_true", help="Umgebungsvariablen für Pipeline und Server ausgeben")
    return parser


def _zeige(e):
    zustaende = dienste.status(e)
    print(f"Umgebung {e.umgebung}, Daten in {e.datenordner}")
    for z in zustaende:
        wie = "läuft" if z.laeuft else "gestoppt" if not z.hinweis else z.hinweis
        print(f"  {z.name:<13} 127.0.0.1:{z.port:<6} {wie}")
    return 0 if all(z.laeuft for z in zustaende) else 1


def main(argumente=None):
    args = _parser().parse_args(argumente)
    try:
        e = einstellungen.lade(args.umgebung, wurzel=args.wurzel)
        if args.befehl == "start":
            dienste.start(e, melde=lambda text: print(text, flush=True))
            return _zeige(e)
        if args.befehl == "stop":
            beendet = dienste.stop(e)
            print(f"Beendet: {', '.join(beendet)}" if beendet else "Es lief nichts, was hier gestartet wurde.")
            return 0
        if args.env:
            for name, wert in e.verbindung().items():
                print(f"export {name}={shlex.quote(wert)}")
            return 0
        return _zeige(e)
    except FEHLER as fehler:
        print(fehler, file=sys.stderr)
        return 2
