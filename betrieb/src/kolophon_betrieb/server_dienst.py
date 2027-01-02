"""Der Dienst des Servers: wartet auf die Umgebung und einen freien Port und wird dann zum Server.

Token, Zugang und der Schlüssel von Mistral kommen erst hier in die Umgebung des Prozesses, nie in eine
Dienstdatei, Befehlszeile oder ein Protokoll.
"""
import contextlib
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


def mistral_schluessel(inst, variable):
    """(Wert oder None, warum keiner da ist). Gelesen wird nur diese Variable, als `NAME=wert`, auch mit `export`
    und Anführungszeichen. Der Grund nennt nie den Inhalt."""
    try:
        text = mistral_datei(inst).read_text(encoding="utf-8-sig")  # auch mit BOM
    except FileNotFoundError:
        return None, "die Datei fehlt"
    except UnicodeDecodeError:
        return None, "die Datei ist nicht in UTF-8 gespeichert"
    except OSError as fehler:
        return None, f"die Datei ist nicht lesbar ({fehler.strerror})"
    wert = None
    for zeile in text.splitlines():
        name, gleich, rest = zeile.strip().removeprefix("export ").partition("=")
        if gleich and name.strip() == variable:
            try:
                wert = "".join(shlex.split(rest, comments=True)) or None
            except ValueError:  # offenes Anführungszeichen: diese Zeile gilt nicht
                continue
    return wert, "" if wert else "die Variable steht nicht darin"


def schluessel_variable(ordner):
    return tomllib.loads((ordner / "config" / "ki.toml").read_text())["schluessel_variable"]


def _toml(daten):
    """So viel TOML, wie config/server.toml braucht: Werte und Tabellen einer Ebene."""
    werte = [w for w in daten.values() if not isinstance(w, dict)]
    werte += [w for t in daten.values() if isinstance(t, dict) for w in t.values()]
    if any(isinstance(w, dict) or isinstance(w, list) and any(isinstance(x, dict) for x in w) for w in werte):
        raise ValueError("Tabellen in Tabellen und Listen von Tabellen kann kolophon-betrieb nicht übernehmen.")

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
    try:
        konfig = schreibe_konfig(inst, ordner)
        variable = schluessel_variable(ordner)
    except (OSError, ValueError, KeyError) as fehler:
        # Sonst stünde bis zum nächsten Versuch „Wartet auf die Umgebung“ da
        zustand.setze_grund(inst, "server",
                            f"config/server.toml oder config/ki.toml der Programmkopie taugt nicht: {fehler}")
        raise
    env = os.environ | inst.variablen | inst.lokal().umgebungsvariablen()
    env.pop(variable, None)  # nur aus der Datei, sonst sagte `status` etwas anderes
    with contextlib.suppress(OSError):
        mistral_datei(inst).chmod(0o600)  # wie die anderen Geheimnisse (lokal/geheim.py)
    schluessel, warum = mistral_schluessel(inst, variable)
    if schluessel:
        env[variable] = schluessel
    else:
        print(f"Kein {variable} ({mistral_datei(inst)}: {warum}). Neue Fotos werden nicht gelesen.", flush=True)
    zustand.setze_grund(inst, "server", "")
    programm = str(ordner / "server" / ".venv" / "bin" / "kolophon-server")
    ersetze(programm, [programm, "--konfig", str(konfig), "start", "--anmeldung", "geraeteschluessel",
                       "--port", str(inst.port)], env)
