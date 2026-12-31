"""Prüft, was vor dem Start da sein muss. Jede Prüfung liefert None oder eine verständliche Meldung."""
import errno
import os
import shutil
import socket
import subprocess
from pathlib import Path

from . import versionen

GB = 1024**3
# Ab 28 sind Ports, die an 127.0.0.1 veröffentlicht werden, auch aus demselben Netzsegment nicht erreichbar.
DOCKER_MINDESTENS = 28
# Gemessen: rund 2 GB belegen Spark, Unity Catalog und PostgreSQL zusammen; die Pakete knapp 0,5 GB Platz.
SPEICHER_BEDARF = 2 * GB
PLATZ_BEDARF = 2 * GB


def finde_java(env=None):
    env = os.environ if env is None else env
    for ordner in (env.get("KOLOPHON_JAVA_HOME"), env.get("JAVA_HOME")):
        if ordner and (Path(ordner) / "bin" / "java").exists():
            return str(Path(ordner) / "bin" / "java")
    return shutil.which("java", path=env.get("PATH"))


def pruefe_java(java, ausfuehren=subprocess.run):
    hilfe = f"Java {versionen.JAVA} installieren (sudo apt install openjdk-{versionen.JAVA}-jre-headless) " \
            "oder KOLOPHON_JAVA_HOME setzen."
    if not java:
        return f"Java {versionen.JAVA} fehlt. {hilfe}"
    lauf = ausfuehren([java, "-version"], capture_output=True, text=True)
    ausgabe = lauf.stderr + lauf.stdout
    if f'version "{versionen.JAVA}.' not in ausgabe and f'version "{versionen.JAVA}"' not in ausgabe:
        erste = ausgabe.strip().splitlines()[0] if ausgabe.strip() else "keine Antwort"
        return f"Java {versionen.JAVA} wird gebraucht, {java} meldet: {erste}. {hilfe}"
    return None


def pruefe_docker(programm, ausfuehren=subprocess.run):
    if not programm:
        return "Docker fehlt. Docker Engine installieren."
    lauf = ausfuehren([programm, "info", "--format", "{{.ServerVersion}}"], capture_output=True, text=True)
    if lauf.returncode != 0:
        return f"Docker antwortet nicht: {lauf.stderr.strip() or 'ohne Meldung'}"
    version = lauf.stdout.strip()
    haupt = version.split(".")[0]
    if not haupt.isdigit() or int(haupt) < DOCKER_MINDESTENS:
        return f"Docker {DOCKER_MINDESTENS} oder neuer wird gebraucht, gefunden: {version or 'unbekannt'}."
    return None


def pruefe_platz(ordner, bytes_noetig=PLATZ_BEDARF):
    vorhanden = Path(ordner)
    while not vorhanden.exists():
        vorhanden = vorhanden.parent
    frei = shutil.disk_usage(vorhanden).free
    if frei < bytes_noetig:
        return f"Zu wenig Platz für {ordner}: {frei / GB:.1f} GB frei, {bytes_noetig / GB:.1f} GB nötig."
    return None


def pruefe_speicher(bytes_noetig=SPEICHER_BEDARF, meminfo=Path("/proc/meminfo")):
    for zeile in Path(meminfo).read_text().splitlines():
        if zeile.startswith("MemAvailable:"):
            frei = int(zeile.split()[1]) * 1024
            if frei < bytes_noetig:
                return (f"Zu wenig Arbeitsspeicher: {frei / GB:.1f} GB verfügbar, {bytes_noetig / GB:.1f} GB nötig. "
                        "Andere Programme beenden.")
    return None


def pruefe_port(port, einstellung, adressen=("127.0.0.1", "::1")):
    """Auch [::1]: Clients lösen localhost zuerst dorthin auf und schickten einem Fremden das Token."""
    for adresse in adressen:
        familie = socket.AF_INET6 if ":" in adresse else socket.AF_INET
        try:
            with socket.socket(familie) as s:
                s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                s.bind((adresse, port))
        except OSError as fehler:
            if fehler.errno in (errno.EAFNOSUPPORT, errno.EADDRNOTAVAIL):
                continue  # Rechner ohne IPv6
            return (f"Port {port} ist belegt ({adresse}). Das andere Programm beenden "
                    f"oder {einstellung} auf einen freien Port setzen.")
    return None


def pruefe_ausgeschlossen(ordner):
    """Daten und Geheimnisse dürfen nur dort in einem Git-Verzeichnis liegen, wo Git sie nicht sieht."""
    vorhanden = Path(ordner)
    while not vorhanden.exists():
        vorhanden = vorhanden.parent
    lauf = subprocess.run(["git", "-C", str(vorhanden), "rev-parse", "--show-toplevel"], capture_output=True, text=True)
    if lauf.returncode != 0:
        return None
    oben = lauf.stdout.strip()
    if subprocess.run(["git", "-C", oben, "check-ignore", "-q", "--", f"{ordner}/"], capture_output=True).returncode == 0:
        return None
    return (f"{ordner} liegt im Git-Verzeichnis {oben} und ist dort nicht ausgeschlossen. "
            "In .gitignore aufnehmen oder einen Ordner außerhalb wählen.")
