"""Schmale Hülle um `systemctl --user`."""
import os
import subprocess
from pathlib import Path

from .fehler import Abgelehnt


def _ausfuehren(argumente):
    try:
        return subprocess.run(argumente, capture_output=True, text=True)
    except OSError as fehler:
        return subprocess.CompletedProcess(argumente, 127, "", str(fehler))


class Systemd:
    def __init__(self, ausfuehren=_ausfuehren, ordner: Path | None = None):
        self.ausfuehren = ausfuehren
        self._ordner = ordner

    def ordner(self, fluechtig):
        """Dort sucht systemd Dienstdateien des Benutzers. Flüchtige verschwinden beim Neustart des Rechners."""
        if self._ordner:
            return self._ordner
        if fluechtig:
            return Path(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}") / "systemd" / "user"
        return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "systemd" / "user"

    def rufe(self, *argumente):
        return self.ausfuehren(["systemctl", "--user", *argumente])

    def muss(self, *argumente):
        lauf = self.rufe(*argumente)
        if lauf.returncode != 0:
            raise Abgelehnt(f"systemctl --user {' '.join(argumente)}: {lauf.stderr.strip() or 'gescheitert'}")
        return lauf.stdout

    def zeige(self, unit, *eigenschaften):
        aus = self.rufe("show", *(f"--property={e}" for e in eigenschaften), unit).stdout
        return dict(zeile.split("=", 1) for zeile in aus.splitlines() if "=" in zeile)

    def aktiv(self, unit):
        return self.zeige(unit, "ActiveState").get("ActiveState") in ("active", "activating", "reloading")
