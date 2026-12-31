"""Der Inhalt einer Sicherung: ein tar mit dem Verzeichnis als letztem Eintrag.

    verschlüsselt( datenbank/<tabelle>.jsonl, sammlung/…, pilot/…, eigene/…,
                   tabellen/<tabelle>.parquet, verzeichnis.json )

Das Verzeichnis nennt je Eintrag Größe und Prüfsumme. Es entsteht nichts Unverschlüsseltes auf
der Platte: Geschrieben wird direkt in gpg.
"""
import contextlib
import hashlib
import io
import json
import tarfile
import time
from collections.abc import Callable, Iterator
from pathlib import Path, PurePosixPath
from typing import BinaryIO

from . import gpg
from .fehler import Abgelehnt

FORMAT = 1
# Größter Eintrag: Jeder liegt beim Sichern und Prüfen ganz im Arbeitsspeicher. Fotos begrenzt
# config/grenzen.toml auf wenige Megabyte, die Tabellen einer Sammlung bleiben weit darunter.
MAX_EINTRAG = 1 << 30
VERZEICHNIS = "verzeichnis.json"
# Die einzige tar-Angabe, die `Schreiber` selbst braucht: lange Namen und Umlaute
_KOPFDATEN = {"path"}
_BEREICHE = ("datenbank", "sammlung", "pilot", "eigene", "tabellen")
_BESCHAEDIGT = "Die Sicherung ist beschädigt oder unvollständig: {}."


def pruefe_name(name: str) -> str:
    """Nur relative Pfade unter einem der Bereiche, ohne `..` und ohne Verstecktes."""
    teile = PurePosixPath(name).parts
    if (name != "/".join(teile) or "\\" in name or "\0" in name or len(teile) < 2
            or teile[0] not in _BEREICHE or any(t.startswith(".") or t == "/" for t in teile)):
        raise Abgelehnt(_BESCHAEDIGT.format("unzulässiger Name eines Eintrags"))
    return name


class Schreiber:
    def __init__(self, strom: BinaryIO):
        self._tar = tarfile.open(fileobj=strom, mode="w|", format=tarfile.PAX_FORMAT)
        self.eintraege: dict[str, dict] = {}

    def __enter__(self) -> "Schreiber":
        return self

    def __exit__(self, *fehler) -> None:
        # Auch bei einem Abbruch schließen, solange gpg noch offen ist. Die halbe Datei fällt weg.
        with contextlib.suppress(OSError):
            self._tar.close()

    def _anhaengen(self, name: str, inhalt: bytes) -> None:
        eintrag = tarfile.TarInfo(name)
        eintrag.size, eintrag.mode, eintrag.mtime = len(inhalt), 0o600, int(time.time())
        self._tar.addfile(eintrag, io.BytesIO(inhalt))

    def eintrag(self, name: str, inhalt: bytes) -> None:
        if len(inhalt) > MAX_EINTRAG:  # sonst entstünde eine Datei, die sich nicht lesen lässt
            raise Abgelehnt(f"{name} ist zu groß für eine Sicherung.")
        if pruefe_name(name) in self.eintraege:
            raise ValueError("Eintrag doppelt")
        self._anhaengen(name, inhalt)
        self.eintraege[name] = {"bytes": len(inhalt), "sha256": hashlib.sha256(inhalt).hexdigest()}

    def abschliessen(self, verzeichnis: dict) -> None:
        werte = {"format": FORMAT, **verzeichnis, "eintraege": self.eintraege}
        self._anhaengen(VERZEICHNIS, json.dumps(werte, ensure_ascii=False, indent=1).encode())


def _eintraege(strom: BinaryIO) -> Iterator[tuple[str, bytes]]:
    """Name und Inhalt je Eintrag. Nur Fehler beim Lesen selbst heißen „beschädigt“."""
    try:
        with tarfile.open(fileobj=strom, mode="r|") as tar:
            for eintrag in tar:
                # Dünn besetzt: Wenige Bytes in der Datei dehnten sich beim Lesen beliebig aus
                if not eintrag.isreg() or eintrag.issparse():
                    raise Abgelehnt(_BESCHAEDIGT.format("unerwarteter Eintrag"))
                # Was darüber hinaus im Kopf steht, deckt keine Prüfsumme ab
                if set(eintrag.pax_headers) - _KOPFDATEN:
                    raise Abgelehnt(_BESCHAEDIGT.format("unerwartete Angaben zu einem Eintrag"))
                if eintrag.size > MAX_EINTRAG:
                    raise Abgelehnt(_BESCHAEDIGT.format("ein Eintrag ist zu groß"))
                yield eintrag.name, tar.extractfile(eintrag).read()
    except (tarfile.TarError, ValueError):
        raise Abgelehnt(_BESCHAEDIGT.format("nicht lesbar")) from None


def lies(datei: Path, passwort: str, je_eintrag: Callable[[str, bytes], None],
         erwartet: dict | None = None) -> dict:
    """Ruft `je_eintrag` je Eintrag und liefert das Verzeichnis.

    Kommt die Funktion zurück, ist die Datei unversehrt und vollständig. Beim ersten Durchgang
    darf `je_eintrag` deshalb nichts schreiben. Beim zweiten nennt `erwartet` die Einträge aus
    dem ersten: Dann wird nur weitergereicht, was schon davor zur Prüfsumme passt.
    """
    gesehen: dict[str, dict] = {}
    verzeichnis = None
    with gpg.entschluesseln(datei, passwort) as strom:
        for name, inhalt in _eintraege(strom):
            if verzeichnis is not None or name in gesehen:
                raise Abgelehnt(_BESCHAEDIGT.format("unerwarteter Eintrag"))
            if name == VERZEICHNIS:
                try:
                    verzeichnis = json.loads(inhalt)
                except ValueError:
                    raise Abgelehnt(_BESCHAEDIGT.format("Verzeichnis nicht lesbar")) from None
                continue
            pruefe_name(name)
            gesehen[name] = {"bytes": len(inhalt), "sha256": hashlib.sha256(inhalt).hexdigest()}
            if erwartet is not None and erwartet.get(name) != gesehen[name]:
                raise Abgelehnt(_BESCHAEDIGT.format("seit der Prüfung verändert"))
            je_eintrag(name, inhalt)
    if not isinstance(verzeichnis, dict):
        raise Abgelehnt(_BESCHAEDIGT.format("das Verzeichnis fehlt"))
    if verzeichnis.get("format") != FORMAT:
        raise Abgelehnt("Diese Sicherung hat ein Format, das dieses Programm nicht kennt.")
    if verzeichnis.get("eintraege") != gesehen:
        raise Abgelehnt(_BESCHAEDIGT.format("Einträge und Prüfsummen passen nicht zum Verzeichnis"))
    return verzeichnis
