"""Die ausgefüllten Vorlagen je Sprache, gegen die Schwellen in config/schwellen.toml.

Gelesen wird je Boden genau seine CSV. Fehlt ein Boden, wartet ein Kasten oder hat ein Lauf seit
der Vorlage etwas geändert, gibt es kein Urteil.
"""
import json
import re
from dataclasses import dataclass, field, fields
from pathlib import Path

from kolophon_core.schwellen import Schwellen
from kolophon_core.vergleich import sprachkuerzel

from . import csvdatei
from .fehler import Abgelehnt
from .schaetzung import zahl
from .tabellendatei import Zeile, lies

URTEILE = ("richtig", "falsch", "erfunden", "übersehen")
_KEIN_KREUZ = {"", "0", "-", "nein"}
_SPRACHE = re.compile(r"[a-z]{2,3}")


@dataclass
class Zahlen:
    richtig: int = 0
    falsch: int = 0
    erfunden: int = 0
    uebersehen: int = 0
    bestimmt: int = 0  # davon mit einer Ausgabe aus dem Katalog

    @property
    def buecher(self) -> int:
        return self.richtig + self.falsch + self.erfunden + self.uebersehen


@dataclass
class Ergebnis:
    je_sprache: dict[str, Zahlen] = field(default_factory=dict)
    fehler: list[str] = field(default_factory=list)
    offen: int = 0  # Zeilen ohne Kreuz
    nicht_gewertet: int = 0


def zaehle(zeilen: list[Zeile]) -> Ergebnis:
    e = Ergebnis()
    for z in zeilen:
        wo = f"{z.datei}, Zeile {z.nummer}"
        kreuze = [s for s in (*URTEILE, "nicht_werten") if z.get(s, "").strip().lower() not in _KEIN_KREUZ]
        if not kreuze:
            e.offen += 1
            continue
        if len(kreuze) > 1:
            e.fehler.append(f"{wo}: nur ein Kreuz, nicht {' und '.join(kreuze)}.")
            continue
        urteil = kreuze[0]
        if urteil == "nicht_werten":
            e.nicht_gewertet += 1
            continue
        sprache = sprachkuerzel(z.get("sprache", "").strip())
        if not _SPRACHE.fullmatch(sprache):
            e.fehler.append(f"{wo}: Die Sprache fehlt oder ist kein Kürzel wie de, en oder ru.")
            continue
        zahlen = e.je_sprache.setdefault(sprache, Zahlen())
        name = "uebersehen" if urteil == "übersehen" else urteil
        setattr(zahlen, name, getattr(zahlen, name) + 1)
        zahlen.bestimmt += bool(z.get("bestimmter_titel", "").strip())
    return e


