"""Kleine Dateien, über die Dienste einander und `status` etwas sagen. Alle unter `<ziel>/laufzeit/`."""
import os
from pathlib import Path

from kolophon_lokal import prozess


def _datei(inst, name):
    inst.laufzeit.mkdir(parents=True, exist_ok=True)
    return inst.laufzeit / name


def setze_grund(inst, dienst, text):
    """Warum ein Dienst noch nicht läuft. Leer: Es gibt nichts zu sagen."""
    datei = _datei(inst, f"{dienst}.grund")
    if text != grund(inst, dienst):
        datei.write_text(text)
        if text:
            print(text, flush=True)  # auch ins Journal, einmal je Änderung


def grund(inst, dienst):
    try:
        return (inst.laufzeit / f"{dienst}.grund").read_text()
    except OSError:
        return ""


def melde_bereit(inst):
    """Gilt, solange der meldende Prozess lebt."""
    prozess.merke(_datei(inst, "bereit"), os.getpid(), Path(f"/proc/{os.getpid()}/cmdline").read_bytes()
                  .split(b"\0")[0].decode())


def nicht_mehr_bereit(inst):
    (inst.laufzeit / "bereit").unlink(missing_ok=True)


def bereit(inst):
    return prozess.laufend(inst.laufzeit / "bereit") is not None


def _boot():
    return Path("/proc/sys/kernel/random/boot_id").read_text().strip()


def merke_selbst_gestartet(inst):
    _datei(inst, "eigen").write_text(_boot())


def vergiss_selbst_gestartet(inst):
    (inst.laufzeit / "eigen").unlink(missing_ok=True)


def selbst_gestartet(inst):
    """Hat der Dienst die laufende Umgebung gestartet? Nach einem Neustart des Rechners nicht mehr."""
    try:
        return (inst.laufzeit / "eigen").read_text() == _boot()
    except OSError:
        return False
