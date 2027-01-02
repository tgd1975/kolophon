"""Steht vor einem Wechsel des Stands eine Migration an? Gefragt wird mit dem Programm der anderen Kopie.

Hier wird nie migriert und nichts geschrieben: Der Weg führt über `kolophon-sicherung`, mit einem Menschen davor.
"""
import json
import os
import subprocess

# Läuft im Python des Servers der anderen Kopie. zu_neu: angewendet, aber dem Stand unbekannt (`zurueck`)
_PROBE = """
import json
from kolophon_server.speicher.postgres import MIGRATIONEN, SpeicherInPostgres
s = SpeicherInPostgres()
offen = s.ausstehende()
with s._neu() as db:
    da = db.execute("SELECT to_regclass('migrationen') IS NOT NULL AS da").fetchone()["da"]
    angewendet = {z["name"] for z in db.execute("SELECT name FROM migrationen").fetchall()} if da else set()
zu_neu = sorted(angewendet - {p.name for p in MIGRATIONEN.glob("*.sql")})
sammlungen = [x.kennung for x in s.sammlungen()] if da else []
print(json.dumps({"offen": offen, "zu_neu": zu_neu, "sammlungen": sammlungen}))
"""


def _ausfuehren(argumente, env):
    try:
        return subprocess.run(argumente, env=env, capture_output=True, text=True, timeout=900)
    except (OSError, subprocess.TimeoutExpired) as fehler:
        return subprocess.CompletedProcess(argumente, 1, "", type(fehler).__name__)


def _letzte_zeile(text):
    return (text.strip().splitlines() or ["ohne Meldung"])[-1]


def _nicht_pruefbar(lauf):
    return ("Ob eine Migration ansteht, lässt sich nicht prüfen. Läuft die Umgebung ('kolophon-betrieb status')?\n"
            f"{_letzte_zeile(lauf.stderr)}")


def hindernis(inst, ordner, ausfuehren=_ausfuehren):
    """None, wenn gewechselt werden darf, sonst warum nicht und wie es weitergeht."""
    e = inst.lokal()
    env = os.environ | inst.variablen | e.umgebungsvariablen()
    lauf = ausfuehren([str(ordner / "server" / ".venv" / "bin" / "python"), "-c", _PROBE], env)
    try:
        stand = json.loads(lauf.stdout.strip().splitlines()[-1]) if lauf.returncode == 0 else None
    except (ValueError, IndexError):
        stand = None
    if stand is None:
        return _nicht_pruefbar(lauf)

    werkzeug = ordner / "sicherung" / ".venv" / "bin" / "kolophon-sicherung"
    # Mit --wurzel: Ohne nähme die Kopie ihr eigenes data/
    umgebung = (f'eval "$({ordner}/lokal/.venv/bin/kolophon-lokal status --umgebung {inst.umgebung} '
                f'--wurzel {inst.wurzel} --env)"')
    if stand["zu_neu"]:
        return (f"Die Datenbank ist schon weiter als dieser Stand ({', '.join(stand['zu_neu'])}). Zurück geht es nur "
                "über eine Sicherung von vorher in eine leere Umgebung (sicherung/README.md).")
    if stand["offen"]:
        return (f"Eine Migration der Datenbank steht an: {', '.join(stand['offen'])}. Zuerst sichert und migriert "
                f"kolophon-sicherung, dann noch einmal 'kolophon-betrieb aktualisieren':\n"
                f"  {umgebung}\n  {werkzeug} migrieren --ziel <Ordner auf eigenem Datenträger>")

    fehlt = []
    for sammlung in stand["sammlungen"]:
        lauf = ausfuehren([str(ordner / "pipeline" / ".venv" / "bin" / "kolophon-pipeline"), "anpassen",
                           "--sammlung", sammlung, "--wurzel", str(e.bilder)], env)
        if lauf.returncode != 0:
            return _nicht_pruefbar(lauf)
        if "nichts zu tun" not in lauf.stdout + lauf.stderr:
            fehlt.append(sammlung)
    if fehlt:
        pipeline = ordner / "pipeline" / ".venv" / "bin" / "kolophon-pipeline"
        schritte = "".join(f"\n  {werkzeug} sichern {s} --ziel <Ordner auf eigenem Datenträger>"
                           f"\n  {pipeline} anpassen --sammlung {s} --ausfuehren" for s in fehlt)
        return ("Den Tabellen fehlen Spalten, das ist eine Migration. Zuerst mit kolophon-sicherung sichern, dann "
                f"ergänzen, dann noch einmal 'kolophon-betrieb aktualisieren':\n  {umgebung}{schritte}")
    return None
