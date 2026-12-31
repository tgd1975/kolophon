"""Zufällige Geheimnisse in Dateien, die nur der Aufrufer lesen kann."""
import os
import secrets


def schreibe(datei, inhalt):
    datei.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with os.fdopen(os.open(datei, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
        os.fchmod(f.fileno(), 0o600)
        f.write(inhalt)


def stelle_bereit(datei):
    """Liest das Geheimnis; beim ersten Mal wird es erzeugt und bleibt dann."""
    if not datei.exists():
        schreibe(datei, secrets.token_urlsafe(32))
    return datei.read_text()
