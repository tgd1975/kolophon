"""Merkt sich selbst gestartete Prozesse und beendet nur genau diese.

Eine Prozesskennung allein genügt nicht: Sie kann neu vergeben sein. Geprüft werden deshalb auch
Startzeit, Neustart des Rechners und ein Kennwort in der Befehlszeile.
"""
import json
import os
import signal
import time
from pathlib import Path


def _status(pid):
    """(Zustand, Startzeit) aus /proc oder None."""
    try:
        felder = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
    except OSError:
        return None
    return felder[0], int(felder[19])


def _boot():
    return Path("/proc/sys/kernel/random/boot_id").read_text().strip()


def merke(datei, pid, kennung):
    datei.parent.mkdir(parents=True, exist_ok=True)
    datei.write_text(json.dumps({"pid": pid, "startzeit": _status(pid)[1], "boot": _boot(), "kennung": kennung}))


def laufend(datei):
    """Prozesskennung, falls der gemerkte Prozess noch derselbe ist und läuft, sonst None."""
    try:
        daten = json.loads(Path(datei).read_text())
        pid = daten["pid"]
        befehl = Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")
    except (OSError, ValueError, KeyError):
        return None
    status = _status(pid)
    if not status or status[0] == "Z" or status[1] != daten.get("startzeit") or daten.get("boot") != _boot():
        return None
    return pid if daten.get("kennung", "").encode() in befehl else None


def beende(datei, frist=30):
    """Beendet den gemerkten Prozess samt seiner Gruppe. False, wenn nichts Eigenes lief."""
    pid = laufend(datei)
    if pid is None:
        Path(datei).unlink(missing_ok=True)
        return False
    for zeichen in (signal.SIGTERM, signal.SIGKILL):
        try:
            if os.getpgid(pid) == pid:
                os.killpg(pid, zeichen)
            else:
                os.kill(pid, zeichen)
        except ProcessLookupError:
            break  # inzwischen von selbst beendet
        ende = time.monotonic() + frist
        while time.monotonic() < ende and laufend(datei) == pid:
            time.sleep(0.1)
        if laufend(datei) != pid:
            break
    Path(datei).unlink(missing_ok=True)
    return True
