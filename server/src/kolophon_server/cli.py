"""Befehlszeile: Migrationen, Sammlungen, Geräteschlüssel und der Start des Servers."""
import argparse
import ipaddress
import json
import os
import signal
import sys
from datetime import UTC, datetime
from pathlib import Path

import psycopg
import uvicorn

from . import einstellungen, grenzen, protokoll, verwaltung
from .ablage import Ablage
from .anmeldung import ANMELDUNGEN
from .app import create_app
from .dienste import Dienste
from .pipeline import Pipelinestart
from .speicher import DatenVorhanden, Sammlung
from .speicher.postgres import SpeicherInPostgres
from .tabellen.spark import TabellenInSpark
from .verwaltung import Verwaltungsfehler

WURZEL = Path(__file__).resolve().parents[3]  # das Repository
_ENDE = (signal.SIGTERM, signal.SIGINT)


def parser() -> argparse.ArgumentParser:
    haupt = argparse.ArgumentParser(prog="kolophon-server", description="API von Kolophon")
    haupt.add_argument("--konfig", help="statt config/server.toml (auch: KOLOPHON_SERVER_KONFIG)")
    haupt.add_argument("--grenzen", help="statt config/grenzen.toml")
    haupt.add_argument("--bilder", help="Wurzel der Bilder (auch: KOLOPHON_BILDER)")
    haupt.add_argument("--katalog", help="Katalog der Tabellen (auch: KOLOPHON_KATALOG)")
    befehle = haupt.add_subparsers(dest="befehl", required=True)

    befehle.add_parser("migrieren", help="Datenbank auf den Stand dieses Programms bringen")
    befehle.add_parser("migrationsstand", help="nur lesen: was ansteht und welche Sammlungen es gibt, als JSON")
    neu = befehle.add_parser("sammlung-anlegen", help="wiederholbar")
    neu.add_argument("kennung", help="Kleinbuchstaben, Ziffern und Bindestriche")
    neu.add_argument("--name", required=True)
    neu.add_argument("--zweck", required=True, choices=["aufloesen", "bibliothek"])

    erzeugen = befehle.add_parser("schluessel-erzeugen", help="zeigt den Klartext genau einmal")
    erzeugen.add_argument("sammlung")
    erzeugen.add_argument("--name", required=True, help="etwa das Gerät")
    befehle.add_parser("schluessel-liste").add_argument("sammlung", nargs="?")
    befehle.add_parser("schluessel-sperren").add_argument("kennung")

    start = befehle.add_parser("start", help="den Server starten")
    start.add_argument("--anmeldung", help=f"Pflicht: {', '.join(ANMELDUNGEN)} "
                                           "(auch: KOLOPHON_ANMELDUNG)")
    start.add_argument("--adresse", default="127.0.0.1",
                       help="andere als der eigene Rechner nur mit TLS")
    start.add_argument("--port", type=int, default=8000)
    start.add_argument("--tls-zertifikat")
    start.add_argument("--tls-schluessel")
    return haupt


def baue_speicher() -> SpeicherInPostgres:
    return SpeicherInPostgres()


def _verlangt(wert: str | None, variable: str, option: str) -> str:
    wert = wert or os.environ.get(variable)
    if not wert:
        raise Verwaltungsfehler(f"{variable} ist nicht gesetzt (oder {option} angeben).")
    return wert


def baue_dienste(args: argparse.Namespace) -> Dienste:
    """Verbindet noch nichts: PostgreSQL und Spark erst beim ersten Zugriff."""
    bilder = Path(_verlangt(args.bilder, "KOLOPHON_BILDER", "--bilder"))
    katalog = _verlangt(args.katalog, "KOLOPHON_KATALOG", "--katalog")
    konfig = args.konfig or os.environ.get("KOLOPHON_SERVER_KONFIG") or WURZEL / "config" / "server.toml"
    try:
        werte = einstellungen.lade(Path(konfig))
        hoechstens = grenzen.lade(Path(args.grenzen or WURZEL / "config" / "grenzen.toml"))
    except (OSError, ValueError, KeyError, TypeError) as fehler:
        raise Verwaltungsfehler(f"Konfiguration nicht lesbar: {fehler}") from None
    pipeline = Pipelinestart(
        werte.pipeline_befehl, bilder, werte.pipeline_protokoll,
        # Der Lauf schreibt in denselben Katalog, aus dem der Server liest, auch bei --katalog
        umgebung={"KOLOPHON_KATALOG": katalog}, zeitgrenze=werte.pipeline_zeitgrenze_sekunden,
        nachfrist=werte.pipeline_nachfrist_sekunden, ordner=WURZEL)
    return Dienste(
        speicher=baue_speicher(), ablage=Ablage(bilder, werte.mindestens_frei_bytes),
        tabellen=TabellenInSpark(katalog, werte.tabellen_zeitgrenze_sekunden,
                                 werte.tabellen_offen_hoechstens),
        pipeline=pipeline, grenzen=hoechstens, einstellungen=werte,
    )


def bereite_start_vor(dienste: Dienste) -> None:
    if fehlt := dienste.tabellen.fehlt():
        raise Verwaltungsfehler(fehlt)
    if dienste.speicher.ausstehende():
        raise Verwaltungsfehler("Die Datenbank ist nicht aktuell: erst `kolophon-server migrieren`.")
    for sammlung in dienste.speicher.sammlungen():
        dienste.ablage.lege_an(sammlung.kennung)
        # Holt nach, was vor einem Abbruch liegen blieb; ein Lauf ohne Neues ändert nichts
        dienste.pipeline.anstossen(sammlung)


