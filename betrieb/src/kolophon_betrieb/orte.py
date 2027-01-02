"""Eine Installation des Dauerbetriebs: wo Programm und Daten liegen und wie die Dienste heißen.

Alles steht in `<ziel>/betrieb.json`, ohne Geheimnisse. Die Dienste kennen nur den Ordner `ziel`.
"""
import dataclasses
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from kolophon_lokal import einstellungen

from .fehler import Abgelehnt

DATEI = "betrieb.json"
# Leerraum, Doppelpunkt, Beistrich und Anführungszeichen lesen Docker und Java falsch; %, $ und \ liest
# systemd in einer Dienstdatei als Platzhalter
_VERBOTEN_IN_PFADEN = re.compile(r"""[:,"'\s%$\\]""")
_NAME = re.compile(r"[a-z0-9][a-z0-9-]*")
# Was sich die Dienste aus der Umgebung von `einrichten` merken: Ordner, Ports, Java und Docker. Nie Schlüssel
_MERKEN = ("KOLOPHON_CACHE", "KOLOPHON_CONFIG", "KOLOPHON_JAVA_HOME", "JAVA_HOME", "DOCKER_HOST", "DOCKER_CONTEXT")


@dataclass(frozen=True)
class Installation:
    ziel: Path
    name: str
    umgebung: str
    wurzel: Path  # Datenordner, data/ im Haupt-Ordner
    repo: Path  # Haupt-Ordner, aus dem neue Stände von origin/main kommen
    port: int
    variablen: dict = field(default_factory=dict)
    fluechtig: bool = False  # Dienste nur bis zum Neustart des Rechners
    aktuell: str | None = None  # Commit
    voriger: str | None = None
    offen: bool = False  # ein Wechsel ist noch nicht zu Ende gebracht
    units: list = field(default_factory=list)  # Namen der geschriebenen Dienstdateien
    rest: dict = field(default_factory=dict)  # Angaben eines neueren Stands, unverändert zurückgeschrieben

    @property
    def datei(self):
        return self.ziel / DATEI

    @property
    def staende(self):
        return self.ziel / "staende"

    @property
    def laufzeit(self):
        return self.ziel / "laufzeit"

    def programm(self, commit):
        return self.staende / commit

    def unit(self, dienst):
        return f"{self.name}-{dienst}.service"

    def lokal(self):
        """Ordner, Ports und Zugang der Umgebung, so wie die Dienste sie sehen."""
        return einstellungen.lade(self.umgebung, self.variablen, wurzel=self.wurzel)


def standard_ziel(name, env):
    if env.get("KOLOPHON_BETRIEB"):
        return Path(env["KOLOPHON_BETRIEB"]).expanduser().resolve()
    daten = env.get("XDG_DATA_HOME") or Path(env.get("HOME") or Path.home()) / ".local" / "share"
    return Path(daten) / name / "betrieb"


def variablen_fuer_die_dienste(umgebung, env):
    ports = tuple(f"KOLOPHON_{umgebung.upper()}_{n}_PORT" for n in ("SPARK", "UC", "PG"))
    return {name: env[name] for name in (*_MERKEN, *ports) if env.get(name)}


def _in(pfad, ordner):
    return Path(pfad).resolve().is_relative_to(Path(ordner).resolve())


def _nur_reste(ziel):
    """Was `entfernen` absichtlich liegen lässt: die Sperre und Datenordner in Programmkopien."""
    for eintrag in ziel.iterdir():
        if eintrag.name == "sperre":
            continue
        if eintrag.name != "staende" or any({p.name for p in stand.iterdir()} - {"data"} for stand in eintrag.iterdir()):
            return False
    return True


def pruefe(inst):
    if not _NAME.fullmatch(inst.name):
        raise Abgelehnt(f"Der Name {inst.name!r} taugt nicht: Kleinbuchstaben, Ziffern und Bindestriche.")
    for pfad in (inst.ziel, inst.wurzel, inst.repo):
        if _VERBOTEN_IN_PFADEN.search(str(pfad)):
            raise Abgelehnt(f"Der Pfad {str(pfad)!r} enthält Zeichen, die systemd, Docker oder Java falsch lesen.")
    # `entfernen` nimmt den ganzen Ordner weg: Daten und Repository dürfen weder darin noch darum liegen
    if _in(inst.ziel, inst.wurzel) or _in(inst.wurzel, inst.ziel):
        raise Abgelehnt(f"Programm ({inst.ziel}) und Daten ({inst.wurzel}) müssen getrennte Ordner sein.")
    if _in(inst.ziel, inst.repo) or _in(inst.repo, inst.ziel):
        raise Abgelehnt(f"Die Programmkopie ({inst.ziel}) gehört außerhalb des Arbeitsordners ({inst.repo}).")
    e = inst.lokal()
    for ordner in (e.konfig, e.cache):
        if _in(inst.ziel, ordner) or _in(ordner, inst.ziel):
            raise Abgelehnt(f"Programm ({inst.ziel}) sowie Zugangsdaten und Zwischenablage ({ordner}) müssen "
                            "getrennte Ordner sein.")
    if inst.ziel.exists() and not inst.datei.exists() and not _nur_reste(inst.ziel):
        raise Abgelehnt(f"{inst.ziel} ist nicht leer und stammt nicht von kolophon-betrieb.")


def speichere(inst):
    inst.ziel.mkdir(parents=True, exist_ok=True)
    inst.ziel.chmod(0o700)
    eigene = {k: str(v) if isinstance(v, Path) else v
              for k, v in dataclasses.asdict(inst).items() if k not in ("ziel", "rest")}
    daten = inst.rest | eigene
    neu = inst.datei.with_suffix(".neu")
    neu.write_text(json.dumps(daten, indent=2) + "\n")
    neu.replace(inst.datei)


def lade(ziel):
    try:
        daten = json.loads((Path(ziel) / DATEI).read_text())
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as fehler:
        raise Abgelehnt(f"{Path(ziel) / DATEI} ist nicht lesbar: {fehler}") from None
    bekannt = {f.name for f in dataclasses.fields(Installation)} - {"ziel", "rest"}
    eigene = {k: v for k, v in daten.items() if k in bekannt}
    for name in ("wurzel", "repo"):
        eigene[name] = Path(eigene[name])
    return Installation(ziel=Path(ziel), **eigene, rest={k: v for k, v in daten.items() if k not in bekannt})
