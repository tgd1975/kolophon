"""Ein Befehl für alles: starten, was fehlt, und nur das wieder beenden. Nichts davon läuft hier wirklich."""
import signal
import subprocess

import pytest

from kolophon_serienscan import alles
from kolophon_serienscan.cli import main, parser

KOPF = "Umgebung echt, Daten in /erfunden\n"


def status(*wie):
    namen = ("unitycatalog", "postgres", "spark")
    return KOPF + "".join(f"  {name:<13} 127.0.0.1:{15000 + n:<6} {w}\n" for n, (name, w) in enumerate(zip(namen, wie)))


GESTOPPT = status("gestoppt", "gestoppt", "gestoppt")
LAEUFT = status("läuft", "läuft", "läuft")


class Rechner:
    """Was läuft, welche Befehle kamen und welche Signale."""

    def __init__(self, umgebung=GESTOPPT, server=False, dienste=(), startet=True, server_startet=True):
        self.umgebung, self.server_laeuft, self.dienste = umgebung, server, set(dienste)
        self.startet, self.server_startet = startet, server_startet
        self.befehle, self.signale, self.meldungen, self.zeit = [], [], [], 0.0
        self.eigener = None

    def lauf(self, befehl, **kw):
        assert befehl[:5] == ["uv", "run", "--project", "lokal", "--frozen"]
        assert befehl[5:6] == ["kolophon-lokal"] and befehl[-2:] == ["--umgebung", "echt"]
        was = befehl[6]
        self.befehle.append(was)
        if was == "status":
            return subprocess.CompletedProcess(befehl, 0 if self.umgebung == LAEUFT else 1, self.umgebung, "")
        if was == "start":
            self.umgebung = LAEUFT if self.startet else status("läuft", "gestoppt", "gestoppt")
            return subprocess.CompletedProcess(befehl, 0 if self.startet else 2, "", "")
        self.umgebung = GESTOPPT
        return subprocess.CompletedProcess(befehl, 0, "Beendet: spark\n", "")

    def popen(self, befehl, **kw):
        assert befehl[:2] == ["bash", "-c"] and befehl[-2:] == ["echt", "8000"]
        assert "kolophon-server start --anmeldung geraeteschluessel" in befehl[2]
        assert kw["start_new_session"] is True
        assert "KOLOPHON_GERAETESCHLUESSEL" not in kw["env"]
        self.befehle.append("server")
        self.server_laeuft = self.server_startet
        rechner = self

        class Prozess:
            pid = 4242

            def poll(self):
                return None if rechner.server_laeuft else 1

        self.eigener = Prozess()
        return self.eigener

    def gruppe(self, pid, nummer):
        assert pid == 4242
        if not self.server_laeuft:
            raise ProcessLookupError
        if nummer:
            self.signale.append(nummer)
            self.server_laeuft = False

    def schlafe(self, sekunden):
        self.zeit += sekunden
        if "kolophon-server" in self.dienste and self.zeit > 3:
            self.server_laeuft = True

    def dienste_(self, tmp_path):
        return alles.Dienste(
            "echt", 8000, tmp_path / "server.log", lauf=self.lauf, starte=self.popen,
            lauscht=lambda port: self.server_laeuft, aktiv=lambda name: name in self.dienste,
            gruppe=self.gruppe, schlafe=self.schlafe, uhr=lambda: self.zeit, melde=self.meldungen.append)


def ganz(rechner, tmp_path):
    dienste = rechner.dienste_(tmp_path)
    try:
        dienste.starte()
    finally:
        dienste.beende()


def test_alles_steht_still_alles_wird_gestartet_und_beendet(tmp_path):
    rechner = Rechner()
    ganz(rechner, tmp_path)
    assert rechner.befehle == ["status", "start", "server", "stop"]
    assert rechner.signale == [signal.SIGINT]  # wie Strg+C
    assert (tmp_path / "server.log").stat().st_mode & 0o777 == 0o600


def test_ein_laufender_server_wird_nur_benuetzt(tmp_path):
    rechner = Rechner(umgebung=LAEUFT, server=True)
    ganz(rechner, tmp_path)
    assert rechner.befehle == [] and rechner.signale == [] and rechner.server_laeuft


