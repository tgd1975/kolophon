"""Ein Befehl für alles: starten, was fehlt, und nur das wieder beenden. Nichts davon läuft hier wirklich."""
import os
import signal
import subprocess
import sys

import pytest

from kolophon_serienscan import alles
from kolophon_serienscan.cli import main, parser

KOPF = "Umgebung echt, Daten in /erfunden\n"


def status(*wie):
    namen = ("unitycatalog", "postgres", "spark")
    return KOPF + "".join(f"  {name:<13} 127.0.0.1:{15000 + n:<6} {w}\n" for n, (name, w) in enumerate(zip(namen, wie)))


GESTOPPT = status("gestoppt", "gestoppt", "gestoppt")
LAEUFT = status("läuft", "läuft", "läuft")


def bestand(umgebung) -> dict:
    """Was der Server einer Umgebung in seinen Variablen hat."""
    zusatz, port = ("_test", "15532") if umgebung == "test" else ("", "15432")
    return {"KOLOPHON_KATALOG": f"kolophon{zusatz}", "KOLOPHON_BILDER": f"/erfunden/{umgebung}/bilder",
            "PGHOST": "127.0.0.1", "PGPORT": port, "PGDATABASE": f"kolophon{zusatz}",
            "SPARK_REMOTE": f"sc://localhost:{port[:3]}02"}


class Rechner:
    """Was läuft, welche Befehle kamen und welche Signale."""

    def __init__(self, umgebung=GESTOPPT, server=False, dienste=(), startet=True, server_startet=True,
                 name="echt", port=8000, am_port=None):
        """`am_port`: was der Nachweis am Port sieht; ohne Angabe den hier gestarteten Server."""
        self.name, self.port, self.am_port = name, port, am_port
        self.umgebung, self.server_laeuft, self.dienste = umgebung, server, set(dienste)
        self.startet, self.server_startet = startet, server_startet
        self.befehle, self.signale, self.meldungen, self.zeit = [], [], [], 0.0
        self.eigener = None

    def sieht(self, port):
        if self.am_port is not None:
            return self.am_port
        return [bestand(self.name)] if self.eigener else []

    def lauf(self, befehl, **kw):
        assert befehl[:5] == ["uv", "run", "--project", "lokal", "--frozen"]
        assert befehl[5:6] == ["kolophon-lokal"] and befehl[-2:] == ["--umgebung", self.name]
        was = " ".join(befehl[6:-2])
        if was == "status --env":  # nennt nur, was zur Umgebung gehört
            zeilen = [f"export {n}='{w}'" for n, w in bestand(self.name).items()]
            zeilen.append('export SPARK_CONNECT_AUTHENTICATE_TOKEN="$(cat /erfunden/token)"')
            return subprocess.CompletedProcess(befehl, 0, "\n".join(zeilen) + "\n", "")
        self.befehle.append(was)
        if was == "status":
            return subprocess.CompletedProcess(befehl, 0 if self.umgebung == LAEUFT else 1, self.umgebung, "")
        if was == "start":
            self.umgebung = LAEUFT if self.startet else status("läuft", "gestoppt", "gestoppt")
            return subprocess.CompletedProcess(befehl, 0 if self.startet else 2, "", "")
        self.umgebung = GESTOPPT
        return subprocess.CompletedProcess(befehl, 0, "Beendet: spark\n", "")

    def popen(self, befehl, **kw):
        assert befehl[:2] == ["bash", "-c"] and befehl[-2:] == [self.name, str(self.port)]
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

    def dienste_(self, tmp_path, genannt=False):
        return alles.Dienste(
            self.name, self.port, tmp_path / "server.log", genannt=genannt,
            umgebung_am_port=self.sieht, lauf=self.lauf, starte=self.popen,
            lauscht=lambda port: self.server_laeuft, aktiv=lambda name: name in self.dienste,
            gruppe=self.gruppe, schlafe=self.schlafe, uhr=lambda: self.zeit, melde=self.meldungen.append)


def ganz(rechner, tmp_path, genannt=False):
    dienste = rechner.dienste_(tmp_path, genannt)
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


