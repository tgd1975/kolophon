"""Befehl kolophon-betrieb: einrichten, aktualisieren, zurueck, status, entfernen.

`umschalten` und `dienst` ruft nur der Betrieb selbst auf, immer mit dem Programm aus der Kopie.
"""
import argparse
import contextlib
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

from kolophon_lokal import dienste, docker, einstellungen

from . import migration, orte, ports, programm, server_dienst, status, umgebung_dienst, verwalten, zustand
from .fehler import Abgelehnt
from .systemd import Systemd

NAME = "kolophon"


def _parser():
    ziel = argparse.ArgumentParser(add_help=False)
    ziel.add_argument("--name", default=NAME, help="Name der Dienste (Vorgabe: kolophon)")
    ziel.add_argument("--ziel", type=Path,
                      help="Ordner der Programmkopie (Vorgabe: ~/.local/share/<name>/betrieb)")
    parser = argparse.ArgumentParser(prog="kolophon-betrieb", description="Kolophon im Dauerbetrieb")
    befehle = parser.add_subparsers(dest="befehl", required=True, metavar="befehl")
    neu = befehle.add_parser("einrichten", parents=[ziel], help="Programmkopie und Dienste anlegen und starten")
    neu.add_argument("--umgebung", choices=einstellungen.UMGEBUNGEN, default="echt",
                     help="Datenbestand (Vorgabe: echt)")
    neu.add_argument("--wurzel", help="Datenordner statt data/ im Haupt-Ordner (auch: KOLOPHON_DATA)")
    neu.add_argument("--port", type=int, default=8000, help="Port des Servers an 127.0.0.1 (Vorgabe: 8000)")
    neu.add_argument("--fluechtig", action="store_true",
                     help="Dienste nur bis zum Neustart des Rechners, zum Ausprobieren")
    for name, hilfe in (("aktualisieren", "auf den neuesten Stand von main wechseln"),
                        ("zurueck", "auf den vorigen Stand wechseln"),
                        ("status", "was läuft, aus welchem Stand, und sonst warum nicht"),
                        ("entfernen", "Dienste und Programmkopie wegnehmen, die Daten bleiben")):
        befehle.add_parser(name, parents=[ziel], help=hilfe)
    intern = befehle.add_parser("umschalten", parents=[ziel])
    intern.add_argument("commit")
    dienst = befehle.add_parser("dienst", parents=[ziel])
    dienst.add_argument("dienst", choices=["umgebung", "umgebung-ende", "server"])
    return parser


def _ziel(args):
    if args.ziel:
        return args.ziel.expanduser().resolve()
    return orte.standard_ziel(args.name, os.environ)


def neue_installation(args):
    repo = einstellungen.haupt_ordner(Path(__file__).parent)
    wurzel = args.wurzel or os.environ.get("KOLOPHON_DATA") or repo / "data"
    variablen = orte.variablen_fuer_die_dienste(args.umgebung, os.environ)
    for name in ("KOLOPHON_CACHE", "KOLOPHON_CONFIG"):  # die Dienste haben ein anderes Arbeitsverzeichnis
        if name in variablen:
            variablen[name] = str(Path(variablen[name]).expanduser().resolve())
    return orte.Installation(
        ziel=_ziel(args), name=args.name, umgebung=args.umgebung, wurzel=Path(wurzel).expanduser().resolve(),
        repo=repo, port=args.port, variablen=variablen, fluechtig=args.fluechtig)


def im_weg(inst):
    """Was die Dienste gleich am Start hindern wird. Beendet wird davon nichts."""
    meldungen = []
    if not zustand.selbst_gestartet(inst):
        try:
            if umgebung_dienst.von_hand_gestartet(dienste.status(inst.lokal())):
                meldungen.append(umgebung_dienst.hinweis_von_hand(inst))
        except (docker.DockerFehler, OSError) as fehler:
            meldungen.append(str(fehler))
    if ports.lauscher(inst.port):
        meldungen.append(f"{ports.belegt_von(inst.port)} Der Server startet, sobald er frei ist.")
    return meldungen


