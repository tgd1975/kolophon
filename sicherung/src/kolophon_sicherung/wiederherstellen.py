"""Sicherungen in eine leere Umgebung einspielen.

Erst wird alles geprüft: jede Datei vollständig, die Spalten gegen den Vertrag, die Umgebung
leer. Dann die Marke der Pipeline, die Dateien, die Tabellen und zuletzt in einer Transaktion die
Datenbank des Servers samt `stand.json`. Bricht es vor dieser Transaktion ab, bleibt die Marke
liegen und der Server kennt die Sammlung nicht. Danach ist alles da; bliebe nur die Marke
liegen, sagt das eine eigene Meldung.
"""
import contextlib
import os
import tempfile
from pathlib import Path

from kolophon_pipeline.ablage import UNVOLLSTAENDIG, OrdnerAblage, schema_name

from . import archiv, orte as wo
from .datenbank import TABELLEN, programm_migrationen
from .fehler import Abgelehnt
from .inhalt import pruefsumme
from .sicherung import (Sicherung, anzeige, fehlende_spalten, pflichtspalten, pruefe, tabellenname,
                        unpassend, vertrag_sha, zeilen_aus_parquet)

HALB = ("Die Wiederherstellung ist unvollständig abgebrochen. Nichts davon verwenden: in einer "
        "neuen, leeren Umgebung noch einmal wiederherstellen (sicherung/README.md).")
MARKE_BLIEB = ("Eingespielt und geprüft ist alles, nur die Marke ließ sich nicht entfernen: {}. Solange "
               "sie liegt, läuft die Pipeline nicht; die Datei von Hand löschen.")


def wiederherstellen(dateien: list[Path], orte: wo.Orte, tabellen, datenbank, passwort: str,
                     melde=lambda text: None) -> list[str]:
    melde("Prüfe die Sicherung vollständig, noch wird nichts geschrieben ...")
    gesichert = [pruefe(datei, passwort) for datei in dateien]
    eigene = _pruefe_ziel(gesichert, orte, tabellen, datenbank, melde)

    ablage = OrdnerAblage(orte.bilder)
    with contextlib.ExitStack() as sperren:
        for s in gesichert:
            sperren.enter_context(ablage.lauf_sperre(s.sammlung))
        try:
            marken = [orte.sammlung(s.sammlung) / UNVOLLSTAENDIG for s in gesichert]
            for marke in marken:
                marke.write_text("Wiederherstellung läuft oder ist abgebrochen.\n", encoding="utf-8")
            staende = {}
            for s in gesichert:
                melde(f"Schreibe die Sammlung {s.sammlung} ...")
                stand = _schreibe(s, passwort, orte, ablage, tabellen, melde)
                if stand is not None:
                    staende[orte.sammlung(s.sammlung) / "stand.json"] = stand
            _eigene_listen(eigene, orte.besondere, melde)

            def abschluss():
                for pfad, inhalt in staende.items():
                    _lege_ab(pfad, inhalt)

            if mit := [s for s in gesichert if s.datenbank]:
                datenbank.einspielen(
                    {t: [z for s in mit for z in s.datenbank.get(t, [])] for t in TABELLEN},
                    mit[0].verzeichnis["datenbank"]["migrationen"], abschluss)
            else:
                abschluss()
        except BaseException:
            melde(HALB)
            raise
        try:
            for marke in marken:
                marke.unlink()
        except BaseException:
            melde(MARKE_BLIEB.format(", ".join(str(m) for m in marken if m.exists())))
            raise
    # Was das Programm seit der Sicherung dazubekommen hat
    if offen := datenbank.migriere():
        melde(f"Datenbank nachgezogen: {', '.join(offen)}")
    return [s.sammlung for s in gesichert]


