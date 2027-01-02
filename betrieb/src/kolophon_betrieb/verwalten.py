"""Einrichten, Stand wechseln und entfernen.

Die Dienstdateien schreibt immer das Programm aus der Kopie, zu der sie gehören (`delegiere`): So passen sie
zusammen, auch wenn der Arbeitsordner gerade auf einem anderen Zweig steht.
"""
import contextlib
import dataclasses
import fcntl
import shutil
from collections.abc import Callable
from dataclasses import dataclass

from . import orte, programm, units
from .fehler import Abgelehnt
from .systemd import Systemd


@dataclass
class Welt:
    """Alles, was nach außen geht. Tests stellen es nach."""

    systemd: Systemd
    uv: Callable
    melde: Callable[[str], None]
    pruefe: Callable  # (inst, ordner) -> None oder warum nicht gewechselt wird
    im_weg: Callable  # (inst) -> was die Dienste am Start hindert
    delegiere: Callable  # (inst, commit) -> Rückgabewert von `umschalten` aus der Kopie


@contextlib.contextmanager
def _sperre(inst):
    inst.ziel.mkdir(parents=True, exist_ok=True)
    with (inst.ziel / "sperre").open("w") as datei:
        try:
            fcntl.flock(datei, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise Abgelehnt("Gerade läuft ein anderer Aufruf von kolophon-betrieb.") from None
        yield


def einrichten(inst, welt):
    """`inst` ohne Stand: die Angaben dieses Aufrufs."""
    vorhanden = orte.lade(inst.ziel)
    if vorhanden:
        for name in ("name", "umgebung", "wurzel", "port", "fluechtig"):
            if getattr(vorhanden, name) != getattr(inst, name):
                raise Abgelehnt(f"Schon eingerichtet mit anderem Wert für {name}: {getattr(vorhanden, name)}. "
                                "Erst 'kolophon-betrieb entfernen', die Daten bleiben.")
        inst = vorhanden
    orte.pruefe(inst)
    with _sperre(inst):
        orte.speichere(inst)
        commit = inst.aktuell or programm.neuester(inst.repo)
        programm.baue(inst, commit, welt.uv, welt.melde)
        return welt.delegiere(inst, commit)


def umschalten(inst, commit, welt):
    """Lässt die Dienste aus dem Stand `commit` laufen. Ist das schon so, ändert sich nichts."""
    ordner = inst.programm(commit)
    ziel = welt.systemd.ordner(inst.fluechtig)
    texte = units.texte(inst, ordner)
    anders = any(not (ziel / n).exists() or (ziel / n).read_text() != t for n, t in texte.items())
    namen = [inst.unit(d) for d in units.DIENSTE]

    if anders:
        vorhandene = [n for n in namen if (ziel / n).exists()]
        if vorhandene:  # vor dem Schreiben: Beim Beenden gelten noch die alten Dateien
            welt.melde("Beende die Dienste ...")
            welt.systemd.muss("stop", *reversed(vorhandene))
    if not any(welt.systemd.aktiv(n) for n in namen):
        for hindernis in welt.im_weg(inst):
            welt.melde(hindernis)
    if commit != inst.aktuell:
        inst = dataclasses.replace(inst, aktuell=commit, voriger=inst.aktuell)
        orte.speichere(inst)
    verweis = inst.ziel / "aktuell"
    if not verweis.is_symlink() or verweis.resolve() != ordner.resolve():
        verweis.unlink(missing_ok=True)
        verweis.symlink_to(ordner.relative_to(inst.ziel))
    if anders:
        ziel.mkdir(parents=True, exist_ok=True)
        for name, text in texte.items():
            (ziel / name).write_text(text)
        welt.systemd.muss("daemon-reload")
        # Nur beim Wechsel: Eine wegen einer Migration vorbereitete Kopie bleibt bis dahin liegen
        programm.raeume_auf(inst)
    welt.systemd.muss("enable", *(["--runtime"] if inst.fluechtig else []), *namen)
    welt.systemd.muss("start", "--no-block", *namen)
    welt.melde(f"Die Dienste laufen aus {programm.beschreibung(inst, commit)}. "
               "Ob alles angekommen ist, zeigt 'kolophon-betrieb status'.")
    return 0


def _wechsle(inst, commit, welt):
    ordner = programm.baue(inst, commit, welt.uv, welt.melde)
    welt.melde("Prüfe, ob eine Migration ansteht. Läuft gerade ein Lauf der Pipeline, dauert das, bis er fertig ist ...")
    if grund := welt.pruefe(inst, ordner):
        welt.melde(f"Nicht gewechselt, es läuft weiter {programm.beschreibung(inst, inst.aktuell)}.\n{grund}")
        return 1
    return welt.delegiere(inst, commit)


def aktualisieren(inst, welt):
    with _sperre(inst):
        commit = programm.neuester(inst.repo)
        if commit == inst.aktuell:
            welt.melde(f"Schon auf dem neuesten Stand von main: {programm.beschreibung(inst, commit)}")
            return 0
        return _wechsle(inst, commit, welt)


def zurueck(inst, welt):
    if not inst.voriger:
        raise Abgelehnt("Es gibt keinen vorigen Stand.")
    with _sperre(inst):
        return _wechsle(inst, inst.voriger, welt)


def entfernen(inst, welt):
    """Nimmt Dienste und Programmkopie weg. Daten und Zugangsdaten bleiben."""
    orte.pruefe(inst)
    ziel = welt.systemd.ordner(inst.fluechtig)
    namen = [inst.unit(d) for d in units.DIENSTE]
    with _sperre(inst):
        vorhandene = [n for n in namen if (ziel / n).exists()]
        if vorhandene:
            welt.melde("Beende die Dienste ...")
            # Scheitert das, bleibt alles stehen: Laufendes verlöre sonst sein Programm
            welt.systemd.muss("disable", *(["--runtime"] if inst.fluechtig else []), "--now", *reversed(vorhandene))
            for name in vorhandene:
                (ziel / name).unlink()
            welt.systemd.muss("daemon-reload")
            welt.systemd.rufe("reset-failed", *vorhandene)  # scheitert, wenn nichts zurückzusetzen ist
        shutil.rmtree(inst.ziel)
        with contextlib.suppress(OSError):
            inst.ziel.parent.rmdir()  # nur, wenn leer
    welt.melde(f"Dienste und Programmkopie sind weg. Die Daten bleiben in {inst.wurzel}.")
    return 0
