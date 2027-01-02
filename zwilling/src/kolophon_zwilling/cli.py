"""Der Befehl `kolophon-zwilling`: ansehen, trainingsdaten. Anleitung in zwilling/README.md."""
import argparse
import sys
import tomllib
import traceback
from pathlib import Path

from kolophon_core.lebenslauf import GEBRAUCHT
from kolophon_pipeline import konfiguration
from kolophon_pipeline.ablage import schema_name

from . import ansehen, trainingsdaten, zugang
from .ordner import Abgelehnt, pruefe, reste


def _argumente(argumente):
    gemeinsam = argparse.ArgumentParser(add_help=False)
    gemeinsam.add_argument("--sammlung", required=True)
    gemeinsam.add_argument("--wurzel", type=Path, help="Wurzel der Bilder statt KOLOPHON_BILDER")
    gemeinsam.add_argument("--ziel", type=Path, help="Zielordner statt des üblichen neben den Bildern")
    gemeinsam.add_argument("--stapel", action="store_true",
                           help="bei einem unerwarteten Fehler die ganze Meldung; sie kann den Bestand zeigen")
    parser = argparse.ArgumentParser(prog="kolophon-zwilling", description="Digitaler Zwilling der Bücher")
    befehle = parser.add_subparsers(dest="befehl", required=True)
    befehle.add_parser("ansehen", parents=[gemeinsam], help="je Buch eine Seite mit seiner ganzen Geschichte")
    befehle.add_parser("trainingsdaten", parents=[gemeinsam], help="Beispiele aus bestätigten Büchern")
    return parser.parse_args(argumente)


def _anteil(config: Path) -> float:
    with (config / "zwilling.toml").open("rb") as offen:
        anteil = tomllib.load(offen)["pruefteil_anteil"]
    if not 0 < anteil < 1:
        raise Abgelehnt("config/zwilling.toml: pruefteil_anteil liegt zwischen 0 und 1.")
    return anteil


def _los(args, anschluss) -> None:
    lager = zugang.ablage(anschluss, args.sammlung)
    vorgabe = {"ansehen": "zwillinge", "trainingsdaten": "trainingsdaten"}[args.befehl]
    ziel = (args.ziel or lager.wurzel.parent / vorgabe / schema_name(args.sammlung))
    inhalt = f"{args.befehl} {args.sammlung}\n"
    ziel = pruefe(ziel, lager.wurzel, inhalt)
    for rest in reste(ziel):
        rat = "kann weg" if ziel.exists() else "vielleicht der letzte fertige Stand, zuerst ansehen"
        print(f"Von einem abgebrochenen Aufruf, wenn gerade keiner läuft: {rest} – {rat}.")
    print("Tabellen lesen …", flush=True)
    gebraucht = {"ansehen": GEBRAUCHT, "trainingsdaten": trainingsdaten.GEBRAUCHT}[args.befehl]
    zeilen = zugang.zeilen(anschluss.speicher(), args.sammlung, gebraucht)
    print("Dateien schreiben …", flush=True)
    if args.befehl == "ansehen":
        anzahl = ansehen.schreibe(zeilen, args.sammlung, lager.ordner(args.sammlung), ziel, inhalt)
        print(f"{anzahl} {'Buch' if anzahl == 1 else 'Bücher'}. Öffnen: {(ziel / 'index.html').as_uri()}")
        return
    konfig = konfiguration.laden(anschluss.config, anschluss.prompts)
    anteil = _anteil(anschluss.config)
    boeden = trainingsdaten.zurueckgehalten(lager.wurzel, lager.ordner(args.sammlung).name)
    if boeden is None:
        print("Keine Aufteilung des Pilots gefunden: Kein Boden ist für die Prüfung zurückgehalten.")
    else:
        da = boeden & {trainingsdaten.boden(z) for z in zeilen["standorte"]}
        print(f"Böden, die der Pilot zurückhält: {len(boeden)}, davon in den Standorten: {len(da)}")
    zahlen = trainingsdaten.schreibe(zeilen, args.sammlung, lager, konfig, anteil, boeden or set(), ziel, inhalt)
    for (aufgabe, teil, herkunft), anzahl in sorted(zahlen.items()):
        print(f"{aufgabe}, {teil}, {herkunft}: {anzahl}")
    print(f"{sum(zahlen.values())} Beispiele in {ziel}")


def main(argumente=None, *, anschluss=None) -> int:
    """`anschluss` ersetzt in Tests die Umgebung."""
    args = _argumente(argumente)
    try:
        try:
            schema_name(args.sammlung)
        except ValueError:
            raise Abgelehnt("--sammlung: Kleinbuchstaben, Ziffern und Bindestrich.") from None
        _los(args, anschluss or zugang.Zugang(args.wurzel))
        return 0
    except Abgelehnt as fehler:
        print(fehler, file=sys.stderr)
        return 2
    except Exception as fehler:
        if args.stapel:
            raise
        # Ohne die Meldung selbst: Sie kann Titel aus dem Bestand enthalten
        if type(fehler).__module__.split(".")[0] not in ("pyspark", "grpc"):
            wo = traceback.extract_tb(fehler.__traceback__)[-1]
            print(f"Unerwarteter Fehler: {type(fehler).__name__} in {Path(wo.filename).name}, Zeile {wo.lineno}. "
                  "Mit --stapel steht die ganze Meldung da; sie kann den Bestand zeigen.", file=sys.stderr)
            return 1
        print(f"Die Datenbank meldet einen Fehler ({type(fehler).__name__}). Fehlen die Tabellen des digitalen "
              "Zwillings, zuerst die Pipeline mit diesem Stand einmal laufen lassen.", file=sys.stderr)
        return 2
