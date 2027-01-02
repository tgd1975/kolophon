"""Der Befehl `kolophon-zwilling`: ansehen, trainingsdaten. Anleitung in zwilling/README.md."""
import argparse
import sys
import tomllib
from pathlib import Path

from kolophon_pipeline import konfiguration
from kolophon_pipeline.ablage import schema_name

from . import ansehen, trainingsdaten, zugang
from .ordner import Abgelehnt, pruefe


def _argumente(argumente):
    gemeinsam = argparse.ArgumentParser(add_help=False)
    gemeinsam.add_argument("--sammlung", required=True)
    gemeinsam.add_argument("--wurzel", type=Path, help="Wurzel der Bilder statt KOLOPHON_BILDER")
    gemeinsam.add_argument("--ziel", type=Path, help="Zielordner statt des üblichen neben den Bildern")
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
    ziel = (args.ziel or lager.wurzel.parent / vorgabe / schema_name(args.sammlung)).absolute()
    pruefe(ziel, lager.wurzel)
    print("Tabellen lesen …", flush=True)
    zeilen = zugang.zeilen(anschluss.speicher(), args.sammlung)
    print("Dateien schreiben …", flush=True)
    if args.befehl == "ansehen":
        anzahl = ansehen.schreibe(zeilen, args.sammlung, lager.ordner(args.sammlung), ziel)
        print(f"{anzahl} {'Buch' if anzahl == 1 else 'Bücher'}. Öffnen: {(ziel / 'index.html').as_uri()}")
        return
    konfig = konfiguration.laden(anschluss.config, anschluss.prompts)
    zahlen = trainingsdaten.schreibe(zeilen, args.sammlung, lager, konfig, _anteil(anschluss.config), ziel)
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
        if type(fehler).__module__.split(".")[0] not in ("pyspark", "grpc"):
            raise
        # Ohne die Meldung der Datenbank: Sie kann Titel aus dem Bestand enthalten
        print(f"Die Datenbank meldet einen Fehler ({type(fehler).__name__}). Fehlen die Tabellen des digitalen "
              "Zwillings, zuerst die Pipeline mit diesem Stand einmal laufen lassen.", file=sys.stderr)
        return 2
