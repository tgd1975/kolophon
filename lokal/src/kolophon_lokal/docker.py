"""Schmale Hülle um das Programm docker. Fremde Container und Netze werden nie angefasst.

Eigen ist nur, was Datenordner und Umgebung als Kennzeichen trägt.
"""
import json
import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

WURZEL_KENNZEICHEN = "kolophon.wurzel"
UMGEBUNG_KENNZEICHEN = "kolophon.umgebung"


class DockerFehler(Exception):
    pass


class FremderContainer(DockerFehler):
    pass


class FremdesNetz(DockerFehler):
    pass


def ausfuehren(argumente, env=None):
    try:
        return subprocess.run(["docker", *argumente], capture_output=True, text=True, env=env)
    except OSError as fehler:
        raise DockerFehler(f"Das Programm docker lässt sich nicht aufrufen: {fehler}") from fehler


def _rufe(rufe):
    return rufe or ausfuehren


def _muss(argumente, rufe):
    lauf = _rufe(rufe)(argumente)
    if lauf.returncode != 0:
        raise DockerFehler(f"docker {' '.join(argumente[:2])}: {lauf.stderr.strip()}")
    return lauf.stdout


def _inspect(art, name, rufe):
    """Ausgabe von inspect oder None, wenn es das nicht gibt. Jeder andere Fehler wird gemeldet."""
    argumente = [art, "inspect", name]
    lauf = _rufe(rufe)(argumente)
    if lauf.returncode == 0:
        return json.loads(lauf.stdout)[0]
    meldung = lauf.stderr.strip()
    if "no such" in meldung.lower() or f"{name} not found" in meldung:
        return None
    raise DockerFehler(f"Docker antwortet nicht richtig: {meldung or 'ohne Meldung'}")


def _kennzeichen(wurzel, umgebung):
    return ["--label", f"{WURZEL_KENNZEICHEN}={wurzel}", "--label", f"{UMGEBUNG_KENNZEICHEN}={umgebung}"]


def _fremd(labels, wurzel, umgebung):
    """None, wenn es eigen ist, sonst woher es stammt."""
    labels = labels or {}
    ordner, andere = labels.get(WURZEL_KENNZEICHEN), labels.get(UMGEBUNG_KENNZEICHEN)
    if ordner == str(wurzel) and andere == umgebung:
        return None
    if not ordner:
        return "nicht von kolophon-lokal"
    return f"aus dem Datenordner {ordner}, Umgebung {andere}"


@dataclass(frozen=True)
class Dienst:
    """Beschreibung eines Containers. Ports werden nur an 127.0.0.1 veröffentlicht."""

    name: str
    image: str
    netz: str
    wurzel: Path
    umgebung: str
    port: int
    port_im_container: int
    einbindungen: tuple = ()
    variablen: tuple = ()
    optionen: tuple = ()
    argumente: tuple = ()

    def befehl(self):
        befehl = [
            "run", "--detach", "--pull", "never", "--name", self.name, "--network", self.netz,
            "--user", f"{os.getuid()}:{os.getgid()}",
            *_kennzeichen(self.wurzel, self.umgebung),
            "--log-opt", "max-size=10m", "--log-opt", "max-file=2",
            "-p", f"127.0.0.1:{self.port}:{self.port_im_container}",
        ]
        for einbindung in self.einbindungen:
            befehl += ["-v", einbindung]
        for variable in self.variablen:
            befehl += ["-e", variable]
        return [*befehl, *self.optionen, self.image, *self.argumente]


def untersuche(name, rufe=None):
    return _inspect("container", name, rufe)


def vorhanden(name, rufe=None):
    return untersuche(name, rufe) is not None


def kennung(name, rufe=None):
    info = untersuche(name, rufe)
    return info and info["Id"]


def pruefe_eigentum(name, info, wurzel, umgebung):
    if woher := _fremd(info["Config"].get("Labels"), wurzel, umgebung):
        raise FremderContainer(f"Der Container {name} stammt {woher} und wird nicht angefasst. "
                               "Dort 'kolophon-lokal stop' ausführen.")


def laeuft_passend(dienst, rufe=None):
    """True, wenn der eigene Container mit dem festgelegten Image läuft, nur an 127.0.0.1 auf diesem Port."""
    info = untersuche(dienst.name, rufe)
    if info is None:
        return False
    pruefe_eigentum(dienst.name, info, dienst.wurzel, dienst.umgebung)
    bindungen = (info["HostConfig"].get("PortBindings") or {}).get(f"{dienst.port_im_container}/tcp") or []
    return (info["State"]["Running"] and info["Config"].get("Image") == dienst.image
            and [(b["HostIp"], b["HostPort"]) for b in bindungen] == [("127.0.0.1", str(dienst.port))])


def entferne(name, wurzel, umgebung, rufe=None):
    """Hält den eigenen Container an und entfernt ihn. Die Daten liegen außerhalb und bleiben."""
    info = untersuche(name, rufe)
    if info is None:
        return False
    pruefe_eigentum(name, info, wurzel, umgebung)
    _muss(["stop", "-t", "30", name], rufe)
    _muss(["rm", name], rufe)
    return True


def starte(dienst, rufe=None):
    _muss(dienst.befehl(), rufe)


def laeuft(name, rufe=None):
    info = untersuche(name, rufe)
    return bool(info and info["State"]["Running"])


def protokoll(name, zeilen=20, rufe=None):
    lauf = _rufe(rufe)(["logs", "--tail", str(zeilen), name])
    return (lauf.stdout + lauf.stderr).strip()


def pruefe_netz(name, wurzel, umgebung, rufe=None):
    """True, wenn das eigene Netz da ist, False, wenn keines da ist."""
    info = _inspect("network", name, rufe)
    if info is None:
        return False
    if woher := _fremd(info.get("Labels"), wurzel, umgebung):
        raise FremdesNetz(f"Das Netz {name} stammt {woher} und wird nicht benutzt. Ist es ein Rest, "
                          f"mit 'docker network rm {name}' entfernen.")
    return True


def stelle_netz_bereit(name, wurzel, umgebung, rufe=None):
    """Eigenes Netz je Umgebung: Andere Container erreichen die Dienste ohne Anmeldung sonst direkt."""
    if not pruefe_netz(name, wurzel, umgebung, rufe):
        _muss(["network", "create", *_kennzeichen(wurzel, umgebung), name], rufe)


def entferne_netz(name, wurzel, umgebung, rufe=None):
    try:
        if pruefe_netz(name, wurzel, umgebung, rufe):
            _rufe(rufe)(["network", "rm", name])
    except FremdesNetz:
        pass


def stelle_image_bereit(image, leere_konfiguration, rufe=None):
    rufe = _rufe(rufe)
    if rufe(["image", "inspect", image]).returncode == 0:
        return
    if rufe(["pull", image]).returncode == 0:
        return
    # Öffentliche Images brauchen keine Anmeldung. Ein fehlender Anmelde-Helfer in der eigenen
    # Docker-Konfiguration darf den Start nicht verhindern; sie bleibt unverändert.
    leere_konfiguration.mkdir(parents=True, exist_ok=True)
    lauf = rufe(["pull", image], env=dict(os.environ, DOCKER_CONFIG=str(leere_konfiguration)))
    if lauf.returncode != 0:
        raise DockerFehler(f"Image {image} ließ sich nicht laden: {lauf.stderr.strip()}")