def test_die_genannte_umgebung_und_der_port_kommen_ueberall_an(tmp_path):
    rechner = Rechner(name="test", port=8123)  # Befehle und Server prüfen beides
    ganz(rechner, tmp_path, genannt=True)
    assert rechner.befehle == ["status", "start", "server", "stop"]


@pytest.mark.parametrize("am_port", [[bestand("echt")], []], ids=["ein anderer", "nicht zu sehen"])
def test_auch_nach_dem_eigenen_start_muss_der_server_am_port_zur_genannten_umgebung_gehoeren(tmp_path, am_port):
    """Inzwischen kann ein anderer Server am selben Port gestartet sein."""
    rechner = Rechner(name="test", am_port=am_port)
    with pytest.raises(alles.StartFehler) as fehler:
        ganz(rechner, tmp_path, genannt=True)
    assert "nicht nachweislich zur Umgebung test" in str(fehler.value)
    assert rechner.befehle == ["status", "start", "server", "stop"] and rechner.signale == [signal.SIGINT]


@pytest.mark.parametrize("am_port", [[bestand("test")], [{**bestand("test"), "ANDERES": "x"}] * 2])
def test_ein_laufender_server_der_genannten_umgebung_wird_benuetzt(tmp_path, am_port):
    rechner = Rechner(name="test", server=True,
                      am_port=[{n: w for n, w in e.items() if n != "ANDERES"} for e in am_port])
    ganz(rechner, tmp_path, genannt=True)
    assert rechner.befehle == [] and rechner.server_laeuft


@pytest.mark.parametrize("am_port", [
    [bestand("echt")], [], [{}], [bestand("test"), bestand("echt")],
    [{**bestand("test"), "KOLOPHON_BILDER": "/anderswo/test/bilder"}]],
    ids=["echt", "nicht zu sehen", "kein Server von Kolophon", "zwei", "anderer Datenordner"])
def test_ohne_nachweis_wird_ein_laufender_server_nicht_benuetzt(tmp_path, am_port):
    rechner = Rechner(name="test", server=True, am_port=am_port)
    with pytest.raises(alles.StartFehler) as fehler:
        ganz(rechner, tmp_path, genannt=True)
    assert "nicht nachweislich zur Umgebung test" in str(fehler.value)
    assert rechner.befehle == [] and rechner.signale == [] and rechner.server_laeuft


def test_mit_genannter_umgebung_wird_ein_stummer_dienst_nicht_abgewartet(tmp_path):
    rechner = Rechner(name="echt", dienste={"kolophon-server"})
    with pytest.raises(alles.StartFehler) as fehler:
        ganz(rechner, tmp_path, genannt=True)
    assert "kolophon-server" in str(fehler.value) and rechner.befehle == []


def test_neben_dem_dauerbetrieb_laeuft_die_testumgebung_an_einem_eigenen_port(tmp_path):
    """Die Dienste führen den echten Bestand und sind an ihren eigenen Ports."""
    rechner = Rechner(name="test", port=8011, dienste={"kolophon-server", "kolophon-umgebung"})
    ganz(rechner, tmp_path, genannt=True)
    assert rechner.befehle == ["status", "start", "server", "stop"]


def test_welchen_bestand_ein_server_hat_steht_in_seinem_prozess():
    """Echt: ein Prozess, der lauscht, und seine Variablen."""
    programm = ("import socket, time; s = socket.socket(); s.bind(('127.0.0.1', 0)); s.listen(); "
                "print(s.getsockname()[1], flush=True); time.sleep(60)")
    umgebung = {**os.environ, **bestand("test"), "GEHEIMNIS": "nicht mitnehmen"}
    kind = subprocess.Popen([sys.executable, "-c", programm], stdout=subprocess.PIPE, text=True, env=umgebung)
    try:
        port = int(kind.stdout.readline())
        assert alles._umgebung_am_port(port) == [bestand("test")]
    finally:
        kind.kill()
        kind.wait()
    assert alles._umgebung_am_port(port) == []


