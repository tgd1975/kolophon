"""Die CSV-Dateien, so wie ein Tabellenprogramm sie öffnet und wieder speichert."""
import csv
import io
import re
from pathlib import Path


class Zeile(dict):
    """Eine Zeile samt ihrer Herkunft, für Meldungen."""

    def __init__(self, werte: dict, datei: str, nummer: int):
        super().__init__(werte)
        self.datei, self.nummer = datei, nummer


# Nach einem Trennzeichen begänne beim Öffnen mit dem falschen Trennzeichen eine neue Zelle
_DARIN = re.compile(r"""([,;\t\r\n][\s"']*)([=+@-])""")


def entschaerft(wert: str) -> str:
    """Was aus Buch, Katalog oder KI kommt, wird nie als Formel gerechnet."""
    if wert[:1] in ("\t", "\r", "\n") or wert.lstrip()[:1] in ("=", "+", "-", "@"):
        wert = f"'{wert}"
    return _DARIN.sub(r"\1'\2", wert)


def lies(datei: Path) -> list[Zeile]:
    """Mit Strichpunkt, Beistrich oder Tabulator, in UTF-8 oder Windows-1252."""
    roh = datei.read_bytes()
    try:
        text = roh.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = roh.decode("cp1252", errors="replace")
    kopf = text.split("\n", 1)[0]
    leser = csv.DictReader(io.StringIO(text, newline=""), delimiter=max(";,\t", key=kopf.count))
    zeilen = []
    for nummer, werte in enumerate(leser, start=2):
        # Überzählige Zellen ohne Spaltenname fallen weg, fehlende sind leer
        sauber = {n: w or "" for n, w in werte.items() if n is not None}
        if any(w.strip() for w in sauber.values()):
            zeilen.append(Zeile(sauber, datei.name, nummer))
    return zeilen
