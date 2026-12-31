"""Das Startprogramm, so ruft es auch der Server auf.

    kolophon-pipeline lauf --sammlung <kennung> --zweck <aufloesen|bibliothek>
                           [--schema <schema>] [--wurzel <ordner>] [--neu-lesen]
    kolophon-pipeline anpassen --sammlung <kennung> [--schema <schema>] [--wurzel <ordner>] [--ausfuehren]

`anpassen` nennt die fehlenden freiwilligen Spalten vorhandener Tabellen; erst `--ausfuehren` ergänzt
sie. Ein Lauf tut das nie selbst.

Ein Lauf legt fehlende Ordner, Tabellen und `stand.json` an. Exit 0 bei Erfolg, 130 nach Strg+C. Protokolliert werden
Kennungen, Codes und Stellen im Programm, nie Werte: keine Titel, ISBNs oder Schlüssel.
"""
import argparse
import logging
import os
import signal
import sys
import threading
import traceback
from pathlib import Path

from kolophon_core.besondere import EigeneListenFehler

from . import einstellungen, konfiguration
from .ablage import OrdnerAblage, Unvollstaendig, schema_name
from .kataloge import netz
from .lauf import kontext, lauf
from .mistral import Mistral
from .schritte.silber import Datenfehler
from .tabellen import SchemaVeraltet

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
    anpassen = befehle.add_parser("anpassen", help="fehlende freiwillige Spalten nennen oder ergänzen")
    for befehl in (start, anpassen):
        befehl.add_argument("--sammlung", required=True)
        befehl.add_argument("--schema", help="Vorgabe: die Sammlungskennung mit _ statt -")
        befehl.add_argument("--wurzel", type=Path, help="Wurzel der Bilder (auch: KOLOPHON_BILDER)")
    anpassen.add_argument("--ausfuehren", action="store_true",
                          help="die Spalten ergänzen; im echten Bestand eine Migration")
    start.add_argument("--zweck", required=True, choices=["aufloesen", "bibliothek"])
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


def _ausfuehren(args) -> int:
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
    ablage = OrdnerAblage(umgebung.bilder)
    if args.befehl == "anpassen":
        with ablage.lauf_sperre(args.sammlung):  # kein Lauf daneben
            fehlende = _speicher(umgebung.katalog).anpassen(ordner, args.ausfuehren)
        for tabelle, spalten in fehlende.items():
            protokoll.info("Katalog %s, Tabelle %s: %s %s", umgebung.katalog, tabelle, ", ".join(spalten),
                           "ergänzt" if args.ausfuehren else "fehlt")
        if not fehlende:
            protokoll.info("Katalog %s: nichts zu tun", umgebung.katalog)
        elif not args.ausfuehren:
            protokoll.info("Nichts geändert. --ausfuehren ergänzt die Spalten")
        return 0
    try:
        konfig = konfiguration.laden(umgebung.config, umgebung.prompts, umgebung.eigene_listen)
    except EigeneListenFehler as fehler:
        print(f"Eigene Listen unbrauchbar, {fehler}. Siehe pipeline/README.md.", file=sys.stderr)
        return 2
    if umgebung.eigene_listen.is_file():
        # Eine Datei ohne Einträge ist da und wirkt doch nicht
        stufe = logging.INFO if konfig.eigene_eintraege else logging.WARNING
        protokoll.log(stufe, "Eigene Listen: %d Einträge", konfig.eigene_eintraege)
    else:
        protokoll.warning("Keine Datei mit eigenen Listen für besondere Bücher gefunden")
    modell, abruf = _anschluesse(konfig)
    lauf(kontext(args.sammlung, zweck=args.zweck, speicher=_speicher(umgebung.katalog),
                 ablage=ablage, konfig=konfig, modell=modell, abruf=abruf, neu=args.neu_lesen))
    return 0


def main(argumente=None) -> int:
    args = _argumente(argumente)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        stream=sys.stderr)
    logging.getLogger("pyspark").setLevel(logging.WARNING)
    # Der Server beendet Läufe mit Strg+C. Aus einem Hintergrundprozess geerbt wäre es abgestellt
    if threading.current_thread() is threading.main_thread():
        signal.signal(signal.SIGINT, signal.default_int_handler)
    try:
        return _ausfuehren(args)
    except KeyboardInterrupt:
        protokoll.warning("Lauf beendet (Strg+C). Der nächste holt nach, was fehlt")
        return 130
    except Exception as fehler:
        # Die Meldung eines Fehlers enthält oft die Werte; die Stellen im Programm nicht
        stellen = "".join(traceback.format_tb(fehler.__traceback__))
        # Nur die eigenen Prüfungen nennen ausschließlich Kennungen und Namen
        if isinstance(fehler, Datenfehler):
            art = f"Datenfehler: {fehler}"
        elif isinstance(fehler, SchemaVeraltet):
            art = str(fehler)
        elif isinstance(fehler, Unvollstaendig):
            art = (f"Die Sammlung {fehler} trägt noch die Marke einer Wiederherstellung "
                   "(sicherung/README.md)")
        else:
            art = type(fehler).__name__
        protokoll.error("Lauf abgebrochen: %s\n%s", art, stellen.rstrip())
        return 1
