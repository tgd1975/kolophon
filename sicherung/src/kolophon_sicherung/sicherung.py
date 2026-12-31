"""Eine gespeicherte Sicherung vollständig prüfen. Es wird nichts geschrieben."""
import io
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

import kolophon_contracts as vertrag
import pyarrow.parquet
from kolophon_pipeline.ablage import schema_name

from . import archiv
from .datenbank import TABELLEN
from .fehler import Abgelehnt
from .inhalt import pruefsumme

EIGENE = "eigene/besondere.toml"
_WIDERSPRUCH = "Die Sicherung widerspricht ihrem Verzeichnis: {}."
_ERSTELLT = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ")
_PROGRAMM = re.compile(r"[0-9a-f]{40}")


@dataclass
class Sicherung:
    datei: Path
    verzeichnis: dict
    datenbank: dict[str, list[dict]] = field(default_factory=dict)
    eigene: bytes | None = None
    leere: dict[str, set] = field(default_factory=dict)  # je Tabelle die Spalten mit leeren Werten

    @property
    def sammlung(self) -> str:
        return self.verzeichnis["sammlung"]


def anzeige(name) -> str:
    """Namen aus einer Datei nie roh ausgeben: Sie könnten das Terminal steuern."""
    return name if isinstance(name, str) and name.isidentifier() else repr(name)


def vertrag_sha() -> str:
    """Prüfsumme über alle Tabellen des Vertrags, wie sie heute sind."""
    return pruefsumme([vertrag.tabelle(n) for n in vertrag.tabellen()])


def unpassend(tabelle: str, spalten) -> str | None:
    """Warum sich eine Tabelle mit diesen Spalten nicht einspielen lässt; None: Sie passt.

    Fehlen dürfen nur freiwillige Spalten: Das ist der Stand vor `kolophon-pipeline anpassen`,
    und davor wird gesichert.
    """
    if tabelle not in vertrag.tabellen():
        return "kennt der Vertrag nicht"
    soll = {(x["name"], x["typ"]) for x in vertrag.tabelle(tabelle)["spalten"]}
    ist = {tuple(x) for x in spalten}
    fehlen = sorted(pflichtspalten(tabelle) - {n for n, _ in ist})
    unbekannt = sorted(anzeige(n) for n, _ in ist - soll)
    if not fehlen and not unbekannt:
        return None
    return f"fehlt {', '.join(fehlen) or '-'}; unbekannt oder anderer Typ {', '.join(unbekannt) or '-'}"


def pflichtspalten(tabelle: str) -> set[str]:
    return {x["name"] for x in vertrag.tabelle(tabelle)["spalten"] if x["pflicht"]}


def fehlende_spalten(tabelle: str, spalten) -> list[str]:
    """Spalten des Vertrags, die die Sicherung nicht hat."""
    da = {name for name, _ in spalten}
    return [x["name"] for x in vertrag.tabelle(tabelle)["spalten"] if x["name"] not in da]


def zeilen_aus_parquet(inhalt: bytes) -> list[dict]:
    return pyarrow.parquet.read_table(io.BytesIO(inhalt)).to_pylist()


def tabellenname(eintrag: str) -> str:
    return eintrag.removeprefix("tabellen/").removesuffix(".parquet")


def pruefe(datei: Path, passwort: str) -> Sicherung:
    """Entschlüsselt, prüft Prüfsummen, Zeilenzahlen und Inhalt jeder Tabelle."""
    datei = Path(datei)
    if not datei.is_file():
        raise Abgelehnt(f"Die Datei gibt es nicht: {datei}")
    tabellen, datenbank, eigene, leere = {}, {}, [], {}

    def je_eintrag(name: str, inhalt: bytes) -> None:
        try:
            if name.startswith("tabellen/"):
                zeilen = zeilen_aus_parquet(inhalt)
                tabellen[tabellenname(name)] = (len(zeilen), pruefsumme(zeilen))
                leere[tabellenname(name)] = {n for z in zeilen for n, w in z.items() if w is None}
            elif name.startswith("datenbank/"):
                datenbank[name.removeprefix("datenbank/").removesuffix(".jsonl")] = [
                    json.loads(zeile) for zeile in inhalt.splitlines()]
        except (ValueError, TypeError):  # auch die Fehler von pyarrow und json
            raise Abgelehnt(_WIDERSPRUCH.format("ein Eintrag ist nicht lesbar")) from None
        if name.startswith("eigene/"):
            if name != EIGENE:
                raise Abgelehnt(_WIDERSPRUCH.format("unbekannte eigene Datei"))
            eigene.append(inhalt)

    verzeichnis = archiv.lies(datei, passwort, je_eintrag)
    _pruefe_verzeichnis(verzeichnis, tabellen, datenbank)
    return Sicherung(datei, verzeichnis, datenbank, eigene[0] if eigene else None, leere)


def _pruefe_verzeichnis(verzeichnis: dict, tabellen: dict, datenbank: dict) -> None:
    """Passt das Verzeichnis zum Inhalt, und ist gefahrlos, was davon ausgegeben wird?"""
    try:
        sammlung = verzeichnis["sammlung"]
        schema_name(sammlung)
        genannt = {name: (t["zeilen"], t["inhalt"]) for name, t in verzeichnis["tabellen"].items()}
        stand = verzeichnis["datenbank"]
        zahlen = {} if stand is None else stand["zeilen"]
        programm = verzeichnis["programm"]
        gut = (_ERSTELLT.fullmatch(verzeichnis["erstellt"])
               and (programm is None or _PROGRAMM.fullmatch(programm)))
    except (KeyError, TypeError, ValueError, AttributeError):
        raise Abgelehnt(_WIDERSPRUCH.format("das Verzeichnis ist unvollständig")) from None
    if not gut:
        raise Abgelehnt(_WIDERSPRUCH.format("Zeit oder Programmstand haben nicht die erwartete Form"))
    if genannt != tabellen:
        raise Abgelehnt(_WIDERSPRUCH.format("Tabellen, Zeilenzahlen oder Inhalt weichen ab"))
    if zahlen != {name: len(z) for name, z in datenbank.items()}:
        raise Abgelehnt(_WIDERSPRUCH.format("die Datenbank weicht ab"))
    # Nur Zeilen der genannten Sammlung in bekannte Tabellen
    for name, zeilen in datenbank.items():
        if name not in TABELLEN or any(
                not isinstance(z, dict) or z.get(TABELLEN[name]) != sammlung for z in zeilen):
            raise Abgelehnt(_WIDERSPRUCH.format("die Datenbank enthält Fremdes"))