def _pruefe_spalten(s: Sicherung, melde) -> None:
    gruende = {}
    for name, angaben in s.verzeichnis["tabellen"].items():
        if grund := unpassend(name, angaben["spalten"]):
            gruende[name] = grund
        elif leer := sorted(pflichtspalten(name) & s.leere.get(name, set())):
            gruende[name] = f"Pflichtspalte {', '.join(leer)} hat leere Werte"
    if gruende:
        text = ("Die Spalten der Sicherung passen nicht zum Vertrag dieses Programmstands:\n  "
                + "\n  ".join(f"{anzeige(name)}: {grund}" for name, grund in gruende.items()))
        if schon := sorted(set(gruende) & set(s.verzeichnis.get("unpassend", []))):
            raise Abgelehnt(
                f"{text}\nSchon beim Sichern passten nicht: {', '.join(map(anzeige, schon))}. Auch der "
                "Stand, mit dem gesichert wurde, kann sie nicht einspielen. Lesen lässt sich die Datei "
                "mit gpg (sicherung/README.md, „Ohne dieses Werkzeug“).")
        stand = s.verzeichnis["programm"] or "unbekannt"
        raise Abgelehnt(f"{text}\nGesichert wurde mit dem Stand {stand}. Mit diesem Stand wiederherstellen.")
    if s.verzeichnis.get("vertrag", {}).get("tabellen_sha256") != vertrag_sha():
        melde("Hinweis: Der Vertrag der Tabellen hat sich seit dieser Sicherung geändert; eingespielt "
              "wird nach dem heutigen.")


def _pruefe_ziel(gesichert: list[Sicherung], orte: wo.Orte, tabellen, datenbank,
                 melde) -> bytes | None:
    """Alles, was die Wiederherstellung ausschließt. Liefert die eigenen Listen."""
    namen = [s.sammlung for s in gesichert]
    if not gesichert or len({schema_name(n) for n in namen}) != len(namen):
        raise Abgelehnt("Je Sammlung genau eine Sicherung angeben.")
    for s in gesichert:
        _pruefe_spalten(s, melde)

    _pruefe_schreibbar(orte.bilder)
    if any(n.startswith("pilot/") for s in gesichert for n in s.verzeichnis["eintraege"]):
        _pruefe_schreibbar(orte.pilot_wurzel)
    if any(s.eigene is not None for s in gesichert) and not orte.besondere.exists():
        _pruefe_schreibbar(orte.besondere.parent)

    belegt = [*wo.belegt(orte), *(f"Tabelle {t}" for t in tabellen.belegt()),
              *(f"Datenbank {t}" for t in datenbank.belegt())]
    if belegt:
        raise Abgelehnt("Wiederhergestellt wird nur in eine leere Umgebung. Hier liegt schon etwas:\n  "
                        + "\n  ".join(belegt[:8]) + ("\n  ..." if len(belegt) > 8 else ""))

    migrationen = [s.verzeichnis["datenbank"]["migrationen"] for s in gesichert if s.datenbank]
    if migrationen:
        programm = programm_migrationen()
        if any(m != migrationen[0] for m in migrationen):
            raise Abgelehnt("Die Sicherungen stammen von verschiedenen Ständen der Datenbank. "
                            "Jede einzeln in eine eigene Umgebung wiederherstellen.")
        if migrationen[0] != programm[:len(migrationen[0])]:
            raise Abgelehnt("Die Sicherung stammt von einem neueren Stand der Datenbank als dieses "
                            "Programm.")
        if not set(datenbank.migrationen()) <= set(migrationen[0]):
            raise Abgelehnt("Die Datenbank hier ist neuer als die der Sicherung: eine frische "
                            "Umgebung nehmen und dort nicht vorher migrieren.")

    listen = sorted((s for s in gesichert if s.eigene is not None),
                    key=lambda s: s.verzeichnis["erstellt"])
    eigene = listen[-1].eigene if listen else None
    if eigene is not None and orte.besondere.exists() and orte.besondere.read_bytes() != eigene:
        raise Abgelehnt(f"{orte.besondere} weicht von der Sicherung ab und wird nicht überschrieben. "
                        "Die Datei vorher beiseitelegen.")
    return eigene


