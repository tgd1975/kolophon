"""Steht eine Migration an? Gefragt wird mit den lesenden Befehlen aus der Programmkopie des betroffenen Stands:
`kolophon-server migrationsstand` und `kolophon-pipeline anpassen --json`.

Hier wird nie migriert und nichts geschrieben: Der Weg führt über die Befehle in der Meldung, mit einem Menschen
davor.
"""
import json
import os
import shlex
import subprocess
from dataclasses import dataclass

_FRIST = 300  # Sekunden je Abfrage


class _NichtPruefbar(Exception):
    pass


@dataclass
class _Stand:
    offen: list
    zu_neu: list
    daten: bool
    fehlt: dict  # Sammlung → ["tabelle.spalte"]
    unbekannt: list  # ["tabelle.spalte"]


def _ausfuehren(argumente, env, cwd, frist):
    return subprocess.run(argumente, env=env, cwd=cwd, capture_output=True, text=True, timeout=frist)


def _grund(stderr):
    """Die eigene Meldung des Programms, nicht die letzte Zeile eines Tracebacks."""
    zeilen = [z.strip() for z in stderr.splitlines() if z.strip()]
    for zeile in zeilen:
        for kennwort in ("Fehler:", "abgebrochen:", "Umgebung unvollständig"):
            if kennwort in zeile:
                return zeile[zeile.index(kennwort):]
    return zeilen[-1] if zeilen else "ohne Meldung"


