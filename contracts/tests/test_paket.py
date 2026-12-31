"""Das gebaute Paket bringt die Schemas mit; die anderen Tests sehen nur den Quellbaum."""

import subprocess
import zipfile
from pathlib import Path

PROJEKT = Path(__file__).resolve().parents[1]


def test_wheel_enthaelt_alle_schemas(tmp_path):
    # ohne --wheel: erst sdist, daraus das Wheel, so sind beide Listen in pyproject.toml geprüft
    subprocess.run(["uv", "build", "--quiet", "--out-dir", str(tmp_path), str(PROJEKT)], check=True)
    (wheel,) = tmp_path.glob("*.whl")
    with zipfile.ZipFile(wheel) as paket:
        enthalten = set(paket.namelist())
    quellen = {
        pfad.relative_to(PROJEKT)
        for muster in ("**/*.schema.json", "api/*", "tabellen/*.json")
        for pfad in PROJEKT.glob(muster)
    }
    soll = {f"kolophon_contracts/daten/{p.as_posix()}" for p in quellen if p.parts[0] not in {".venv", "beispiele"}}
    assert len(soll) > 30
    assert soll <= enthalten, sorted(soll - enthalten)
