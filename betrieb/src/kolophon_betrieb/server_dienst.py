"""Der Dienst des Servers: wartet auf die Umgebung und einen freien Port und wird dann zum Server.

Token, Zugang und der Schlüssel von Mistral kommen erst hier in die Umgebung des Prozesses, nie in eine
Dienstdatei, Befehlszeile oder ein Protokoll.
"""
import json
import os
import shlex
import time
import tomllib

from kolophon_lokal import voraussetzungen

from . import ports, zustand
from .umgebung_dienst import warteschritte

HOST = "127.0.0.1"


def mistral_datei(inst):
    return inst.lokal().konfig / "mistral.env"


def mistral_variablen(inst):
    """Zeilen wie `NAME=wert`, auch mit `export` und Anführungszeichen. Ohne Datei: nichts."""
    try:
        zeilen = mistral_datei(inst).read_text().splitlines()
    except OSError:
        return {}
    werte = {}
    for zeile in zeilen:
        name, gleich, wert = zeile.strip().removeprefix("export ").partition("=")
        if gleich and name.strip().isidentifier():
            try:
                werte[name.strip()] = "".join(shlex.split(wert, comments=True))
            except ValueError:  # offenes Anführungszeichen: diese Zeile gilt nicht
                continue
    return {n: w for n, w in werte.items() if w}


def schluessel_variable(ordner):
    return tomllib.loads((ordner / "config" / "ki.toml").read_text())["schluessel_variable"]


def _toml(daten):
    """So viel TOML, wie config/server.toml braucht: Werte und Tabellen einer Ebene."""
    def zeilen(tabelle):
        return "".join(f"{n} = {json.dumps(w, ensure_ascii=False)}\n"
                       for n, w in tabelle.items() if not isinstance(w, dict))
    return zeilen(daten) + "".join(f"\n[{n}]\n{zeilen(w)}" for n, w in daten.items() if isinstance(w, dict))


def schreibe_konfig(inst, ordner):
    """config/server.toml der Kopie, aber die Pipeline direkt aus ihrer Umgebung und mit Protokoll."""
    daten = tomllib.loads((ordner / "config" / "server.toml").read_text())
    pipeline = daten.setdefault("pipeline", {})
    if befehl := pipeline.get("befehl"):
        ab = befehl.index("kolophon-pipeline")  # davor steht `uv run …`
        pipeline["befehl"] = [str(ordner / "pipeline" / ".venv" / "bin" / "kolophon-pipeline"), *befehl[ab + 1:]]
    protokoll = inst.lokal().logs / "pipeline.log"
    protokoll.parent.mkdir(parents=True, exist_ok=True)
    pipeline["protokoll"] = str(protokoll)
    datei = inst.ziel / "server.toml"
    datei.write_text("# Von kolophon-betrieb aus config/server.toml der Programmkopie erzeugt.\n" + _toml(daten))
    return datei


def starte(inst, ordner, *, schlafe=time.sleep, ersetze=os.execve):
    schritte = warteschritte()
    while not zustand.bereit(inst):
        zustand.setze_grund(inst, "server", "Wartet auf die Umgebung.")
        schlafe(min(next(schritte), 5))
    schritte = warteschritte()
    while voraussetzungen.pruefe_port(inst.port, "den Port", adressen=(HOST,)):
        zustand.setze_grund(inst, "server", f"{ports.belegt_von(inst.port)} Sobald er frei ist, startet der Server.")
        schlafe(next(schritte))
    konfig = schreibe_konfig(inst, ordner)
    mistral = mistral_variablen(inst)
    env = os.environ | mistral | inst.variablen | inst.lokal().umgebungsvariablen()
    if not env.get(schluessel_variable(ordner)):
        print(f"{schluessel_variable(ordner)} fehlt ({mistral_datei(inst)}): Neue Fotos werden nicht gelesen.",
              flush=True)
    zustand.setze_grund(inst, "server", "")
    programm = str(ordner / "server" / ".venv" / "bin" / "kolophon-server")
    ersetze(programm, [programm, "--konfig", str(konfig), "start", "--anmeldung", "geraeteschluessel",
                       "--port", str(inst.port)], env)
