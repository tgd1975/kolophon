"""Ordner je Sammlung zwischen Server und Pipeline (contracts/, Entscheidung 0015).

In Pfade kommen nur geprüfte Kennungen und Prüfsummen. Eine sichtbare Datei ist vollständig:
erst unter einem verborgenen Namen schreiben, dann umbenennen.
"""
import json
import os
import shutil
import tempfile
from pathlib import Path

import kolophon_contracts as vertrag

from . import protokoll
from .bild import MEDIENTYPEN
from .fehler import Fehler
from .speicher import schema_name


class Ablage:
    def __init__(self, wurzel: Path, mindestens_frei: int = 0):
        self.wurzel = Path(wurzel)
        self.mindestens_frei = mindestens_frei  # Bytes, die nach dem Schreiben frei bleiben

    def _ordner(self, sammlung: str) -> Path:
        return self.wurzel / schema_name(sammlung)

    def lege_an(self, sammlung: str) -> None:
        for name in ("bilder", "eingang", "ereignisse"):
            (self._ordner(sammlung) / name).mkdir(parents=True, exist_ok=True)

    def _bild(self, sammlung: str, sha256: str, endung: str) -> Path:
        return self._ordner(sammlung) / "bilder" / f"{sha256}.{endung}"

    def schreibe_bild(self, sammlung: str, sha256: str, endung: str, daten: bytes) -> None:
        self._schreibe(self._bild(sammlung, sha256, endung), daten)

    def bild_da(self, sammlung: str, sha256: str, endung: str) -> bool:
        return self._bild(sammlung, sha256, endung).is_file()

    def lies_bild(self, sammlung: str, sha256: str, groesse: str) -> tuple[bytes, str] | None:
        """Inhalt und Medientyp; `klein` und `gross` schreibt die Pipeline als JPEG."""
        if groesse == "original":
            pfade = [self._bild(sammlung, sha256, endung) for endung in MEDIENTYPEN]
        else:
            pfade = [self._ordner(sammlung) / "bilder" / groesse / f"{sha256}.jpg"]
        for pfad in pfade:
            try:
                return pfad.read_bytes(), MEDIENTYPEN[pfad.suffix[1:]]
            except FileNotFoundError:
                continue
        return None

    def schreibe_abschluss(self, sammlung: str, aufnahme: str, inhalt: dict) -> None:
        vertrag.pruefe("ablage/abschluss", inhalt)
        self._schreibe(self._ordner(sammlung) / "eingang" / f"{aufnahme}.json", _json(inhalt))

    def schreibe_ereignis(self, sammlung: str, kennung: str, inhalt: dict) -> None:
        vertrag.pruefe("ablage/ereignis", inhalt)
        self._schreibe(self._ordner(sammlung) / "ereignisse" / f"{kennung}.json", _json(inhalt))

    def _schreibe(self, ziel: Path, daten: bytes) -> None:
        try:
            if ziel.read_bytes() == daten:
                return
        except FileNotFoundError:
            pass
        ziel.parent.mkdir(parents=True, exist_ok=True)
        if shutil.disk_usage(ziel.parent).free - len(daten) < self.mindestens_frei:
            protokoll.log.error("Zu wenig freier Platz für die Bilder")
            raise Fehler("nicht_bereit")
        _ersetze(ziel, daten)

    def stand_wenn_da(self, sammlung: str) -> dict | None:
        """stand.json der Pipeline, None ohne die Datei. Unbrauchbar heißt nicht bereit."""
        try:
            stand = json.loads((self._ordner(sammlung) / "stand.json").read_bytes())
        except FileNotFoundError:
            return None
        except ValueError:
            raise Fehler("nicht_bereit") from None
        if not vertrag.ist_gueltig("ablage/stand", stand):
            raise Fehler("nicht_bereit")
        return stand

    def stand(self, sammlung: str) -> dict:
        stand = self.stand_wenn_da(sammlung)
        if stand is None:
            raise Fehler("nicht_bereit")
        return stand


def _json(inhalt: dict) -> bytes:
    return json.dumps(inhalt, ensure_ascii=False, sort_keys=True).encode("utf-8")


def _ersetze(ziel: Path, daten: bytes) -> None:
    griff, halb = tempfile.mkstemp(dir=ziel.parent, prefix=".", suffix=".tmp")
    try:
        with os.fdopen(griff, "wb") as datei:
            datei.write(daten)
            datei.flush()
            os.fsync(datei.fileno())
        os.replace(halb, ziel)
    finally:
        Path(halb).unlink(missing_ok=True)
    ordner = os.open(ziel.parent, os.O_RDONLY)
    try:
        os.fsync(ordner)
    finally:
        os.close(ordner)
