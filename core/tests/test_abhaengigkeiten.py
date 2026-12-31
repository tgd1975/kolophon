"""core/ kennt weder die Plattform noch die Apps (Entscheidung 0002)."""
import ast
import sys
import tomllib
from pathlib import Path

KERN = Path(__file__).resolve().parents[1]
VERBOTEN = {"pyspark", "databricks", "delta", "android", "synology", "fastapi"}


def importe(datei):
    """Erste Namensteile aller Importe, auch innerhalb von Funktionen und als Zeichenkette."""
    for knoten in ast.walk(ast.parse(datei.read_text(encoding="utf-8"))):
        if isinstance(knoten, ast.Import):
            yield from (name.name.split(".")[0] for name in knoten.names)
        elif isinstance(knoten, ast.ImportFrom) and knoten.level == 0:
            yield knoten.module.split(".")[0]
        elif isinstance(knoten, ast.Call):
            funktion = getattr(knoten.func, "attr", getattr(knoten.func, "id", None))
            if funktion in ("import_module", "__import__") and knoten.args:
                if isinstance(knoten.args[0], ast.Constant):
                    yield str(knoten.args[0].value).split(".")[0]


def dateien(ordner):
    return sorted((KERN / ordner).rglob("*.py"))


def test_core_importiert_keine_plattform():
    alle = dateien("src") + dateien("tests")
    assert len(alle) > 10
    funde = {(str(d.relative_to(KERN)), n) for d in alle for n in importe(d) if n.lower() in VERBOTEN}
    assert not funde


def test_laufzeit_braucht_nur_die_standardbibliothek():
    erlaubt = sys.stdlib_module_names | {"kolophon_core"}
    fremd = {(d.name, n) for d in dateien("src") for n in importe(d) if n not in erlaubt}
    assert not fremd
    with (KERN / "pyproject.toml").open("rb") as datei:
        assert tomllib.load(datei)["project"]["dependencies"] == []


def test_die_suche_findet_verbotene_importe(tmp_path):
    probe = tmp_path / "probe.py"
    probe.write_text(
        "def f():\n    import pyspark.sql\n    from databricks import sdk\n"
        "    importlib.import_module('delta.tables')\n",
        encoding="utf-8",
    )
    assert set(importe(probe)) == {"pyspark", "databricks", "delta"}


DATEIMODULE = {"os", "io", "pathlib", "shutil", "tempfile", "glob", "sqlite3", "socket",
               "subprocess", "urllib", "http", "importlib"}
DATEIAUFRUFE = {"open", "read_text", "read_bytes", "write_text", "write_bytes"}


def dateizugriffe(datei):
    for knoten in ast.walk(ast.parse(datei.read_text(encoding="utf-8"))):
        if isinstance(knoten, ast.Call):
            name = getattr(knoten.func, "attr", getattr(knoten.func, "id", None))
            if name in DATEIAUFRUFE:
                yield name
    yield from (n for n in importe(datei) if n in DATEIMODULE)


def test_core_oeffnet_keine_dateien():
    funde = {(d.name, n) for d in dateien("src") for n in dateizugriffe(d)}
    assert not funde


def test_die_suche_findet_dateizugriffe(tmp_path):
    probe = tmp_path / "probe.py"
    probe.write_text(
        "import os\nfrom pathlib import Path\n"
        "def f(p):\n    open(p)\n    Path(p).read_text()\n    p.open()\n",
        encoding="utf-8",
    )
    assert set(dateizugriffe(probe)) == {"os", "pathlib", "open", "read_text"}
