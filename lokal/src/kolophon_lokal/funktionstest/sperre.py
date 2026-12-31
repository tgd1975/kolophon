"""Wann die nachgestellten Antworten greifen dürfen: nur im Funktionstest gegen die Testumgebung.

Verlangt sind zugleich der Arbeitsordner samt Marke, der Testkatalog, das Spark der Testumgebung und
Bilder innerhalb des Arbeitsordners. Ohne Abhängigkeiten.
"""
from collections.abc import Mapping
from pathlib import Path

VARIABLE = "KOLOPHON_FUNKTIONSTEST"  # Arbeitsordner des Funktionstests
MARKE = "funktionstest.marke"
KATALOG = "kolophon_test"
SPARK_PORT = 15102


class Verweigert(Exception):
    pass


def arbeitsordner(umgebung: Mapping[str, str]) -> Path | None:
    """None: kein Funktionstest, nichts tun. Passt etwas nicht, dann `Verweigert`, nie halb."""
    wert = umgebung.get(VARIABLE)
    if wert is None:
        return None
    ordner = Path(wert)
    if not (ordner.is_absolute() and (ordner / MARKE).is_file()):
        raise Verweigert("das ist kein Arbeitsordner eines Funktionstests")
    if umgebung.get("KOLOPHON_KATALOG") != KATALOG:
        raise Verweigert("das ist nicht der Testkatalog")
    port = umgebung.get("KOLOPHON_TEST_SPARK_PORT") or SPARK_PORT
    if umgebung.get("SPARK_REMOTE") != f"sc://localhost:{port}":
        raise Verweigert("das ist nicht das Spark der Testumgebung")
    return ordner.resolve()


def pruefe_wurzel(ordner: Path, wurzel: str | Path | None) -> None:
    if not wurzel or not Path(wurzel).resolve().is_relative_to(ordner):
        raise Verweigert("die Bilder liegen nicht im Arbeitsordner")