def test_nach_dem_ende_des_eigenen_servers_bleibt_die_umgebung_fuer_einen_anderen(tmp_path):
    rechner = Rechner()
    dienste = rechner.dienste_(tmp_path)
    dienste.starte()
    gruppe = dienste._gruppe

    def ein_anderer_lauscht(pid, nummer):
        gruppe(pid, nummer)
        if nummer:
            dienste._lauscht = lambda port: True

    dienste._gruppe = ein_anderer_lauscht
    dienste.beende()
    assert "stop" not in rechner.befehle


def test_ein_haengender_server_wird_immer_haerter_beendet(tmp_path):
    rechner = Rechner(umgebung=LAEUFT)
    dienste = rechner.dienste_(tmp_path)
    dienste.starte()
    signale = []

    def haengt(pid, nummer):
        if not rechner.server_laeuft:
            raise ProcessLookupError
        if nummer:
            signale.append(nummer)
        if nummer == signal.SIGKILL:
            rechner.server_laeuft = False

    dienste._gruppe = haengt
    dienste.beende()
    assert signale == [signal.SIGINT, signal.SIGTERM, signal.SIGKILL]


class Merkt:
    """Statt der Dienste: was cli ihnen gibt und was es von ihnen verlangt."""

    def __init__(self, beim_start=lambda: None):
        self.gebaut, self.gerufen, self._beim_start = [], [], beim_start

    def __call__(self, umgebung, port, protokoll, **kw):
        self.gebaut.append((umgebung, port, kw))
        return self

    def starte(self):
        self._beim_start()
        raise alles.StartFehler("Nicht bereit geworden.")

    def beende(self):
        self.gerufen.append("beende")


def befehl(tmp_path, monkeypatch, dienste, *argumente) -> int:
    schluessel = tmp_path / "schluessel"
    schluessel.write_text("erfunden")
    schluessel.chmod(0o600)
    monkeypatch.setattr(alles, "Dienste", dienste)
    signale = {n: signal.getsignal(n) for n in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)}
    try:
        return main(["--alles", "--port", "0", "--daten", str(tmp_path / "daten"),
                     "--schluesseldatei", str(schluessel), *argumente])
    finally:
        for nummer, vorher in signale.items():
            signal.signal(nummer, vorher)


@pytest.mark.parametrize("argumente,erwartet", [
    ([], ("echt", 8000, {"genannt": False})),
    (["--umgebung", "echt"], ("echt", 8000, {"genannt": True})),
    (["--umgebung", "test", "--server", "http://127.0.0.1:8123"], ("test", 8123, {"genannt": True}))])
def test_umgebung_und_port_gehen_an_die_dienste(tmp_path, monkeypatch, argumente, erwartet):
    dienste = Merkt()
    assert befehl(tmp_path, monkeypatch, dienste, *argumente) == 1
    assert dienste.gebaut == [erwartet]


@pytest.mark.parametrize("nummer", [signal.SIGTERM, signal.SIGHUP])
def test_auch_ein_signal_beim_starten_raeumt_auf(tmp_path, monkeypatch, nummer):
    dienste = Merkt(lambda: signal.raise_signal(nummer))
    with pytest.raises(SystemExit):
        befehl(tmp_path, monkeypatch, dienste)
    assert dienste.gerufen == ["beende"]


def test_die_option_gibt_es_und_der_bestand_ist_waehlbar():
    argumente = parser().parse_args(["--alles"])
    assert (argumente.alles, argumente.umgebung) == (True, None)
    assert parser().parse_args(["--umgebung", "test"]).umgebung == "test"


def test_alles_gibt_es_nur_fuer_den_eigenen_rechner(tmp_path, capsys):
    assert main(["--alles", "--server", "https://anderswo.invalid", "--daten", str(tmp_path)]) == 1
    assert "eigenen Rechner" in capsys.readouterr().err


def test_scheitert_der_start_wird_trotzdem_aufgeraeumt(tmp_path, monkeypatch, capsys):
    dienste = Merkt()
    assert befehl(tmp_path, monkeypatch, dienste) == 1
    assert dienste.gerufen == ["beende"]
    assert "Nicht bereit" in capsys.readouterr().err