def test_eine_laufende_umgebung_bleibt(tmp_path):
    rechner = Rechner(umgebung=LAEUFT)
    ganz(rechner, tmp_path)
    assert rechner.befehle == ["status", "server"] and rechner.signale == [signal.SIGINT]


@pytest.mark.parametrize("zustand", [
    status("läuft", "gestoppt", "gestoppt"), status("antwortet nicht", "gestoppt", "gestoppt"),
    status("gestoppt", "gestoppt", "fremder Container"), "ganz andere Ausgabe\n"])
def test_was_schon_teilweise_lief_wird_nicht_beendet(tmp_path, zustand):
    rechner = Rechner(umgebung=zustand)
    ganz(rechner, tmp_path)
    assert rechner.befehle == ["status", "start", "server"]


def test_angehaltene_container_zaehlen_nicht_als_laufend(tmp_path):
    rechner = Rechner(umgebung=status("Container angehalten", "Container angehalten", "gestoppt"))
    ganz(rechner, tmp_path)
    assert rechner.befehle == ["status", "start", "server", "stop"]


def test_der_dienst_des_dauerbetriebs_wird_abgewartet_und_nie_beendet(tmp_path):
    rechner = Rechner(dienste={"kolophon-server", "kolophon-umgebung"})
    ganz(rechner, tmp_path)
    assert rechner.befehle == [] and rechner.signale == [] and rechner.server_laeuft


def test_gehoert_die_umgebung_dem_dauerbetrieb_startet_nur_der_server(tmp_path):
    rechner = Rechner(umgebung=LAEUFT, dienste={"kolophon-umgebung"})
    ganz(rechner, tmp_path)
    assert rechner.befehle == ["status", "server"]


def test_scheitert_der_server_bleibt_nichts_eigenes_zurueck(tmp_path):
    rechner = Rechner(server_startet=False)
    with pytest.raises(alles.StartFehler) as fehler:
        ganz(rechner, tmp_path)
    assert "server.log" in str(fehler.value)
    assert rechner.befehle == ["status", "start", "server", "stop"]


def test_ein_halber_start_wird_aufgeraeumt(tmp_path):
    rechner = Rechner(startet=False)
    with pytest.raises(alles.StartFehler):
        ganz(rechner, tmp_path)
    assert rechner.befehle == ["status", "start", "stop"]


def test_eine_ausgabe_die_wirft_haelt_das_aufraeumen_nicht_auf(tmp_path):
    """Nach dem Schließen des Terminals wirft jede Ausgabe."""
    rechner = Rechner()
    dienste = rechner.dienste_(tmp_path)
    dienste.starte()

    def weg(text):
        raise OSError(5, "Input/output error")

    dienste._melde = weg
    dienste.beende()
    assert rechner.signale == [signal.SIGINT] and rechner.befehle[-1] == "stop"


def test_die_option_gibt_es_und_der_bestand_ist_waehlbar():
    argumente = parser().parse_args(["--alles"])
    assert (argumente.alles, argumente.umgebung) == (True, "echt")
    assert parser().parse_args(["--umgebung", "test"]).umgebung == "test"


def test_alles_gibt_es_nur_fuer_den_eigenen_rechner(tmp_path, capsys):
    assert main(["--alles", "--server", "https://anderswo.invalid", "--daten", str(tmp_path)]) == 1
    assert "eigenen Rechner" in capsys.readouterr().err


def test_scheitert_der_start_wird_trotzdem_aufgeraeumt(tmp_path, monkeypatch, capsys):
    schluessel = tmp_path / "schluessel"
    schluessel.write_text("erfunden")
    schluessel.chmod(0o600)
    gerufen = []

    class Scheitert:
        def __init__(self, *args):
            pass

        def starte(self):
            raise alles.StartFehler("Nicht bereit geworden.")

        def beende(self):
            gerufen.append("beende")

    monkeypatch.setattr(alles, "Dienste", Scheitert)
    signale = {n: signal.getsignal(n) for n in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)}
    try:
        assert main(["--alles", "--port", "0", "--daten", str(tmp_path / "daten"),
                     "--schluesseldatei", str(schluessel)]) == 1
    finally:
        for nummer, vorher in signale.items():
            signal.signal(nummer, vorher)
    assert gerufen == ["beende"]
    assert "Nicht bereit" in capsys.readouterr().err