def urteil(z: Zahlen, je_buecher: int, falsche: int, erfundene: int) -> str:
    """Je `je_buecher` Bücher höchstens so viele nicht richtige und erfundene Titel.

    Falsch, erfunden und übersehen sind alle nicht richtig: Das Konzept verlangt 90 % richtige.
    Bei weniger Büchern gibt es kein Urteil, außer es sind schon mehr Titel erfunden als erlaubt.
    """
    if z.buecher < je_buecher:
        return "nicht bestanden" if z.erfunden > erfundene else "zu wenige Bücher"
    passt = (z.buecher - z.richtig <= z.buecher * falsche // je_buecher
             and z.erfunden <= z.buecher * erfundene // je_buecher)
    return "bestanden" if passt else "nicht bestanden"


def _tabelle(e: Ergebnis, s: Schwellen, hindernisse: list[str]) -> list[str]:
    zeilen = ["| Sprache | Bücher | richtig | falsch | erfunden | übersehen | im Katalog gefunden | Urteil |",
              "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    gesamt, urteile = Zahlen(), {}
    for sprache, z in sorted(e.je_sprache.items()):
        urteile[sprache] = "offen" if e.offen or hindernisse else urteil(
            z, s.titel_je_sprache, s.falsche_titel_hoechstens, s.erfundene_titel_hoechstens)
        for f in fields(Zahlen):
            setattr(gesamt, f.name, getattr(gesamt, f.name) + getattr(z, f.name))
    for name, z in [*sorted(e.je_sprache.items()), ("gesamt", gesamt)]:
        zeilen.append(f"| {name} | {z.buecher} | {z.richtig} | {z.falsch} | {z.erfunden} | "
                      f"{z.uebersehen} | {z.bestimmt} | {urteile.get(name, '')} |")

    zu_wenige = [n for n, u in urteile.items() if u == "zu wenige Bücher"]
    offen = [f"{e.offen} {'Zeile' if e.offen == 1 else 'Zeilen'} noch ohne Kreuz"] if e.offen else []
    if hindernisse or offen:
        ergebnis = f"kein Urteil, {'; '.join([*hindernisse, *offen])}"
    elif "nicht bestanden" in urteile.values():
        ergebnis = "nicht bestanden"
    elif "bestanden" in urteile.values():
        ergebnis = "bestanden"
    else:
        ergebnis = f"kein Urteil, keine Sprache hat {s.titel_je_sprache} Bücher"
    if zu_wenige:
        ergebnis += f" (zu wenige Bücher für ein Urteil: {', '.join(zu_wenige)})"
    return [*zeilen, "", f"Ergebnis: {ergebnis}"]


def _kosten(werte: dict) -> str:
    je = zahl(werte["kosten_usd"] / werte["buecher"], 3) if werte["buecher"] else "–"
    return (f"KI-Kosten: {zahl(werte['kosten_usd'])} US-Dollar für {werte['buecher']} erfasste Bücher, "
            f"{je} US-Dollar je Buch.")


def _lies_alle(dateien: list[Path]) -> Ergebnis:
    zeilen = []
    for datei in dateien:
        eigene = lies(datei)
        if eigene and not set(URTEILE) <= set(eigene[0]):
            raise Abgelehnt(f"{datei}: Die Spalten {', '.join(URTEILE)} fehlen; das ist keine Vorlage.")
        zeilen += eigene
    e = zaehle(zeilen)
    if e.fehler:
        raise Abgelehnt(*e.fehler)
    return e


def _anzahl_boeden(anzahl: int) -> str:
    return f"{anzahl} {'Boden' if anzahl == 1 else 'Böden'}"


def bericht(ordner: Path, schwellen: Schwellen, *, endgueltig: bool,
            lauf_stand: str | None) -> tuple[str, bool]:
    """Der Bericht und ob er vollständig ist: jeder Boden da und jede Zeile geprüft.

    `lauf_stand` ist der Stand des letzten Laufs. Ohne `endgueltig` werden die zurückgehaltenen
    Böden nicht einmal gelesen.
    """
    try:
        zuteilung = json.loads((ordner / "zurueckgehalten.json").read_text(encoding="utf-8"))
        stand = json.loads((ordner / "vorlage.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise Abgelehnt("Noch keine Vorlage zum Auswerten: zuerst `kolophon-pilot vorlage` "
                        "und ausfüllen.") from None
    vorlagen = {csvdatei.datei(ordner, n, zuteilung[n]): zuteilung[n]
                for n in sorted(stand["boeden"])}
    gewertet = [d for d, zurueck in vorlagen.items() if endgueltig or not zurueck]
    zurueck = [d for d, z in vorlagen.items() if z]
    fremde = sorted(set((ordner / "vorlage").rglob("*.csv")) - set(vorlagen))

    hindernisse = [f"{d.relative_to(ordner)} fehlt" for d in gewertet if not d.exists()]
    if stand["wartet"]:
        hindernisse.append(f"von {', '.join(stand['wartet'])} warten noch Fotos (zuerst `einlesen`, "
                           "dann `vorlage`)")
    if stand["lauf"] != lauf_stand:
        hindernisse.append("seit der letzten Vorlage hat ein Lauf etwas geändert (zuerst "
                           "`kolophon-pilot vorlage`)")
    e = _lies_alle([d for d in gewertet if d.exists()])

    zeilen = [f"# Auswertung des Pilots{' (endgültig)' if endgueltig else ''}", ""]
    if not endgueltig:
        zeilen += [f"{_anzahl_boeden(len(zurueck))} zurückgehalten und nicht gewertet; dafür "
                   "`auswerten --endgueltig`.", ""]
    elif not hindernisse:
        zeilen += ["Gewertet sind alle Böden.", ""]
    zeilen += [
        *_tabelle(e, schwellen, hindernisse), "",
        f"Schwelle (config/schwellen.toml): je {schwellen.titel_je_sprache} Bücher einer Sprache höchstens "
        f"{schwellen.falsche_titel_hoechstens} nicht richtig (falsch, erfunden oder übersehen) und "
        f"höchstens {schwellen.erfundene_titel_hoechstens} erfunden. Mehr erfundene fallen auch bei "
        "weniger Büchern durch.",
        "",
        f"Nicht gewertete Zeilen: {e.nicht_gewertet}.",
        "",
        _kosten(stand),
    ]
    if fremde:
        namen = ", ".join(str(d.relative_to(ordner)) for d in fremde)
        zeilen += ["", f"Gehört zu keinem Boden und ist nicht gezählt: {namen}."]
    if endgueltig and zurueck:
        eigene = _lies_alle([d for d in zurueck if d.exists()])
        zeilen += ["", f"## Nur die zurückgehaltenen Böden ({_anzahl_boeden(len(zurueck))})", "",
                   *_tabelle(eigene, schwellen, hindernisse)]
    return "\n".join(zeilen) + "\n", not e.offen and not hindernisse
