"""Ein fester Teil der Böden bleibt zurückgehalten, damit Prompts nicht darauf optimiert werden."""
import hashlib
import json
from collections.abc import Iterable
from pathlib import Path


def aufteilung(datei: Path, namen: Iterable[str], anteil: float) -> dict[str, bool]:
    """Je Boden, ob er zurückgehalten ist. Was einmal zugeteilt ist, steht in `datei` und bleibt.

    Neue Böden füllen den Anteil auf, in einer Reihenfolge, die nur aus dem Namen folgt.
    """
    namen = list(namen)
    bisher: dict[str, bool] = json.loads(datei.read_text(encoding="utf-8")) if datei.exists() else {}
    neu = sorted(set(namen) - set(bisher), key=lambda n: hashlib.sha256(n.encode()).hexdigest())
    fehlen = int((len(bisher) + len(neu)) * anteil + 0.5) - sum(bisher.values())
    bisher.update({name: platz < fehlen for platz, name in enumerate(neu)})
    if neu or not datei.exists():
        datei.parent.mkdir(parents=True, exist_ok=True)
        datei.write_text(json.dumps(bisher, indent=1, sort_keys=True), encoding="utf-8")
    return {name: bisher[name] for name in namen}
