"""Nur der Funktionstest setzt diesen Ordner in PYTHONPATH. Python lädt die Datei beim Start.

So läuft die Pipeline mit dem unveränderten Befehl aus config/server.toml, und doch antworten
nachgestellte Modelle und Kataloge. Ohne KOLOPHON_FUNKTIONSTEST passiert nichts.
"""
import os
import sys

if "KOLOPHON_FUNKTIONSTEST" in os.environ:
    try:
        try:
            import kolophon_pipeline.cli  # noqa: F401  nur die Pipeline hat sie
        except ModuleNotFoundError as fehler:
            if fehler.name != "kolophon_pipeline":
                raise
        else:
            from kolophon_lokal.funktionstest import haken_pipeline

            haken_pipeline.einrichten()
    except BaseException as fehler:
        # Python liefe sonst weiter, mit echtem Modell und echten Katalogen
        print(f"Funktionstest verweigert: {fehler}", file=sys.stderr, flush=True)
        os._exit(2)
