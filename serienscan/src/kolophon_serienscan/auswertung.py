"""Das Protokoll der Zeitmessung (messung.py) und der Bericht daraus.

Je Tag eine Datei mit einer JSON-Zeile je aufgelegtem Buch.
"""
import json
import os
import statistics
from collections import Counter
from pathlib import Path

from .gruende import GRUENDE

_LANGSAMSTE = 5


class Messprotokoll:
    def __init__(self, ordner: Path):
        self._ordner, self._gewarnt = ordner, False

    def __call__(self, eintrag: dict) -> None:
        """Anders als ein Scan darf eine Messung verloren gehen: Ein voller Datenträger hält nichts auf."""
        try:
            self._ordner.mkdir(parents=True, exist_ok=True, mode=0o700)
            griff = os.open(self._ordner / f"{eintrag['zeit'][:10]}.jsonl",
                            os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
            with open(griff, "w", encoding="utf-8") as datei:
                datei.write(json.dumps(eintrag, ensure_ascii=False) + "\n")
        except OSError as fehler:
            if not self._gewarnt:
                print(f"Die Zeitmessung lässt sich nicht speichern ({type(fehler).__name__}).", flush=True)
            self._gewarnt = True


def _lies(datei: Path) -> list[dict]:
    eintraege = []
    for zeile in datei.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            eintraege.append(json.loads(zeile))
        except ValueError:  # beim Absturz halb geschrieben
            continue
    return eintraege


def _sek(wert: float) -> str:
    return f"{wert:.1f}".replace(".", ",") + " s"


def _tag(name: str, eintraege: list[dict]) -> list[str]:
    zeilen = [f"{name}: {len(eintraege)} aufgelegt"]
    erkannt = [e for e in eintraege if e["ergebnis"] != "nichts"]
    for art, titel in (("strichcode", "Strichcode"), ("aufdruck", "gedruckte ISBN"),
                       ("auswahl", "Auswahl zwischen ISBN"), ("issn", "Heft mit ISSN"),
                       ("reclam", "Reclam-Heft")):
        if werte := sorted(e["bis_erkannt"] for e in erkannt
                           if e["art"] == art and e["bis_erkannt"] is not None):
            zeilen.append(f"  {titel}: {len(werte)} erkannt, Mitte {_sek(statistics.median(werte))}, "
                          f"längstens {_sek(werte[-1])}")
    if ohne := sum(e["bis_erkannt"] is None for e in erkannt):
        zeilen.append(f"  erkannt, aber das Auflegen war nicht zu sehen: {ohne}")
    if nichts := [e for e in eintraege if e["ergebnis"] == "nichts"]:
        zeilen.append(f"  nicht erkannt: {len(nichts)}, zusammen {_sek(sum(e['lag'] for e in nichts))}")
    if gruende := Counter(g for e in eintraege for g in e["gruende"]):
        zeilen.append("  Woran es lag, wenn es gedauert hat:")
        zeilen += [f"    {zahl} × {GRUENDE.get(g, g)}" for g, zahl in gruende.most_common()]
    langsam = sorted((e for e in eintraege if e["gruende"]),
                     key=lambda e: e["lag"] if e["bis_erkannt"] is None else e["bis_erkannt"], reverse=True)
    if langsam:
        zeilen.append("  Am längsten:")
    for e in langsam[:_LANGSAMSTE]:
        dauer = e["lag"] if e["bis_erkannt"] is None else e["bis_erkannt"]
        ohne = {"heft": GRUENDE.get(e["art"]), "auswahl": "mehrere ISBN"}
        was = e["isbn"] or ohne.get(e["ergebnis"], "nicht erkannt")
        zeilen.append(f"    {e['zeit'][11:16]} Uhr, {_sek(dauer)}  {was}: {', '.join(GRUENDE.get(g, g) for g in e['gruende'])}")
    return zeilen


def bericht(ordner: Path) -> str:
    """Je Tag ein Absatz, der neueste zuletzt: So zeigt sich, ob eine Änderung etwas gebracht hat."""
    tage = [(d.stem, e) for d in sorted(ordner.glob("*.jsonl")) if (e := _lies(d))]
    if not tage:
        return "Noch keine Messung. Sie läuft beim Scannen von selbst mit."
    return "\n\n".join("\n".join(_tag(name, e)) for name, e in tage)
