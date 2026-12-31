"""Das Startprogramm, so ruft es auch der Server auf.

    kolophon-pipeline lauf --sammlung <kennung> --zweck <aufloesen|bibliothek>
                           [--schema <schema>] [--wurzel <ordner>] [--neu-lesen]

Ein Lauf legt fehlende Ordner, Tabellen und `stand.json` an. Exit 0 bei Erfolg. Protokolliert werden
Kennungen, Codes und Stellen im Programm, nie Werte: keine Titel, ISBNs oder Schlüssel.
"""
import argparse
import logging
import os
import sys
import traceback
from pathlib import Path

from . import einstellungen, konfiguration
from .ablage import OrdnerAblage, schema_name
from .kataloge import netz
from .lauf import kontext, lauf
from .mistral import Mistral
from .schritte.silber import Datenfehler

protokoll = logging.getLogger("kolophon_pipeline")


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        """Ohne die Meldung von argparse: Sie wiederholt die übergebenen Werte."""
        self.print_usage(sys.stderr)
        self.exit(2, "Ungültiger Aufruf.\n")


def _argumente(argumente):
    parser = _Parser(prog="kolophon-pipeline")
    befehle = parser.add_subparsers(dest="befehl", required=True, parser_class=_Parser)
    start = befehle.add_parser("lauf", help="Eingang und Ereignisse einer Sammlung verarbeiten")
    start.add_argument("--sammlung", required=True)
    start.add_argument("--zweck", required=True, choices=["aufloesen", "bibliothek"])
    start.add_argument("--schema", help="Vorgabe: die Sammlungskennung mit _ statt -")
    start.add_argument("--wurzel", type=Path, help="Wurzel der Bilder (auch: KOLOPHON_BILDER)")
    start.add_argument("--neu-lesen", action="store_true",
                       help="mit aktuellem Prompt und Modell neu fragen, auch Gelesenes (kostet)")
    return parser.parse_args(argumente)


def _anschluesse(konfig):
    """Modell und Kataloge. Ohne Schlüssel wartet, was das Modell bräuchte."""
    variable = konfig.ki["schluessel_variable"]
    modell = None
    if schluessel := os.environ.get(variable):
        modell = Mistral(konfig.ki["adresse"], schluessel, konfig.ki["zeitlimit_sekunden"])
    else:
        protokoll.warning("%s ist nicht gesetzt: Es wird nur Gespeichertes verwendet", variable)
    abruf = netz.abrufer(konfig.kataloge["kennung"], konfig.kataloge["zeitlimit_sekunden"])
    return modell, abruf


def _speicher(katalog: str):
    from pyspark.sql import SparkSession

    from .speicher_spark import SparkSpeicher, ohne_werte_im_protokoll

    ohne_werte_im_protokoll()  # schon der Aufbau der Sitzung kann protokollieren
    # Eine Sitzung je Programm, siehe lokal/README.md
    return SparkSpeicher(SparkSession.builder.getOrCreate(), katalog)


def _lauf(args) -> int:
    try:
        ordner = schema_name(args.sammlung)
    except ValueError:
        print("Keine gültige Sammlungskennung.", file=sys.stderr)
        return 2
    if args.schema not in (None, ordner):
        # Ordner und Schema heißen wie die Sammlung (contracts/); sonst mischten sich Bestände
        print("Das Schema passt nicht zur Sammlung.", file=sys.stderr)
        return 2
    try:
        umgebung = einstellungen.lesen(wurzel=args.wurzel)
    except einstellungen.Fehlt as fehler:
        print(f"Umgebung unvollständig, {fehler}. Siehe pipeline/README.md.", file=sys.stderr)
        return 2
    konfig = konfiguration.laden(umgebung.config, umgebung.prompts)
    modell, abruf = _anschluesse(konfig)
    lauf(kontext(args.sammlung, zweck=args.zweck, speicher=_speicher(umgebung.katalog),
                 ablage=OrdnerAblage(umgebung.bilder), konfig=konfig, modell=modell, abruf=abruf,
                 neu=args.neu_lesen))
    return 0


def main(argumente=None) -> int:
    args = _argumente(argumente)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        stream=sys.stderr)
    logging.getLogger("pyspark").setLevel(logging.WARNING)
    try:
        return _lauf(args)
    except Exception as fehler:
        # Die Meldung eines Fehlers enthält oft die Werte; die Stellen im Programm nicht
        stellen = "".join(traceback.format_tb(fehler.__traceback__))
        # Nur die eigene Datenprüfung nennt ausschließlich Kennungen
        art = f"Datenfehler: {fehler}" if isinstance(fehler, Datenfehler) else type(fehler).__name__
        protokoll.error("Lauf abgebrochen: %s\n%s", art, stellen.rstrip())
        return 1
