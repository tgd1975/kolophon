"""Schmale Hülle um das Programm docker. Fremde Container werden nie angefasst."""
import json
import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

WURZEL_KENNZEICHEN = "kolophon.wurzel"


class DockerFehler(Exception):
    pass


class FremderContainer(DockerFehler):
    pass


def ausfuehren(argumente, env=None):
    return subprocess.run(["docker", *argumente], capture_output=True, text=True, env=env)


def _muss(argumente, rufe):
    lauf = rufe(argumente)
    if lauf.returncode != 0:
        raise DockerFehler(f"docker {' '.join(argumente[:2])}: {lauf.stderr.strip()}")
    return lauf.stdout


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
            "--label", f"{WURZEL_KENNZEICHEN}={self.wurzel}", "--label", f"kolophon.umgebung={self.umgebung}",
            "--log-opt", "max-size=10m", "--log-opt", "max-file=2",
            "-p", f"127.0.0.1:{self.port}:{self.port_im_container}",
        ]
        for einbindung in self.einbindungen:
            befehl += ["-v", einbindung]
        for variable in self.variablen:
            befehl += ["-e", variable]
        return [*befehl, *self.optionen, self.image, *self.argumente]


def untersuche(name, rufe=ausfuehren):
    lauf = rufe(["container", "inspect", name])
    return json.loads(lauf.stdout)[0] if lauf.returncode == 0 else None


def vorhanden(name, rufe=ausfuehren):
    return untersuche(name, rufe) is not None


def kennung(name, rufe=ausfuehren):
    info = untersuche(name, rufe)
    return info and info["Id"]


def pruefe_eigentum(name, info, wurzel):
    fremd = (info["Config"].get("Labels") or {}).get(WURZEL_KENNZEICHEN)
    if fremd != str(wurzel):
        woher = f"aus dem Datenordner {fremd}" if fremd else "nicht von kolophon-lokal"
        raise FremderContainer(f"Der Container {name} stammt {woher} und wird nicht angefasst. "
                               "Dort 'kolophon-lokal stop' ausführen.")


def laeuft_passend(dienst, rufe=ausfuehren):
    """True, wenn der eigene Container läuft und auf dem eingestellten Port veröffentlicht ist."""
    info = untersuche(dienst.name, rufe)
    if info is None:
        return False
    pruefe_eigentum(dienst.name, info, dienst.wurzel)
    bindungen = (info["HostConfig"].get("PortBindings") or {}).get(f"{dienst.port_im_container}/tcp") or []
    return info["State"]["Running"] and [b["HostPort"] for b in bindungen] == [str(dienst.port)]


def entferne(name, wurzel, rufe=ausfuehren):
    """Hält den eigenen Container an und entfernt ihn. Die Daten liegen außerhalb und bleiben."""
    info = untersuche(name, rufe)
    if info is None:
        return False
    pruefe_eigentum(name, info, wurzel)
    _muss(["stop", "-t", "30", name], rufe)
    _muss(["rm", name], rufe)
    return True


def starte(dienst, rufe=ausfuehren):
    _muss(dienst.befehl(), rufe)


def laeuft(name, rufe=ausfuehren):
    info = untersuche(name, rufe)
    return bool(info and info["State"]["Running"])


def protokoll(name, zeilen=20, rufe=ausfuehren):
    lauf = rufe(["logs", "--tail", str(zeilen), name])
    return (lauf.stdout + lauf.stderr).strip()


def stelle_netz_bereit(name, umgebung, rufe=ausfuehren):
    """Eigenes Netz je Umgebung: Andere Container erreichen die Dienste ohne Anmeldung sonst direkt."""
    if rufe(["network", "inspect", name]).returncode != 0:
        _muss(["network", "create", "--label", f"kolophon.umgebung={umgebung}", name], rufe)


def entferne_netz(name, rufe=ausfuehren):
    lauf = rufe(["network", "inspect", "--format", "{{index .Labels \"kolophon.umgebung\"}}", name])
    if lauf.returncode == 0 and lauf.stdout.strip():
        rufe(["network", "rm", name])


def stelle_image_bereit(image, leere_konfiguration, rufe=ausfuehren):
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