def _frage(argumente, env, ordner, ausfuehren, frist, wobei):
    """Die letzte Zeile der Ausgabe als JSON-Wörterbuch."""
    try:
        lauf = ausfuehren(argumente, env, ordner, frist)
    except subprocess.TimeoutExpired:
        raise _NichtPruefbar(f"{wobei}: nach {frist} s keine Antwort.") from None
    except OSError as fehler:
        raise _NichtPruefbar(f"{wobei}: {fehler}") from None
    if lauf.returncode != 0:
        raise _NichtPruefbar(f"{wobei}: {_grund(lauf.stderr)}")
    try:
        antwort = json.loads(lauf.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        antwort = None
    if not isinstance(antwort, dict):
        raise _NichtPruefbar(f"{wobei}: Die Antwort lässt sich nicht lesen.")
    return antwort


def _spalten(tabellen):
    return [f"{tabelle}.{spalte}" for tabelle, spalten in tabellen.items() for spalte in spalten]


def _stand(inst, ordner, ausfuehren, frist):
    e = inst.lokal()
    env = os.environ | inst.variablen | e.umgebungsvariablen()
    server = str(ordner / "server" / ".venv" / "bin" / "kolophon-server")
    pipeline = str(ordner / "pipeline" / ".venv" / "bin" / "kolophon-pipeline")
    datenbank = _frage([server, "migrationsstand"], env, ordner, ausfuehren, frist, "Datenbank")
    try:
        stand = _Stand(list(datenbank["offen"]), list(datenbank["zu_neu"]), bool(datenbank["daten"]), {}, [])
        if stand.offen or stand.zu_neu:
            return stand  # die Tabellen sind danach dran
        for sammlung in datenbank["sammlungen"]:
            tabellen = _frage([pipeline, "anpassen", "--sammlung", sammlung, "--wurzel", str(e.bilder), "--json"],
                              env, ordner, ausfuehren, frist, f"Tabellen der Sammlung {sammlung}")
            if fehlt := _spalten(tabellen["fehlt"]):
                stand.fehlt[sammlung] = fehlt
            stand.unbekannt += [s for s in _spalten(tabellen["unbekannt"]) if s not in stand.unbekannt]
    except (KeyError, TypeError, AttributeError):
        raise _NichtPruefbar("Die Antwort lässt sich nicht lesen.") from None
    return stand


def _umgebung_laden(inst, ordner):
    """Die Zeile, die die Zugänge in die Shell holt. Mit denselben Ordnern und Ports wie die Dienste."""
    variablen = [f"{n}={shlex.quote(w)}" for n, w in sorted(inst.variablen.items()) if n.startswith("KOLOPHON_")]
    vorweg = ["env", *variablen] if variablen else []
    # Mit --wurzel: Ohne nähme die Kopie ihr eigenes data/
    befehl = [*vorweg, f"{ordner}/lokal/.venv/bin/kolophon-lokal", "status", "--umgebung", inst.umgebung,
              "--wurzel", str(inst.wurzel), "--env"]
    return f'eval "$({" ".join(befehl)})"'


def _betrieb(inst, befehl):
    name = "" if inst.name == "kolophon" else f" --name {inst.name}"
    return f"uv run --project betrieb kolophon-betrieb {befehl}{name}   # im Haupt-Ordner"


def _meldung(inst, ordner, stand, wechsel):
    server = ordner / "server" / ".venv" / "bin" / "kolophon-server"
    pipeline = ordner / "pipeline" / ".venv" / "bin" / "kolophon-pipeline"
    sicherung = ordner / "sicherung" / ".venv" / "bin" / "kolophon-sicherung"
    ziel = "--ziel <Ordner auf eigenem Datenträger>"
    laden = _umgebung_laden(inst, ordner)
    neuer = "" if wechsel else f"\nWeiter geht es mit einem neueren Stand: {_betrieb(inst, 'aktualisieren')}"
    if stand.zu_neu:
        return (f"Die Datenbank ist schon weiter als dieser Stand ({', '.join(stand.zu_neu)}). Zurück geht es nur "
                f"über eine Sicherung von vorher in eine leere Umgebung (sicherung/README.md).{neuer}")
    danach = _betrieb(inst, "aktualisieren") if wechsel else f"systemctl --user restart {inst.unit('server')}"
    if stand.offen:
        if stand.daten:
            kopf = "Eine Migration der Datenbank steht an, zuerst sichert und migriert kolophon-sicherung"
            schritt = f"{sicherung} migrieren {ziel}"
        else:
            kopf = "Die Datenbank hat noch keine Aufnahmen und Ereignisse, migriert wird ohne Sicherung"
            schritt = f"{server} migrieren"
        # Sonst liefe der jetzige Stand gegen die migrierte Datenbank weiter
        halt = f"\n  systemctl --user stop {inst.unit('server')}" if wechsel else ""
        return f"{kopf} ({', '.join(stand.offen)}):{halt}\n  {laden}\n  {schritt}\n  {danach}"
    if stand.unbekannt:
        return (f"Die Tabellen haben Spalten, die dieser Stand nicht kennt ({', '.join(stand.unbekannt)}). Lesen "
                "ginge, aber jeder Lauf der Pipeline, der schreibt, bräche ab. Zurück geht es nur über eine Sicherung "
                f"von vor dem Ergänzen in eine leere Umgebung (sicherung/README.md).{neuer}")
    if stand.fehlt:
        wo = "; ".join(f"{s}: {', '.join(spalten)}" for s, spalten in stand.fehlt.items())
        schritte = [laden]
        for sammlung in stand.fehlt:
            schritte += [f"{sicherung} sichern {sammlung} {ziel}",
                         f"{pipeline} anpassen --sammlung {sammlung} --ausfuehren"]
        if wechsel:
            kopf = (f"Den Tabellen fehlen Spalten ({wo}), das ist eine Migration. Nach dem Ergänzen kann der jetzt "
                    "laufende Stand diese Tabellen nicht mehr beschreiben, deshalb vorher den Server anhalten und "
                    "gleich danach wechseln")
            schritte = [f"systemctl --user stop {inst.unit('server')}", *schritte, danach]
        else:
            kopf = (f"Den Tabellen fehlen Spalten ({wo}): Jeder Lauf der Pipeline bricht ab. Das ist eine "
                    "Migration, zuerst sichern, dann ergänzen")
            schritte.append(danach)  # holt nach, was inzwischen liegen blieb
        return f"{kopf}:" + "".join(f"\n  {s}" for s in schritte)
    return None


def hindernis(inst, ordner, wechsel=True, ausfuehren=_ausfuehren, frist=_FRIST):
    """None, wenn nichts ansteht, sonst was und wie es weitergeht.

    `wechsel`: Gefragt wird vor dem Wechsel auf den Stand in `ordner`, sonst nach dem laufenden.
    """
    try:
        stand = _stand(inst, ordner, ausfuehren, frist)
    except _NichtPruefbar as fehler:
        return ("Ob eine Migration ansteht, lässt sich nicht prüfen. Läuft die Umgebung ('kolophon-betrieb "
                f"status')?\n{fehler}")
    return _meldung(inst, ordner, stand, wechsel)