def _delegiere(inst, commit):
    befehl = inst.programm(commit) / "betrieb" / ".venv" / "bin" / "kolophon-betrieb"
    return subprocess.run([str(befehl), "umschalten", commit, "--ziel", str(inst.ziel)]).returncode


def _melde(text):
    print(text, flush=True)


def warte_bereit(inst, frist=300):
    """True, sobald sich die Datenbank fragen lässt: Die Umgebung läuft, vom Dienst oder von Hand."""
    ende = time.monotonic() + frist
    while not zustand.bereit(inst):
        with contextlib.suppress(docker.DockerFehler, OSError):
            if not zustand.selbst_gestartet(inst) and all(z.laeuft for z in dienste.status(inst.lokal())):
                return True
        if time.monotonic() > ende:
            return False
        time.sleep(3)
    return True


def _welt():
    return verwalten.Welt(systemd=Systemd(), uv=programm.uv_aufruf, melde=_melde, pruefe=migration.hindernis,
                          im_weg=im_weg, delegiere=_delegiere, warte_bereit=warte_bereit)


def _lokal(inst, befehl):
    """kolophon-lokal aus der Programmkopie: Nur seine Umgebung enthält Spark."""
    programm_ = inst.programm(inst.aktuell) / "lokal" / ".venv" / "bin" / "kolophon-lokal"
    lauf = subprocess.run(
        [str(programm_), befehl, "--umgebung", inst.umgebung, "--wurzel", str(inst.wurzel)],
        env=os.environ | inst.variablen, stderr=subprocess.PIPE, text=True)
    if lauf.stderr:
        print(lauf.stderr, file=sys.stderr, flush=True)
    return lauf.returncode, lauf.stderr[-3000:]


def _dienst(inst, welcher):
    if welcher not in ("server", "umgebung", "umgebung-ende"):
        raise Abgelehnt(f"Unbekannter Dienst {welcher!r}.")
    os.environ.update(inst.variablen)
    if welcher == "server":
        server_dienst.starte(inst, inst.programm(inst.aktuell))
        return 1  # nur, wenn der Server nicht an die Stelle dieses Programms trat
    dienst = umgebung_dienst.Umgebungsdienst(
        inst, lokal=lambda befehl: _lokal(inst, befehl), zustaende=lambda: dienste.status(inst.lokal()),
        docker_da=umgebung_dienst.docker_da, systemd=Systemd())
    if welcher == "umgebung":
        return dienst.laufe()
    return dienst.ende()


def _ausfuehren(args):
    if args.befehl == "einrichten":
        if not shutil.which("systemctl"):
            raise Abgelehnt("Ohne systemd gibt es keinen Dauerbetrieb.")
        inst = neue_installation(args)
        _melde(f"Umgebung {inst.umgebung}, Daten in {inst.wurzel}, Programmkopie in {inst.ziel}")
        return verwalten.einrichten(inst, _welt())
    inst = orte.lade(_ziel(args))
    if inst is None or (inst.aktuell is None and args.befehl not in ("entfernen", "umschalten")):
        raise Abgelehnt(f"Nicht eingerichtet (in {_ziel(args)}): kolophon-betrieb einrichten")
    if args.befehl == "dienst":
        return _dienst(inst, args.dienst)
    if args.befehl == "umschalten":  # unter der Sperre des Aufrufers
        return verwalten.umschalten(inst, args.commit, _welt())
    if args.befehl == "status":
        text, rc = status.bericht(inst, Systemd())
        print(text)
        return rc
    return getattr(verwalten, args.befehl)(inst, _welt())


def main(argumente=None):
    args = _parser().parse_args(argumente)
    try:
        return _ausfuehren(args)
    except (Abgelehnt, einstellungen.EinstellungsFehler, docker.DockerFehler, OSError, ValueError) as fehler:
        print(fehler, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
