"""Wer auf einem Port lauscht, damit die Meldung sagt, was im Weg ist. Beendet wird nie jemand."""
import os
from pathlib import Path


def _inodes(port, proc):
    gefunden = set()
    for name in ("tcp", "tcp6"):
        try:
            zeilen = (proc / "net" / name).read_text().splitlines()[1:]
        except OSError:
            continue
        for zeile in zeilen:
            felder = zeile.split()
            if felder[3] == "0A" and int(felder[1].rsplit(":", 1)[1], 16) == port:  # 0A: lauscht
                gefunden.add(f"socket:[{felder[9]}]")
    return gefunden


def lauscher(port, proc=Path("/proc")):
    """(PID, Name) des eigenen Prozesses auf dem Port, sonst None. Fremde Konten und root sieht man nicht."""
    inodes = _inodes(port, proc)
    if not inodes:
        return None
    for ordner in proc.glob("[0-9]*"):
        try:
            for griff in (ordner / "fd").iterdir():
                if os.readlink(griff) in inodes:
                    # Nur der Name: Die Befehlszeile eines fremden Programms kann Geheimes enthalten
                    return int(ordner.name), (ordner / "comm").read_text().strip()
        except OSError:
            continue
    return None


def belegt_von(port):
    wer = lauscher(port)
    wer = f"{wer[1]} (PID {wer[0]})" if wer else "einem Programm eines anderen Kontos oder einem Container"
    return f"Port {port} ist belegt von {wer}."
