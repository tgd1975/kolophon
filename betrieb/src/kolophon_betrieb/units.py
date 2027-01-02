"""Die Dienstdateien für systemd im Benutzerkonto.

Ein weiterer Dienst ist ein Eintrag in `DIENSTE`, ein Text hier und ein Programm hinter `kolophon-betrieb dienst`.
Die Dateien enthalten weder Zugangsdaten noch Variablen: Das Programm holt sie erst beim Start.
"""
import tomllib

DIENSTE = ("umgebung", "server")  # in der Reihenfolge des Starts
# Läuft etwas nicht, kommt der nächste Versuch nach 10 s, dann immer später, zuletzt alle 10 Minuten.
# Aufgegeben wird nie: Sonst bliebe nach einem langen Ausfall alles liegen
_NEUSTART = """Restart=always
RestartSec=10
RestartSteps=6
RestartMaxDelaySec=600"""


def _stoppfrist_server(programm):
    """So lange braucht der Server höchstens: offene Anfragen, dann ein Lauf, der Bezahltes noch festhält."""
    konfig = tomllib.loads((programm / "config" / "server.toml").read_text())
    return konfig.get("beenden_sekunden", 30) + konfig.get("pipeline", {}).get("nachfrist_sekunden", 30) + 60


def _befehl(inst, programm, *teile):
    return " ".join([f'"{programm}/betrieb/.venv/bin/kolophon-betrieb"', "dienst", *teile, "--ziel", f'"{inst.ziel}"'])


def _unit(inst, programm, dienst, *, beschreibung, unit="", service=""):
    return f"""# Von kolophon-betrieb erzeugt. Änderungen gehen beim nächsten Wechsel des Stands verloren.
[Unit]
Description=Kolophon: {beschreibung}
StartLimitIntervalSec=0
{unit}
[Service]
ExecStart={_befehl(inst, programm, dienst)}
{service}
{_NEUSTART}
Environment=PYTHONUNBUFFERED=1
SyslogIdentifier={inst.name}-{dienst}
WorkingDirectory={programm}

[Install]
WantedBy=default.target
"""


def texte(inst, programm):
    """Dateiname → Inhalt."""
    umgebung = inst.unit("umgebung")
    return {
        umgebung: _unit(
            inst, programm, "umgebung", beschreibung="Umgebung (Spark, Unity Catalog, PostgreSQL)",
            service=f"ExecStopPost={_befehl(inst, programm, 'umgebung-ende')}\n"
                    "KillMode=control-group\nTimeoutStopSec=180"),
        inst.unit("server"): _unit(
            inst, programm, "server", beschreibung="Server",
            # PartOf: Startet die Umgebung neu, auch nach einem Absturz, startet der Server mit
            unit=f"PartOf={umgebung}\nWants={umgebung}\nAfter={umgebung}\n",
            # mixed: SIGTERM nur an den Server. Er schickt der Pipeline selbst Strg+C und wartet
            service=f"KillMode=mixed\nTimeoutStopSec={_stoppfrist_server(programm)}"),
    }
