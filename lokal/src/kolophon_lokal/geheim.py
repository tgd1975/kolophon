"""Zufällige Geheimnisse in Dateien, die nur der Aufrufer lesen kann."""
import os
import secrets

MINDESTLAENGE = 16


def schreibe(datei, inhalt):
    """Erst daneben schreiben, dann umbenennen: Ein Abbruch hinterlässt keine halbe Datei."""
    datei.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    neu = datei.with_name(datei.name + ".neu")
    with os.fdopen(os.open(neu, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
        os.fchmod(f.fileno(), 0o600)
        f.write(inhalt)
    neu.replace(datei)


def stelle_bereit(datei):
    """Liest das Geheimnis; beim ersten Mal wird es erzeugt und bleibt dann."""
    if not datei.exists():
        schreibe(datei, secrets.token_urlsafe(32))
    datei.chmod(0o600)
    inhalt = datei.read_text()
    if len(inhalt.strip()) < MINDESTLAENGE:
        raise ValueError(f"{datei} ist leer oder zu kurz. Aus der Sicherung zurückholen oder löschen.")
    return inhalt
