"""Befehl kolophon-sicherung: sichern, pruefen, wiederherstellen, migrieren.

Die Umgebung kommt wie bei Pipeline und Server aus `kolophon-lokal status --env`. Das Passwort
wird gefragt oder von der Standardeingabe gelesen, nie als Argument genommen.
"""
import argparse
import getpass
import os
import socket
import sys
import traceback
from pathlib import Path
from urllib.parse import urlsplit

import psycopg
from kolophon_pipeline import einstellungen
from kolophon_pipeline.ablage import Unvollstaendig

from . import gpg, migrieren, orte as wo, sichern, wiederherstellen
from .datenbank import Datenbank
from .fehler import Abgelehnt
from .sicherung import pruefe

_UMGEBUNG = ('Zuerst die lokale Umgebung: kolophon-lokal start, dann eval "$(uv run --project lokal '
             'kolophon-lokal status --env)" (für den echten Bestand beides mit --umgebung echt).')


def _argumente(argumente):
    parser = argparse.ArgumentParser(prog="kolophon-sicherung",
                                     description="Export und Import einer Sammlung")
    befehle = parser.add_subparsers(dest="befehl", required=True)
    sicherung = befehle.add_parser("sichern", help="eine Sammlung in eine verschlüsselte Datei")
    sicherung.add_argument("sammlung")
    sicherung.add_argument("--ziel", type=Path, required=True,
                           help="vorhandener Ordner, am besten auf einem eigenen Datenträger")
    pruefen = befehle.add_parser("pruefen", help="eine Datei vollständig prüfen, ohne zu schreiben")
    pruefen.add_argument("datei", type=Path, nargs="+")
    zurueck = befehle.add_parser("wiederherstellen", help="in eine leere Umgebung einspielen")
    zurueck.add_argument("datei", type=Path, nargs="+", help="je Sammlung eine Datei, alle zugleich")
    wandern = befehle.add_parser("migrieren", help="Datenbank des Servers migrieren, vorher sichern")
    wandern.add_argument("--ziel", type=Path, help="Ordner für die Sicherungen davor")
    return parser.parse_args(argumente)


def _passwort(neu: bool = False) -> str:
    if not sys.stdin.isatty():
        passwort = sys.stdin.readline().rstrip("\n")
    else:
        passwort = getpass.getpass("Passwort der Sicherung: ")
    if neu:
        gpg.pruefe_neues_passwort(passwort)  # vor der zweiten Eingabe
        if sys.stdin.isatty() and getpass.getpass("Noch einmal: ") != passwort:
            raise Abgelehnt("Die beiden Eingaben sind verschieden. Nichts geschrieben.")
    return passwort


def _pruefe_spark() -> None:
    """Sonst hinge der Aufbau der Sitzung."""
    adresse = urlsplit(os.environ.get("SPARK_REMOTE", ""))
    if adresse.scheme != "sc":
        return
    try:
        socket.create_connection((adresse.hostname, adresse.port or 15002), timeout=3).close()
    except OSError:
        raise Abgelehnt("Spark antwortet nicht. Läuft die lokale Umgebung?") from None


def _einstellungen(befehl: str) -> einstellungen.Einstellungen:
    env = dict(os.environ)
    if befehl == "wiederherstellen":
        # Die genannte Datei steckt in der Sicherung und darf erst dabei entstehen
        env.pop("KOLOPHON_BESONDERE", None)
    try:
        return einstellungen.lesen(env)
    except einstellungen.Fehlt as fehler:
        raise Abgelehnt(f"Umgebung unvollständig, {fehler}. {_UMGEBUNG}") from None


def anschluesse(befehl: str, melde):
    """Orte, Tabellen und Datenbank der Umgebung. Sagt, welche es ist."""
    umgebung = _einstellungen(befehl)
    _pruefe_spark()
    from kolophon_pipeline.speicher_spark import ohne_werte_im_protokoll
    from pyspark.sql import SparkSession

    from .tabellen import SparkTabellen

    ohne_werte_im_protokoll()
    melde(f"Umgebung: Katalog {umgebung.katalog}, Bilder in {umgebung.bilder}")
    orte = wo.Orte(Path(umgebung.bilder).resolve(), wo.besondere_datei(umgebung.bilder))
    return orte, SparkTabellen(SparkSession.builder.getOrCreate(), umgebung.katalog), Datenbank()


def _sagen(text: str) -> None:
    print(text, flush=True)


def _ausfuehren(args) -> int:
    if args.befehl == "pruefen":
        passwort = _passwort()
        for datei in args.datei:
            verzeichnis = pruefe(datei, passwort).verzeichnis
            zeilen = sum(t["zeilen"] for t in verzeichnis["tabellen"].values())
            _sagen(f"{datei}: in Ordnung. Sammlung {verzeichnis['sammlung']} vom "
                   f"{verzeichnis['erstellt']}, {len(verzeichnis['eintraege'])} Einträge, "
                   f"{len(verzeichnis['tabellen'])} Tabellen mit {zeilen} Zeilen, "
                   f"{'mit' if 'eigene/besondere.toml' in verzeichnis['eintraege'] else 'ohne'} "
                   "eigene Listen.")
        return 0
    orte, tabellen, datenbank = anschluesse(args.befehl, _sagen)
    if args.befehl == "sichern":
        sichern.pruefe_ziel(args.ziel.resolve())  # vor der Frage nach dem Passwort
        datei = sichern.sichere(args.sammlung, orte, tabellen, datenbank, args.ziel, _passwort(neu=True),
                                _sagen)
        _sagen(f"Gesichert und geprüft: {datei}")
        _sagen("Ohne das Passwort ist die Datei nicht mehr lesbar.")
    elif args.befehl == "wiederherstellen":
        fertig = wiederherstellen.wiederherstellen(args.datei, orte, tabellen, datenbank, _passwort(),
                                                   _sagen)
        _sagen(f"Wiederhergestellt: {', '.join(fertig)}")
        _sagen("Geräteschlüssel sind nicht gesichert: je Handy mit `kolophon-server "
               "schluessel-erzeugen` einen neuen anlegen.")
    else:
        angewendet = migrieren.migrieren(orte, tabellen, datenbank, args.ziel,
                                         lambda: _passwort(neu=True), _sagen)
        _sagen(f"Angewendet: {', '.join(angewendet)}" if angewendet else "Nichts zu tun.")
    return 0


def main(argumente=None) -> int:
    args = _argumente(argumente)
    try:
        return _ausfuehren(args)
    except Abgelehnt as fehler:
        print(f"Fehler: {fehler}", file=sys.stderr)
    except Unvollstaendig as fehler:
        print(f"Fehler: Die Sammlung {fehler} trägt noch die Marke einer Wiederherstellung. Sagte diese "
              "„Eingespielt und geprüft ist alles“, die Marke löschen; sonst in einer neuen, leeren "
              "Umgebung noch einmal wiederherstellen (sicherung/README.md).", file=sys.stderr)
    except psycopg.OperationalError:
        print("Fehler: PostgreSQL ist nicht erreichbar (lokal/README.md).", file=sys.stderr)
    except KeyboardInterrupt:
        print("Abgebrochen.", file=sys.stderr)
    except Exception as fehler:
        # Die Meldung eines Fehlers enthält oft Werte; die Stellen im Programm nicht
        stellen = "".join(traceback.format_tb(fehler.__traceback__))
        print(f"Abgebrochen: {type(fehler).__name__}\n{stellen.rstrip()}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
