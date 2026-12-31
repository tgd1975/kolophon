"""Eine Sammlung in eine verschlüsselte Datei schreiben.

Während gesichert wird, hält die Sicherung die Sperre der Pipeline (kein Lauf daneben) und die
Datentabellen des Servers (er nimmt nichts an).
"""
import importlib.metadata
import io
import json
import os
import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path

import kolophon_contracts as vertrag
import pyarrow.parquet
from kolophon_lokal.voraussetzungen import pruefe_ausgeschlossen
from kolophon_pipeline.ablage import OrdnerAblage, schema_name

from . import gpg, orte as wo
from .archiv import Schreiber
from .fehler import Abgelehnt
from .inhalt import pruefsumme
from .sicherung import EIGENE, anzeige, pruefe, unpassend, vertrag_sha

ENDUNG = ".sicherung.gpg"
_REPOSITORY = Path(__file__).resolve().parents[3]
_WARTEN, _VERSUCHE = 0.5, 10


def pruefe_ziel(ziel: Path) -> None:
    # Den Ordner nicht anlegen: Ist der Datenträger nicht eingehängt, landete alles am Rechner
    if not ziel.is_dir():
        raise Abgelehnt(f"Den Zielordner gibt es nicht: {ziel} (Datenträger eingehängt?)")
    if meldung := pruefe_ausgeschlossen(ziel):
        raise Abgelehnt(meldung)


def sichere(sammlung: str, orte: wo.Orte, tabellen, datenbank, ziel: Path, passwort: str,
            melde=lambda text: None) -> Path:
    ziel = Path(ziel).resolve()
    pruefe_ziel(ziel)
    gpg.pruefe_neues_passwort(passwort)
    try:
        schema = schema_name(sammlung)
    except ValueError:
        raise Abgelehnt("Keine gültige Sammlungskennung.") from None
    if not (orte.sammlung(sammlung).is_dir() or tabellen.vorhandene(schema)
            or sammlung in datenbank.sammlungen()):
        raise Abgelehnt(f"Die Sammlung {sammlung} gibt es hier nicht.")
    melde("Warte auf einen laufenden Lauf der Pipeline, falls es einen gibt ...")
    with OrdnerAblage(orte.bilder).lauf_sperre(sammlung), datenbank.gesperrt() as stand:
        teil = schreibe(sammlung, orte, tabellen, stand, ziel, passwort, melde)
    # Das Rücklesen braucht die Sperren nicht: Server und Pipeline sind schon wieder frei
    return vollende(teil, passwort, melde)


