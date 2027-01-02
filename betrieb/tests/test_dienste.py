"""Der ganze Weg mit echtem systemd, Docker, Java und uv, nie im echten Bestand.

Eigen ist alles: Dienstname mit Zusatz, flüchtige Dienstdateien, Datenordner, Ports, Konfigurationsordner (also kein
Schlüssel für Mistral) und ein eigener Ursprung, dessen main der letzte Commit dieses Verzeichnisses ist. Die
Testumgebung muss gestoppt sein. Am Ende ist alles wieder weg, auch nach einem Fehlschlag.
"""
import json
import os
import shutil
import signal
import socket
import subprocess
import time
from pathlib import Path

import pytest
from conftest import GIT, erlaubte_umgebung, git
from kolophon_lokal import dienste, einstellungen

pytestmark = pytest.mark.dienste

REPOSITORY = Path(__file__).resolve().parents[2]
NAME = f"kolophon-probe-{os.getpid()}"
# Neben dem Cache-Ordner, nicht darin: Programmkopie und Zwischenablage müssen getrennte Ordner sein
BASIS = Path.home() / ".cache" / "kolophon-betrieb-tests" / str(os.getpid())
UMGEBUNG = f"{NAME}-umgebung.service"
SERVER = f"{NAME}-server.service"


def _freie_ports(anzahl):
    steckdosen = [socket.socket() for _ in range(anzahl)]
    for s in steckdosen:
        s.bind(("127.0.0.1", 0))
    ports = [s.getsockname()[1] for s in steckdosen]
    for s in steckdosen:
        s.close()
    return ports


class Umgebung(dict):
    """pytest druckt bei einem Fehlschlag die Argumente jeder Funktion mit, nie die Werte einer Umgebung."""

    def __repr__(self):
        return "<Umgebung>"


def _lauf(befehl, env=None, pruefe=True, frist=900, leise=False):
    lauf = subprocess.run([str(t) for t in befehl], env=env, capture_output=True, text=True, timeout=frist)
    ausgabe = lauf.stdout + lauf.stderr
    print(f"$ {' '.join(str(t) for t in befehl[-6:])}  -> {lauf.returncode}\n{'' if leise else ausgabe}", flush=True)
    assert not pruefe or lauf.returncode == 0, ausgabe
    return lauf.returncode, ausgabe


def _systemctl(*argumente, pruefe=True):
    return _lauf(["systemctl", "--user", *argumente], pruefe=pruefe)[1]


def _befehlszeilen(*units):
    """Nur die Prozesse der eigenen Dienste."""
    zeilen = []
    for unit in units:
        gruppe = _wert(unit, "ControlGroup")
        for pid in (Path("/sys/fs/cgroup") / gruppe.lstrip("/") / "cgroup.procs").read_text().split():
            try:
                zeilen.append(Path(f"/proc/{pid}/cmdline").read_bytes().replace(b"\0", b" ").decode(errors="replace"))
            except OSError:
                continue  # inzwischen beendet
    return "\n".join(zeilen)


def _wert(unit, eigenschaft):
    return _systemctl("show", f"--property={eigenschaft}", "--value", unit).strip()


def _warte(was, bedingung, frist=600):
    ende = time.monotonic() + frist
    while time.monotonic() < ende:
        if ergebnis := bedingung():
            print(f"{time.strftime('%H:%M:%S')} {was}", flush=True)
            return ergebnis
        time.sleep(3)
    journal = _lauf(["journalctl", "--user", "-u", UMGEBUNG, "-u", SERVER, "-n", "60", "-o", "cat", "--no-pager"],
                    pruefe=False)[1]
    pytest.fail(f"Nicht eingetreten: {was}\n{journal}")


