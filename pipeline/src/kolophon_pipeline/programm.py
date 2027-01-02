"""Mit welchem Programmstand ein Lauf rechnet."""
import subprocess
from pathlib import Path

_REPOSITORY = Path(__file__).resolve().parents[3]


def stand() -> str | None:
    """Der Commit, mit `-dirty` bei nicht eingecheckten Änderungen. None ohne Git, etwa in Databricks."""
    try:
        ergebnis = subprocess.run(
            ["git", "-C", str(_REPOSITORY), "describe", "--always", "--dirty", "--abbrev=40", "--exclude=*"],
            capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return ergebnis.stdout.strip() or None if ergebnis.returncode == 0 else None
