"""Gesamtlauf als Funktionstest für Phase 1, ohne Handgriffe.

    uv run --project server --frozen python -m kolophon_lokal.funktionstest

Künstliche Bilder, echter Server, echtes Spark, Unity Catalog und PostgreSQL in der Testumgebung;
Modell und Kataloge nachgestellt. Die Testumgebung muss gestoppt sein, `echt` bleibt unberührt.
Exit 0 nur, wenn jedes Kriterium bestanden ist. Anleitung für Handy und Regal: docs/funktionstest.md.
"""
import argparse
import shutil
import signal
import sys
import traceback
from datetime import datetime
from pathlib import Path

from . import aufnehmen, daten, sperre, umziehen, verkaufen
from .ablauf import Test
from .pruefung import Pruefung
from .server import Server
from .umgebung import REPOSITORY, Umgebung

_AUFRUF = "uv run --project server --frozen python -m kolophon_lokal.funktionstest"


def _ablauf(t: Test) -> None:
    aufnehmen.einrichten(t)
    aufnehmen.netzausfall(t)

    def rest():
        aufnehmen.zweite_sammlung(t)
        aufnehmen.einzelnes_buch(t)

    t.laeufe_gut("isbn", t.nach_dem_anstoss(rest), "Aufnahmen")
    aufnehmen.fotos_pruefen(t)
    t.gemerkt["zweite"] = t.abbild(daten.ZWEITE)
    t.laeufe_gut("isbn", t.nach_dem_anstoss(lambda: verkaufen.barcode_und_korrektur(t)), "Barcodes")
    verkaufen.isbn_liste(t)
    verkaufen.vormerken(t)
    verkaufen.pakete(t)
    verkaufen.zweiter_lauf(t)
    verkaufen.zweite_pruefen(t)
    aufnehmen.befehl_pruefen(t)
    umziehen.sichern(t)
    umziehen.ohne_spark(t)
    umziehen.einspielen(t)


def _aufraeumen(t: Test, umgebungen: list[Umgebung]) -> None:
    """Nur selbst Gestartetes, auch nach einem Abbruch. Ein Fehler hier verdeckt nicht den ersten."""
    t.melde("Aufräumen")
    (t.ordner / "halt").unlink(missing_ok=True)
    for schritt in (t.server.aufraeumen, t.trenne_spark,
                    *(lambda u=u: u.lokal("stop") for u in umgebungen)):
        try:
            schritt()
        except Exception as fehler:
            t.melde(f"Beim Aufräumen: {fehler}")


def main(argumente=None) -> int:
    parser = argparse.ArgumentParser(prog="python -m kolophon_lokal.funktionstest",
                                     description="Gesamtlauf als Funktionstest für Phase 1")
    parser.add_argument("--ordner", type=Path, help="für die Arbeitsordner; Vorgabe: "
                                                    "~/.cache/kolophon/funktionstest")
    parser.add_argument("--behalten", action="store_true",
                        help="den Arbeitsordner auch nach Erfolg behalten")
    args = parser.parse_args(argumente)
    try:
        import kolophon_server  # noqa: F401
    except ModuleNotFoundError:
        print(f"Bitte so starten, vom Repository aus: {_AUFRUF}", file=sys.stderr)
        return 2

    basis = args.ordner or Path.home() / ".cache" / "kolophon" / "funktionstest"
    ordner = basis.resolve() / f"{datetime.now():%Y%m%d-%H%M%S}"
    ordner.mkdir(parents=True, mode=0o700)
    (ordner / sperre.MARKE).touch()
    umgebung = Umgebung(ordner, "a")
    if belegt := umgebung.belegte_ports():
        print(f"Auf den Ports der Testumgebung läuft schon etwas ({', '.join(map(str, belegt))}). "
              "Zuerst: uv run --project lokal kolophon-lokal stop", file=sys.stderr)
        (ordner / sperre.MARKE).unlink()
        ordner.rmdir()
        return 2

    signal.signal(signal.SIGTERM, signal.default_int_handler)  # auch dann wird aufgeräumt
    pruefung = Pruefung(lambda text: print(text, flush=True))
    t = Test(ordner, pruefung, umgebung, Server(ordner))
    t.melde(f"Funktionstest, rund 25 Minuten. Arbeitsordner: {ordner}")
    daten.erzeuge(ordner)
    try:
        _ablauf(t)
    except (Exception, KeyboardInterrupt):
        traceback.print_exc()
        t.melde("Abgebrochen; was nicht geprüft ist, gilt als nicht bestanden.")
    finally:
        _aufraeumen(t, [umgebung] if t.umgebung is umgebung else [t.umgebung, umgebung])

    print()
    print(pruefung.bericht())
    print()
    t.melde("Alles bestanden." if pruefung.alles() else "Nicht alles bestanden.")
    print(f"Weiter mit echtem Handy und echtem Regal: {REPOSITORY / 'docs' / 'funktionstest.md'}")
    if pruefung.alles() and not args.behalten:
        shutil.rmtree(ordner, ignore_errors=True)
        if ordner.exists():
            print(f"Nicht alles ließ sich löschen: {ordner}")
    else:
        print(f"Arbeitsordner mit server.log, pipeline.log und befehle.log: {ordner}")
    return 0 if pruefung.alles() else 1


if __name__ == "__main__":
    sys.exit(main())