class Lage:
    def __init__(self):
        spark, uc, pg, self.port = _freie_ports(4)
        self.env = Umgebung(erlaubte_umgebung() | GIT | {
            "KOLOPHON_CONFIG": str(BASIS / "konfig"), "KOLOPHON_TEST_SPARK_PORT": str(spark),
            "KOLOPHON_TEST_UC_PORT": str(uc), "KOLOPHON_TEST_PG_PORT": str(pg)})
        self.ursprung, self.haupt, self.ziel = BASIS / "ursprung", BASIS / "haupt", BASIS / "betrieb"
        self.wurzel = self.haupt / "data"
        self.e = einstellungen.lade("test", self.env, wurzel=self.wurzel)

    def betrieb(self, *argumente, pruefe=True):
        return _lauf([self.haupt / "betrieb" / ".venv" / "bin" / "kolophon-betrieb", *argumente,
                      "--ziel", self.ziel], self.env, pruefe)

    def laeuft(self):
        return self.betrieb("status", pruefe=False)[0] == 0

    def stand(self):
        return json.loads((self.ziel / "betrieb.json").read_text())

    def spark_pid(self):
        try:
            return json.loads(self.e.spark_pidfile.read_text())["pid"]
        except OSError:
            return None

    def server(self, *argumente):
        """Das Programm aus der Kopie, mit der Umgebung, die auch der Dienst hat."""
        programm = self.ziel / "aktuell" / "server" / ".venv" / "bin" / "kolophon-server"
        konfig = self.ziel / "server.toml"
        vorweg = ["--konfig", konfig] if konfig.exists() else []
        return _lauf([programm, *vorweg, *argumente], Umgebung(self.env | self.e.umgebungsvariablen()))[1]

    def neuer_stand(self, betreff, dateien):
        for name, inhalt in dateien.items():
            (self.ursprung / name).write_text(inhalt)
        _git = ["git", "-C", self.ursprung]
        _lauf([*_git, "add", *dateien], self.env)
        _lauf([*_git, "commit", "-q", "-m", betreff], self.env)
        return git(self.ursprung, "rev-parse", "HEAD")


