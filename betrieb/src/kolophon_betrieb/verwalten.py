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
    pruefe: Callable  # (inst, ordner, wechsel=True) -> None oder was ansteht
    im_weg: Callable  # (inst) -> was die Dienste am Start hindert
    delegiere: Callable  # (inst, commit) -> Rückgabewert von `umschalten` aus der Kopie
    warte_bereit: Callable  # (inst) -> True, sobald sich nach Migrationen fragen lässt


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
        if anders := sorted(n for n, w in inst.variablen.items() if vorhanden.variablen.get(n) != w):
            welt.melde(f"Die Dienste behalten die gespeicherten Werte, dieser Aufruf hat andere für: "
                       f"{', '.join(anders)}. Zum Ändern: entfernen, dann neu einrichten.")
        inst = vorhanden
    orte.pruefe(inst)
    with _sperre(inst):
        orte.speichere(inst)
        commit = inst.aktuell or programm.neuester(inst.repo)
        programm.baue(inst, commit, welt.uv, welt.melde)
        if rc := welt.delegiere(inst, commit):
            return rc
        _sage_was_ansteht(orte.lade(inst.ziel), welt)
        return 0


def _sage_was_ansteht(inst, welt):
    """Bei leerer Datenbank oder anstehender Migration startet nichts von selbst zu Ende."""
    welt.melde("Warte auf die Umgebung, um zu prüfen, ob eine Migration ansteht ...")
    if not welt.warte_bereit(inst):
        welt.melde("Ob eine Migration ansteht, ließ sich noch nicht prüfen. 'kolophon-betrieb status' sagt es, "
                   "sobald die Umgebung läuft.")
        return
    if grund := welt.pruefe(inst, inst.programm(inst.aktuell), wechsel=False):
        welt.melde(grund)


def umschalten(inst, commit, welt):
    """Lässt die Dienste aus dem Stand `commit` laufen. Ist das schon so, ändert sich nichts.

    Bricht es irgendwo ab, bringt der nächste Aufruf es zu Ende: `offen` bleibt bis zum Schluss gesetzt.
    """
    ordner = inst.programm(commit)
    ziel = welt.systemd.ordner(inst.fluechtig)
    texte = units.texte(inst, ordner)
    namen = list(texte)
    fremde = [n for n in inst.units if n not in texte]  # von einem anderen Stand
    anders = (any(not (ziel / n).exists() or (ziel / n).read_text() != t for n, t in texte.items())
              or any((ziel / n).exists() or welt.systemd.aktiv(n) for n in fremde))
    wechsel = anders or commit != inst.aktuell or inst.offen

    if anders:  # vor dem Schreiben: Beim Beenden gelten noch die alten Dateien
        _beende(welt, [*namen, *fremde])
    if not any(welt.systemd.aktiv(n) for n in namen):
        for hindernis in welt.im_weg(inst):
            welt.melde(hindernis)
    if wechsel:
        voriger = inst.aktuell if commit != inst.aktuell else inst.voriger
        inst = dataclasses.replace(inst, aktuell=commit, voriger=voriger, offen=True,
                                   units=sorted({*inst.units, *texte}))
        orte.speichere(inst)
    verweis = inst.ziel / "aktuell"
    if not verweis.is_symlink() or verweis.resolve() != ordner.resolve():
        verweis.unlink(missing_ok=True)
        verweis.symlink_to(ordner.relative_to(inst.ziel))
    if wechsel:
        _nimm_weg(inst, welt, ziel, fremde)
        ziel.mkdir(parents=True, exist_ok=True)
        for name, text in texte.items():
            (ziel / name).write_text(text)
        # Auch wenn die Dateien schon stimmen: Ein früherer Aufruf kann genau hier gescheitert sein
        welt.systemd.muss("daemon-reload")
    welt.systemd.muss("enable", *_fluechtig(inst), *namen)
    welt.systemd.muss("start", "--no-block", *namen)
    if wechsel:
        # Nur beim Wechsel: Eine wegen einer Migration vorbereitete Kopie bleibt bis dahin liegen
        programm.raeume_auf(inst, welt.melde)
        orte.speichere(dataclasses.replace(inst, offen=False, units=sorted(texte)))
    welt.melde(f"Die Dienste laufen aus {programm.beschreibung(inst, commit)}. "
               "Ob alles angekommen ist, zeigt 'kolophon-betrieb status'.")
    return 0


