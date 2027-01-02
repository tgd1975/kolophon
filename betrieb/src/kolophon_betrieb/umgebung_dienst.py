"""Der Dienst der Umgebung: wartet auf Docker, startet über kolophon-lokal und wacht dann.

Fällt etwas aus, endet er mit einem Fehler. systemd räumt auf (`ende`), startet neu und den Server mit.
Eine Umgebung, die jemand von Hand gestartet hat, übernimmt und beendet er nicht: Er wartet, bis sie weg ist.
"""
import time

from kolophon_lokal import docker, voraussetzungen

from . import ports, units, zustand

_TAKT = 10  # Sekunden zwischen zwei Blicken auf die Dienste
_FEHLSCHLAEGE = 3  # so oft hintereinander muss etwas fehlen, ein Aussetzer genügt nicht
_RUHIG = 60  # so viele gute Blicke, dann beginnt der Abstand der Neustarts wieder von vorne
_WARTEN_HOECHSTENS = 60


def warteschritte():
    sekunden = 2
    while True:
        yield sekunden
        sekunden = min(sekunden * 2, _WARTEN_HOECHSTENS)


def von_hand_gestartet(zustaende):
    """Läuft etwas dieser Umgebung? Angehaltene Container eines früheren Laufs zählen nicht."""
    return any(z.laeuft or z.hinweis == "antwortet nicht" for z in zustaende)


def hinweis_von_hand(inst):
    return (f"Die Umgebung {inst.umgebung} läuft schon, von Hand gestartet. Sobald sie beendet ist, übernimmt der "
            f"Dienst: uv run --project lokal kolophon-lokal stop --umgebung {inst.umgebung}")


class Umgebungsdienst:
    def __init__(self, inst, *, lokal, zustaende, docker_da, schlafe=time.sleep, systemd):
        self.inst = inst
        self.lokal = lokal  # (start|stop) -> (Rückgabewert, Fehlermeldung), mit dem Programm aus der Kopie
        self.zustaende = zustaende
        self.docker_da = docker_da
        self.schlafe = schlafe
        self.systemd = systemd

    def _grund(self, text):
        zustand.setze_grund(self.inst, "umgebung", text)

    def _warte_bis_frei(self):
        schritte = warteschritte()
        while not self.docker_da():
            self._grund("Wartet auf Docker.")
            self.schlafe(next(schritte))
        if zustand.selbst_gestartet(self.inst):
            return  # Reste eines abgestürzten Laufs, `start` bringt sie in Ordnung
        schritte = warteschritte()
        while von_hand_gestartet(self.zustaende()):
            self._grund(hinweis_von_hand(self.inst))
            self.schlafe(next(schritte))

    def laufe(self):
        zustand.nicht_mehr_bereit(self.inst)
        self._warte_bis_frei()
        self._grund("Startet.")
        zustand.merke_selbst_gestartet(self.inst)  # vor dem Start: Auch ein halber wird aufgeräumt
        rc, meldung = self.lokal("start")
        if rc != 0:
            self._grund(self._mit_belegten_ports(meldung.strip() or "Der Start ist gescheitert."))
            return 1
        zustand.melde_bereit(self.inst)
        self._grund("")
        return self._wache()

    def _mit_belegten_ports(self, meldung):
        e = self.inst.lokal()
        for port in (e.spark_port, e.uc_port, e.pg_port):
            if f"Port {port} " in meldung:
                meldung += "\n" + ports.belegt_von(port)
        return meldung

    def _ausgefallen(self):
        try:
            return [f"{z.name} ({z.hinweis or 'gestoppt'})" for z in self.zustaende() if not z.laeuft]
        except (docker.DockerFehler, OSError) as fehler:
            return [str(fehler)]

    def _wache(self):
        schlecht = gut = 0
        while True:
            self.schlafe(_TAKT)
            fehlt = self._ausgefallen()
            schlecht = schlecht + 1 if fehlt else 0
            gut = 0 if fehlt else gut + 1
            if schlecht >= _FEHLSCHLAEGE:
                zustand.nicht_mehr_bereit(self.inst)
                self._grund(f"Ausgefallen: {', '.join(fehlt)}. Neustart.")
                return 1
            if gut and gut % _RUHIG == 0:
                self._setze_abstaende_zurueck()

    def _setze_abstaende_zurueck(self):
        """Nur für Dienste, die selbst schon so lange laufen: Wer gerade immer wieder abstürzt, wartet weiter."""
        seit = (time.monotonic() - _RUHIG * _TAKT) * 1_000_000
        for dienst in units.DIENSTE:
            unit = self.inst.unit(dienst)
            werte = self.systemd.zeige(unit, "ActiveState", "NRestarts", "ActiveEnterTimestampMonotonic")
            if (werte.get("ActiveState") == "active" and werte.get("NRestarts", "0") != "0"
                    and int(werte.get("ActiveEnterTimestampMonotonic") or 0) <= max(seit, 0)):
                self.systemd.rufe("reset-failed", unit)

    def ende(self):
        """Nach jedem Ende des Dienstes, auch nach einem Absturz."""
        zustand.nicht_mehr_bereit(self.inst)
        if not zustand.selbst_gestartet(self.inst):
            return 0
        rc, meldung = self.lokal("stop")
        if rc != 0:
            print(meldung, flush=True)
            return 1
        zustand.vergiss_selbst_gestartet(self.inst)
        return 0


def docker_da():
    import shutil
    return not voraussetzungen.pruefe_docker(shutil.which("docker"))