def _raeume_weg(lage):
    ordner = Path(os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")) / "systemd" / "user"
    if (lage.ziel / "betrieb.json").exists():
        lage.betrieb("entfernen", pruefe=False)
    if any((ordner / n).exists() for n in (UMGEBUNG, SERVER)):
        _systemctl("disable", "--runtime", "--now", SERVER, UMGEBUNG, pruefe=False)
        for name in (SERVER, UMGEBUNG):
            (ordner / name).unlink(missing_ok=True)
        _systemctl("daemon-reload", pruefe=False)
    dienste.stop(lage.e)
    shutil.rmtree(BASIS, ignore_errors=True)


@pytest.fixture(scope="module")
def lage():
    e = einstellungen.lade("test", {})
    belegt = [z.name for z in dienste.status(einstellungen.lade("test")) if z.laeuft]
    assert not belegt, f"Die Testumgebung läuft schon ({e.umgebung}): {belegt}"
    BASIS.mkdir(parents=True)
    lage = Lage()
    try:
        _lauf(["git", "clone", "-q", "--bare", "--no-local", REPOSITORY, BASIS / "leer.git"], lage.env)
        _lauf(["git", "clone", "-q", BASIS / "leer.git", lage.ursprung], lage.env)
        _lauf(["git", "-C", lage.ursprung, "checkout", "-q", "-B", "main",
               git(REPOSITORY, "rev-parse", "HEAD")], lage.env)
        _lauf(["git", "clone", "-q", lage.ursprung, lage.haupt], lage.env)
        _lauf(["uv", "sync", "--project", lage.haupt / "betrieb", "--frozen"], lage.env)
        yield lage
    finally:
        _raeume_weg(lage)


def test_dauerbetrieb(lage):
    erster = git(lage.ursprung, "rev-parse", "HEAD")
    _, text = lage.betrieb("einrichten", "--name", NAME, "--umgebung", "test", "--port", lage.port, "--fluechtig")
    assert lage.stand()["aktuell"] == erster
    # Am Ende sagt `einrichten` selbst, was bei der leeren Datenbank zu tun ist
    assert "kolophon-server migrieren" in text and "kolophon-sicherung" not in text

    # Frische Datenbank: Der Server startet nicht, status sagt warum
    _warte("Umgebung läuft", lambda: any(UMGEBUNG in z and z.rstrip().endswith("läuft")
                                         for z in lage.betrieb("status", pruefe=False)[1].splitlines()))
    _warte("status nennt die Migration", lambda: "migrieren" in lage.betrieb("status", pruefe=False)[1], 120)
    lage.server("migrieren")
    _warte("beide Dienste laufen", lage.laeuft)
    beginn = time.monotonic()
    text = lage.betrieb("status")[1]
    print(f"status dauert {time.monotonic() - beginn:.0f} s", flush=True)
    assert erster[:7] in text and "fehlt (MISTRAL_API_KEY" in text

    # Die Dienste behalten ihre Prozesse: Spark und Server liegen in ihren Gruppen
    server_pid = int(_wert(SERVER, "MainPID"))
    assert SERVER in Path(f"/proc/{server_pid}/cgroup").read_text()
    assert UMGEBUNG in Path(f"/proc/{lage.spark_pid()}/cgroup").read_text()

    # Die Pipeline läuft direkt aus ihrer Umgebung und protokolliert
    assert "nicht gelungen" not in lage.server("sammlung-anlegen", "probe", "--name", "Probe",
                                                "--zweck", "aufloesen")
    assert lage.laeuft()  # auch mit den Tabellen der Sammlung steht nichts an
    assert (lage.wurzel / "test" / "bilder" / "probe" / "stand.json").exists()
    assert (lage.e.logs / "pipeline.log").stat().st_size > 0

    # Keine Zugangsdaten in Dienstdateien, Befehlszeilen, Konfiguration und Journal. Verglichen wird mit Namen der
    # Fundorte, damit ein Fehlschlag weder Geheimnis noch Text druckt
    orte = {
        "Journal": _lauf(["journalctl", "--user", "-u", UMGEBUNG, "-u", SERVER, "-o", "cat", "--no-pager"],
                         leise=True)[1],
        "Dienstdateien": _lauf(["systemctl", "--user", "cat", UMGEBUNG, SERVER], leise=True)[1],
        "server.toml": (lage.ziel / "server.toml").read_text(),
        "betrieb.json": (lage.ziel / "betrieb.json").read_text(),
        "Befehlszeilen": _befehlszeilen(UMGEBUNG, SERVER),
    }
    assert "kolophon-server" in orte["Befehlszeilen"] and "java" in orte["Befehlszeilen"]
    for datei in (lage.e.spark_tokendatei, lage.e.pg_passwortdatei):
        fundorte = [name for name, text in orte.items() if datei.read_text() in text]
        assert not fundorte, f"{datei.name} steht in: {fundorte}"

    # Ein zweiter Aufruf ändert nichts
    vorher = (int(_wert(SERVER, "MainPID")), lage.spark_pid(), _systemctl("cat", UMGEBUNG, SERVER))
    lage.betrieb("einrichten", "--name", NAME, "--umgebung", "test", "--port", lage.port, "--fluechtig")
    time.sleep(15)
    assert (int(_wert(SERVER, "MainPID")), lage.spark_pid(), _systemctl("cat", UMGEBUNG, SERVER)) == vorher

    # Spark stürzt ab: Umgebung und Server kommen neu
    alter_spark, alter_server = lage.spark_pid(), int(_wert(SERVER, "MainPID"))
    os.kill(alter_spark, signal.SIGKILL)
    _warte("nach Absturz von Spark läuft alles wieder",
           lambda: lage.spark_pid() not in (None, alter_spark) and lage.laeuft()
           and int(_wert(SERVER, "MainPID")) != alter_server)

    # Der Server stürzt ab: Er kommt neu, Spark bleibt
    spark, alter_server = lage.spark_pid(), int(_wert(SERVER, "MainPID"))
    os.kill(alter_server, signal.SIGKILL)
    _warte("nach Absturz des Servers läuft er wieder",
           lambda: int(_wert(SERVER, "MainPID")) not in (0, alter_server) and lage.laeuft())
    assert lage.spark_pid() == spark

    # Ein fremdes Programm auf dem Port: Es wird genannt, nicht beendet
    _systemctl("stop", SERVER)
    with socket.socket() as fremd:
        fremd.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        fremd.bind(("127.0.0.1", lage.port))
        fremd.listen()
        _systemctl("start", SERVER)
        _warte("status nennt den belegten Port",
               lambda: f"Port {lage.port} ist belegt" in lage.betrieb("status", pruefe=False)[1], 60)
        assert f"PID {os.getpid()}" in lage.betrieb("status", pruefe=False)[1]
    _warte("der Server übernimmt den freien Port", lage.laeuft)

    # Eine von Hand gestartete Umgebung wird weder übernommen noch beendet
    lokal = [lage.haupt / "betrieb" / ".venv" / "bin" / "python", "-c",
             "import sys; from kolophon_lokal.cli import main; sys.exit(main())"]
    _systemctl("stop", UMGEBUNG)
    assert _wert(SERVER, "ActiveState") == "inactive" and lage.spark_pid() is None
    hand = [lage.ziel / "aktuell" / "lokal" / ".venv" / "bin" / "kolophon-lokal"]
    _lauf([*hand, "start", "--wurzel", lage.wurzel], lage.env)
    von_hand = lage.spark_pid()
    _systemctl("start", "--no-block", UMGEBUNG, SERVER)
    _warte("status sagt: von Hand gestartet",
           lambda: "von Hand" in lage.betrieb("status", pruefe=False)[1], 60)
    assert lage.spark_pid() == von_hand
    _systemctl("stop", SERVER, UMGEBUNG)
    assert lage.spark_pid() == von_hand and Path(f"/proc/{von_hand}").exists()
    _systemctl("start", "--no-block", UMGEBUNG, SERVER)
    _lauf([*lokal, "stop", "--wurzel", lage.wurzel], lage.env)
    _warte("der Dienst übernimmt", lage.laeuft)

    # Zweigwechsel im Arbeitsordner ändert nichts, aktualisieren wechselt, zurueck geht zurück
    zweiter = lage.neuer_stand("zweiter Stand", {"marke.txt": "zwei\n"})
    git(lage.haupt, "switch", "-q", "-c", "anderer-zweig")
    assert lage.stand()["aktuell"] == erster
    lage.betrieb("aktualisieren")
    assert (lage.stand()["aktuell"], lage.stand()["voriger"]) == (zweiter, erster)
    _warte("läuft aus dem neuen Stand", lage.laeuft)
    assert zweiter in Path(f"/proc/{_wert(SERVER, 'MainPID')}/cmdline").read_text()
    assert (lage.ziel / "aktuell" / "marke.txt").read_text() == "zwei\n"
    lage.betrieb("zurueck")
    _warte("läuft wieder aus dem ersten Stand", lage.laeuft)
    assert erster in Path(f"/proc/{_wert(SERVER, 'MainPID')}/cmdline").read_text()

    # Eine anstehende Migration hält den Wechsel auf
    lage.neuer_stand("mit Migration", {
        "server/src/kolophon_server/speicher/migrationen/9999_probe.sql": "CREATE TABLE probe (x int);\n"})
    server_pid = _wert(SERVER, "MainPID")
    rc, text = lage.betrieb("aktualisieren", pruefe=False)
    # Die Probesammlung hat keine Aufnahmen: Der Server selbst darf migrieren, vorher wird er angehalten
    assert rc == 1 and "9999_probe.sql" in text and "kolophon-server migrieren" in text
    assert f"systemctl --user stop {SERVER}" in text
    assert lage.stand()["aktuell"] == erster and _wert(SERVER, "MainPID") == server_pid

    # Entfernen nimmt Dienste und Programm weg, nie Daten
    lage.betrieb("entfernen")
    assert not lage.ziel.exists()
    assert NAME not in _systemctl("list-unit-files", f"{NAME}-*", pruefe=False)
    assert (lage.wurzel / "test" / "bilder" / "probe" / "stand.json").exists()
    assert (lage.wurzel / "test" / "postgres" / "PG_VERSION").exists()
    assert not [z.name for z in dienste.status(lage.e) if z.laeuft]