def _fluechtig(inst):
    return ["--runtime"] if inst.fluechtig else []


def _beende(welt, namen):
    if laufende := [n for n in reversed(namen) if welt.systemd.aktiv(n)]:
        welt.melde("Beende die Dienste ...")
        # Scheitert das, bleibt alles stehen: Laufendes verlöre sonst sein Programm
        welt.systemd.muss("stop", *laufende)


def _nimm_weg(inst, welt, ziel, namen):
    if vorhandene := [n for n in namen if (ziel / n).exists()]:
        welt.systemd.muss("disable", *_fluechtig(inst), *vorhandene)
        for name in vorhandene:
            (ziel / name).unlink()


def _wechsle(inst, commit, welt):
    ordner = programm.baue(inst, commit, welt.uv, welt.melde)
    welt.melde("Prüfe, ob eine Migration ansteht ...")
    if grund := welt.pruefe(inst, ordner):
        welt.melde(f"Nicht gewechselt, es läuft weiter {programm.beschreibung(inst, inst.aktuell)}.\n{grund}")
        return 1
    return welt.delegiere(inst, commit)


def _bringe_zu_ende(inst, welt):
    """Ein Wechsel ist nach dem Vormerken abgebrochen: `aktuell` ist schon der Stand, auf den er sollte."""
    welt.melde(f"Bringe den abgebrochenen Wechsel zu Ende: {programm.beschreibung(inst, inst.aktuell)}. "
               "Für einen weiteren Wechsel danach noch einmal aufrufen.")
    programm.baue(inst, inst.aktuell, welt.uv, welt.melde)
    return welt.delegiere(inst, inst.aktuell)


def aktualisieren(inst, welt):
    with _sperre(inst):
        if inst.offen:
            return _bringe_zu_ende(inst, welt)
        commit = programm.neuester(inst.repo)
        if commit != inst.aktuell:
            return _wechsle(inst, commit, welt)
        welt.melde(f"Schon auf dem neuesten Stand von main: {programm.beschreibung(inst, commit)}")
        # Trotzdem umschalten: Das stellt fehlende oder geänderte Dienstdateien wieder her
        programm.baue(inst, commit, welt.uv, welt.melde)
        return welt.delegiere(inst, commit)


def zurueck(inst, welt):
    if not inst.voriger:
        raise Abgelehnt("Es gibt keinen vorigen Stand.")
    with _sperre(inst):
        if inst.offen:  # aktuell und voriger sind schon getauscht, `voriger` führte wieder vor
            return _bringe_zu_ende(inst, welt)
        return _wechsle(inst, inst.voriger, welt)


def entfernen(inst, welt):
    """Nimmt Dienste und Programmkopie weg. Daten und Zugangsdaten bleiben.

    Bricht es ab, lässt es sich wiederholen: betrieb.json geht zuletzt.
    """
    orte.pruefe(inst)
    ziel = welt.systemd.ordner(inst.fluechtig)
    namen = sorted({*(inst.unit(d) for d in units.DIENSTE), *inst.units},
                   key=lambda n: n != inst.unit(units.DIENSTE[0]))  # die Umgebung zuerst, beendet wird sie zuletzt
    with _sperre(inst):
        _beende(welt, namen)
        _nimm_weg(inst, welt, ziel, namen)
        welt.systemd.muss("daemon-reload")
        welt.systemd.rufe("reset-failed", *namen)  # scheitert, wenn nichts zurückzusetzen ist
        _loesche_programm(inst, welt.melde)
    welt.melde(f"Dienste und Programmkopie sind weg. Die Daten bleiben in {inst.wurzel}.")
    return 0


def _loesche_programm(inst, melde):
    for eintrag in inst.ziel.iterdir():
        if eintrag.name in (orte.DATEI, "sperre"):
            continue
        if eintrag == inst.staende:
            for stand in eintrag.iterdir():
                programm.loesche_stand(stand, melde)
            with contextlib.suppress(OSError):
                eintrag.rmdir()  # bleibt, wenn Daten darin liegen
        elif eintrag.is_dir() and not eintrag.is_symlink():
            shutil.rmtree(eintrag)
        else:
            eintrag.unlink()
    inst.datei.unlink(missing_ok=True)
    (inst.ziel / "sperre").unlink(missing_ok=True)
    with contextlib.suppress(OSError):
        inst.ziel.rmdir()
        inst.ziel.parent.rmdir()  # nur, wenn leer