def _pruefe_schreibbar(ordner: Path) -> None:
    """Vor dem ersten Schreiben: Sonst bräche es mittendrin ab, und die Umgebung wäre verbraucht."""
    da = next(p for p in (ordner, *ordner.parents) if p.exists())
    if not da.is_dir() or not os.access(da, os.W_OK | os.X_OK):
        raise Abgelehnt(f"Nach {ordner} lässt sich nicht schreiben. Nichts geschrieben.")


def _eigene_listen(eigene: bytes | None, ziel: Path, melde) -> None:
    """Abweichendes hat `_pruefe_ziel` schon ausgeschlossen."""
    if eigene is None:
        melde("Die Sicherung enthält keine eigenen Listen (besondere.toml).")
    elif ziel.exists():
        melde(f"Eigene Listen: {ziel} hat schon denselben Inhalt.")
    else:
        _lege_ab(ziel, eigene)
        melde(f"Eigene Listen nach {ziel} geschrieben. Damit die Pipeline sie liest, die Zeilen aus "
              "`kolophon-lokal status --env` neu holen.")


def _lege_ab(ziel: Path, inhalt: bytes) -> None:
    """Erst verborgen schreiben, dann umbenennen. Vorhandenes wird nie überschrieben."""
    if ziel.exists():
        raise Abgelehnt(f"{ziel} gibt es schon und wird nicht überschrieben.")
    ziel.parent.mkdir(parents=True, exist_ok=True)
    # Neu angelegt (O_EXCL) und nur für den Besitzer lesbar (0600)
    griff, halb = tempfile.mkstemp(prefix=f".{ziel.name}.", dir=ziel.parent)
    try:
        with os.fdopen(griff, "wb") as datei:
            datei.write(inhalt)
            datei.flush()
            os.fsync(datei.fileno())
        os.replace(halb, ziel)
    finally:  # Klartext bleibt nicht liegen, auch wenn die Platte voll ist
        Path(halb).unlink(missing_ok=True)


def _schreibe(s: Sicherung, passwort: str, orte: wo.Orte, ablage: OrdnerAblage, tabellen,
              melde) -> bytes | None:
    """Dateien und Tabellen einer Sammlung. `stand.json` kommt zurück und wird zuletzt geschrieben."""
    sammlung, schema = s.sammlung, schema_name(s.sammlung)
    angaben = s.verzeichnis["tabellen"]
    ablage.anlegen(sammlung)
    if angaben:
        tabellen.anlegen(schema)
    stand = []

    def je_eintrag(name: str, inhalt: bytes) -> None:
        bereich, rest = name.split("/", 1)
        if name == "sammlung/stand.json":
            stand.append(inhalt)
        elif bereich == "sammlung":
            _lege_ab(orte.sammlung(sammlung) / rest, inhalt)
        elif bereich == "pilot":
            _lege_ab(orte.pilot(sammlung) / rest, inhalt)
        elif bereich == "tabellen":
            tabelle = tabellenname(name)
            soll = angaben[tabelle]
            leer = fehlende_spalten(tabelle, soll["spalten"])
            if leer:
                melde(f"Hinweis: {tabelle}: In der Sicherung fehlen {', '.join(leer)}; sie bleiben leer.")
            if zeilen := zeilen_aus_parquet(inhalt):
                tabellen.einfuegen(schema, tabelle, [dict.fromkeys(leer) | z for z in zeilen])
            jetzt = tabellen.lesen(schema, tabelle).to_pylist()
            gesichert = [{n: w for n, w in z.items() if n not in leer} for z in jetzt]
            if ((len(jetzt), pruefsumme(gesichert)) != (soll["zeilen"], soll["inhalt"])
                    or any(z[n] is not None for z in jetzt for n in leer)):
                raise Abgelehnt(f"Die Tabelle {tabelle} stimmt nach dem Einspielen nicht mit der "
                                "Sicherung überein.")

    archiv.lies(s.datei, passwort, je_eintrag, erwartet=s.verzeichnis["eintraege"])
    melde(f"{len(angaben)} Tabellen, {sum(a['zeilen'] for a in angaben.values())} Zeilen geprüft")
    return stand[0] if stand else None