def schreibe(sammlung: str, orte: wo.Orte, tabellen, stand, ziel: Path, passwort: str,
             melde=lambda text: None) -> Path:
    """Nur unter den Sperren von `sichere` aufrufen. Liefert die noch ungeprüfte .teil-Datei."""
    jetzt = datetime.now(UTC)
    datei = ziel / f"{sammlung}-{jetzt:%Y%m%dT%H%M%S}Z{ENDUNG}"
    teil = datei.with_name(datei.name + ".teil")
    if datei.exists() or teil.exists():
        raise Abgelehnt(f"{datei} gibt es schon. Nichts wird überschrieben.")
    griff = os.open(teil, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(griff, "wb") as ausgabe:
            with gpg.verschluesseln(ausgabe, passwort) as strom, Schreiber(strom) as schreiber:
                _inhalt(schreiber, sammlung, orte, tabellen, stand, jetzt, melde)
            os.fsync(ausgabe.fileno())
    except BaseException:
        teil.unlink(missing_ok=True)  # nur die eigene halbe Datei
        raise
    return teil


def vollende(teil: Path, passwort: str, melde=lambda text: None) -> Path:
    """Erst vollständig zurückgelesen bekommt die Datei ihren Namen."""
    datei = teil.with_name(teil.name.removesuffix(".teil"))
    try:
        melde("Prüfe die geschriebene Datei ...")
        pruefe(teil, passwort)
        if datei.exists():
            raise Abgelehnt(f"{datei} gibt es schon. Nichts wird überschrieben.")
        os.rename(teil, datei)
    except BaseException:
        teil.unlink(missing_ok=True)
        raise
    _schreibe_ordner_fest(datei.parent, melde)
    return datei


def _schreibe_ordner_fest(ordner: Path, melde) -> None:
    """Sonst stünde der neue Name nach einem Stromausfall vielleicht noch nicht auf dem Datenträger."""
    griff = os.open(ordner, os.O_RDONLY)
    try:
        os.fsync(griff)
    except OSError:  # manche Dateisysteme können das nicht
        melde("Hinweis: Der Datenträger bestätigt das Umbenennen nicht; vor dem Abziehen auswerfen.")
    finally:
        os.close(griff)


def _inhalt(schreiber: Schreiber, sammlung: str, orte: wo.Orte, tabellen, stand,
            jetzt: datetime, melde) -> None:
    zeilen = stand.zeilen(sammlung)
    for tabelle, eigene in (zeilen or {}).items():
        schreiber.eintrag(f"datenbank/{tabelle}.jsonl", "".join(
            json.dumps(z, ensure_ascii=False, sort_keys=True) + "\n" for z in eigene).encode())

    if zeilen is None:
        melde("Der Server kennt diese Sammlung nicht: Von seiner Datenbank ist nichts dabei.")
    else:
        anzahl = [f"{t.capitalize()}: {len(zeilen.get(t, []))}" for t in ("aufnahmen", "bilder", "ereignisse")]
        melde(f"Datenbank des Servers, {', '.join(anzahl)}")

    ordner = orte.sammlung(sammlung)
    namen = _dateien(ordner, zeilen, melde)
    for name in namen:
        schreiber.eintrag(f"sammlung/{name}", (ordner / name).read_bytes())
    for name in wo.dateien(orte.pilot(sammlung)):
        schreiber.eintrag(f"pilot/{name}", (orte.pilot(sammlung) / name).read_bytes())
    if orte.besondere.is_file():
        schreiber.eintrag(EIGENE, orte.besondere.read_bytes())
        melde(f"Eigene Listen (besondere.toml) sind mit in der Sicherung: {orte.besondere}")
    else:
        melde(f"Keine eigenen Listen unter {orte.besondere}: Die Sicherung enthält keine.")
    melde(f"{len(namen)} Dateien der Sammlung")

    schema = schema_name(sammlung)
    vorhanden = tabellen.vorhandene(schema)
    angaben, unpassende = {}, []
    for name, spalten in sorted(vorhanden.items()):
        daten = tabellen.lesen(schema, name)
        puffer = io.BytesIO()
        pyarrow.parquet.write_table(daten, puffer)
        schreiber.eintrag(f"tabellen/{name}.parquet", puffer.getvalue())
        angaben[name] = {"zeilen": daten.num_rows, "inhalt": pruefsumme(daten.to_pylist()),
                         "spalten": spalten}
        if unpassend(name, spalten):
            unpassende.append(name)
            melde(f"Hinweis: Die Tabelle {anzeige(name)} passt nicht zum Vertrag dieses Programmstands. "
                  "Sie ist gesichert, die Datei lässt sich mit diesem Werkzeug nicht wiederherstellen.")
    fehlende = sorted(set(vertrag.tabellen()) - set(vorhanden))
    melde(f"{len(angaben)} Tabellen, {sum(a['zeilen'] for a in angaben.values())} Zeilen"
          + (f", nicht vorhanden: {', '.join(fehlende)}" if fehlende else ""))

    schreiber.abschliessen({
        "sammlung": sammlung,
        "erstellt": jetzt.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "programm": _programmstand(),
        "vertrag": {"version": importlib.metadata.version("kolophon-contracts"),
                    "tabellen_sha256": vertrag_sha()},
        "unpassend": unpassende,
        "tabellen": angaben,
        "fehlende_tabellen": fehlende,
        "datenbank": None if zeilen is None else {
            "migrationen": stand.migrationen(),
            "zeilen": {tabelle: len(eigene) for tabelle, eigene in zeilen.items()},
        },
    })


def _fehlende_dateien(zeilen: dict, namen: set[str]) -> int:
    """Einträge der Datenbank, deren Datei nicht in der Ablage liegt.

    `abgelegt/aufnahme-<Kennung>.json` ist nur der Vermerk der Pipeline, wann sie eine Aufnahme
    abgelegt hat, nicht die Aufnahme."""
    abgelegt = [n for n in namen
                if n.startswith("abgelegt/") and not n.startswith("abgelegt/aufnahme-")]

    def fehlt(name: str, datei: str) -> bool:
        return name not in namen and not any(a.endswith(datei) for a in abgelegt)

    return (
        sum(f"bilder/{b['sha256']}.{b['endung']}" not in namen for b in zeilen.get("bilder", []))
        + sum(fehlt(f"eingang/{a['aufnahme']}.json", f"{a['aufnahme']}.json")
              for a in zeilen.get("aufnahmen", []) if a["fertig"])
        + sum(fehlt(f"ereignisse/{e['kennung']}.json", f"{e['kennung']}.json")
              for e in zeilen.get("ereignisse", []))
    )


def _dateien(ordner: Path, zeilen: dict | None, melde) -> list[str]:
    """Der Server schreibt die Datei eines Ereignisses kurz nach dem Eintrag: darauf warten."""
    for versuch in range(_VERSUCHE):
        namen = wo.dateien(ordner)
        fehlen = _fehlende_dateien(zeilen or {}, set(namen))
        if not fehlen:
            return namen
        if versuch < _VERSUCHE - 1:
            time.sleep(_WARTEN)
    melde(f"Hinweis: Zu {fehlen} Einträgen der Datenbank fehlt die Datei in der Ablage. "
          "Gesichert wird, was da ist.")
    return namen


def _programmstand() -> str | None:
    """Der Commit, mit dem gesichert wurde: Mit ihm lässt sich jede Sicherung wiederherstellen."""
    try:
        lauf = subprocess.run(["git", "-C", str(_REPOSITORY), "rev-parse", "HEAD"],
                              capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return lauf.stdout.strip() if lauf.returncode == 0 else None