def _eigener_rechner(adresse: str) -> bool:
    try:
        return ipaddress.ip_address(adresse).is_loopback
    except ValueError:
        return adresse == "localhost"


def _start(args: argparse.Namespace) -> int:
    anmeldung = args.anmeldung or os.environ.get("KOLOPHON_ANMELDUNG")
    if anmeldung not in ANMELDUNGEN:
        raise Verwaltungsfehler(
            f"Ohne Art der Anmeldung startet nichts: --anmeldung {' | '.join(ANMELDUNGEN)}")
    tls = (args.tls_zertifikat, args.tls_schluessel)
    if any(tls) and not all(tls):
        raise Verwaltungsfehler("--tls-zertifikat und --tls-schluessel gehören zusammen.")
    if any(tls) and not all(Path(p).is_file() for p in tls):
        raise Verwaltungsfehler("Die Dateien für TLS gibt es nicht.")
    if not all(tls) and not _eigener_rechner(args.adresse):
        raise Verwaltungsfehler("Außerhalb von 127.0.0.1 nur mit --tls-zertifikat und "
                                "--tls-schluessel.")
    protokoll.richte_ein()
    dienste = baue_dienste(args)
    # uvicorn gibt SIGTERM und Strg+C nach seinem Ende weiter. Ohne eigene Antwort darauf endete
    # der Prozess dort, und der Lauf der Pipeline liefe allein weiter
    vorher = {z: signal.signal(z, _geordnet_beenden) for z in _ENDE}
    try:
        bereite_start_vor(dienste)
        protokoll.log.info("Kolophon-Server auf %s, Port %d, %s TLS", args.adresse, args.port,
                           "mit" if all(tls) else "ohne")
        # Kein Zugriffsprotokoll des Webservers: Es enthielte Pfade und Abfragewerte
        uvicorn.run(create_app(dienste, anmeldung=anmeldung), host=args.adresse, port=args.port,
                    ssl_certfile=args.tls_zertifikat, ssl_keyfile=args.tls_schluessel,
                    access_log=False, server_header=False, proxy_headers=False, log_config=None,
                    # Sonst wartete das Beenden auf einen tröpfelnden Upload bis zu dessen Frist
                    timeout_graceful_shutdown=dienste.einstellungen.beenden_sekunden)
    finally:
        for zeichen in _ENDE:  # ein zweites Signal bricht das Aufräumen nicht ab
            signal.signal(zeichen, signal.SIG_IGN)
        try:
            dienste.pipeline.abbrechen()
        finally:
            for zeichen, antwort in vorher.items():
                signal.signal(zeichen, antwort or signal.SIG_DFL)
    return 0


def _geordnet_beenden(nummer, rahmen) -> None:
    raise SystemExit(0)


def _sammlung_anlegen(args: argparse.Namespace) -> int:
    dienste = baue_dienste(args)
    verwaltung.lege_sammlung_an(
        dienste.speicher, dienste.ablage, args.kennung, args.name, args.zweck)
    print(f"Sammlung {args.kennung} ({args.zweck}) ist angelegt.")
    if not dienste.einstellungen.pipeline_befehl:
        print("Kein Befehl für die Pipeline konfiguriert: stand.json fehlt, bis sie einmal lief.")
    elif not dienste.pipeline.fuehre_aus(Sammlung(args.kennung, args.name, args.zweck)):
        print("Der erste Lauf der Pipeline ist nicht gelungen (gibt es ihren Befehl schon?). "
              "Die Sammlung bleibt angelegt, stand.json fehlt, bis ein Lauf durchgeht. "
              "Nachholen: denselben Aufruf wiederholen.")
    return 0


def _ausfuehren(args: argparse.Namespace) -> int:
    if args.befehl == "start":
        return _start(args)
    if args.befehl == "sammlung-anlegen":
        return _sammlung_anlegen(args)
    speicher = baue_speicher()
    if args.befehl == "migrationsstand":
        print(json.dumps(speicher.migrationsstand()))
    elif args.befehl == "migrieren":
        try:
            angewendet = speicher.migriere(nur_ohne_daten=True)
        except DatenVorhanden:
            raise Verwaltungsfehler(
                "Es sind Daten da: vor der Migration muss gesichert werden. Das macht "
                "`kolophon-sicherung migrieren --ziel <Ordner>` (sicherung/README.md).") from None
        print(f"Angewendet: {', '.join(angewendet)}" if angewendet else "Nichts zu tun.")
    elif args.befehl == "schluessel-erzeugen":
        neu = verwaltung.erzeuge_schluessel(speicher, args.sammlung, args.name, datetime.now(UTC))
        print(f"Kennung: {neu.id}\nGeräteschlüssel (nur jetzt sichtbar): {neu.klartext}")
    elif args.befehl == "schluessel-liste":
        for s in speicher.schluessel_liste(args.sammlung):
            print("  ".join([s.id, s.sammlung, s.angelegt, s.name,
                             "an ein Gerät gebunden" if s.geraet else "noch nicht benutzt",
                             *(["gesperrt"] if s.gesperrt else [])]))
    elif not verwaltung.sperre_schluessel(speicher, args.kennung):
        raise Verwaltungsfehler("Diesen Schlüssel gibt es nicht.")
    else:
        print("Gesperrt.")
    return 0


def main(argumente: list[str] | None = None) -> int:
    args = parser().parse_args(argumente)
    try:
        return _ausfuehren(args)
    except Verwaltungsfehler as fehler:
        print(f"Fehler: {fehler}", file=sys.stderr)
    except psycopg.OperationalError:
        print("Fehler: PostgreSQL ist nicht erreichbar (lokal/README.md).", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
