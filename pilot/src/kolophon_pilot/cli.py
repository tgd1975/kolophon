"""Der Befehl `kolophon-pilot`: einlesen, vorlage, auswerten. Anleitung in pilot/README.md."""
import argparse
import os
import socket
import sys
import time
import tomllib
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from urllib.parse import urlsplit

from kolophon_lokal.voraussetzungen import pruefe_ausgeschlossen
from kolophon_pipeline import einstellungen, konfiguration, zeit
from kolophon_pipeline import cli as pipeline_cli
from kolophon_pipeline.ablage import OrdnerAblage, schema_name
from kolophon_pipeline.tabellen import Tabellen

from . import auswerten, einlesen, ordner, schaetzung, seite, vorlage
from .fehler import Abgelehnt

_REPOSITORY = Path(__file__).resolve().parents[3]
_UMGEBUNG = ('Zuerst die lokale Umgebung: kolophon-lokal start --umgebung echt, dann eval '
             '"$(uv run --project lokal kolophon-lokal status --umgebung echt --env)". '
             "Siehe pilot/README.md.")
_STAND = ("Läuft die lokale Umgebung? uv run --project lokal kolophon-lokal status --umgebung echt. "
          "Danach denselben Befehl noch einmal.")


def _pruefe_spark() -> None:
    """Vor der Frage nach dem Start: Sonst lägen die Fotos schon ab, und der Lauf hinge."""
    adresse = urlsplit(os.environ.get("SPARK_REMOTE", ""))
    if adresse.scheme != "sc":
        return
    try:
        socket.create_connection((adresse.hostname, adresse.port or 15002), timeout=3).close()
    except OSError:
        raise Abgelehnt(f"Spark antwortet nicht. {_STAND}") from None


def _ist_datenbank(fehler: Exception) -> bool:
    return isinstance(fehler, ConnectionError) or type(fehler).__module__.split(".")[0] in ("pyspark", "grpc")


class Lokal:
    """Anschluss an die lokale Umgebung, so wie `status --env` sie beschreibt."""

    def __init__(self, wurzel: Path | None, schluessel_variable: str):
        self._wurzel, self._schluessel = wurzel, schluessel_variable

    @property
    def wurzel(self) -> Path:
        """Wurzel der Bilder. Zum Auswerten braucht es nur sie, keine Dienste."""
        wert = self._wurzel or os.environ.get("KOLOPHON_BILDER")
        if not wert:
            raise Abgelehnt(f"KOLOPHON_BILDER ist nicht gesetzt. {_UMGEBUNG}")
        return Path(wert).resolve()

    def _einstellungen(self):
        try:
            return einstellungen.lesen(wurzel=self.wurzel)
        except einstellungen.Fehlt as fehler:
            raise Abgelehnt(f"Umgebung unvollständig, {fehler}. {_UMGEBUNG}") from None

    def bereit(self) -> str | None:
        self._einstellungen()
        if not os.environ.get(self._schluessel):
            return (f"{self._schluessel} ist nicht gesetzt. Den Schlüssel laden, siehe "
                    "pilot/README.md.")
        _pruefe_spark()
        return None

    def tabellen(self):
        from kolophon_pipeline.speicher_spark import SparkSpeicher
        from pyspark.sql import SparkSession

        katalog = self._einstellungen().katalog
        _pruefe_spark()
        return SparkSpeicher(SparkSession.builder.getOrCreate(), katalog)

    def lauf(self, sammlung: str) -> int:
        return pipeline_cli.main(
            ["lauf", "--sammlung", sammlung, "--zweck", "aufloesen", "--wurzel", str(self.wurzel)])


def _argumente(argumente):
    gemeinsam = argparse.ArgumentParser(add_help=False)
    gemeinsam.add_argument("--sammlung", default="pilot", help="Vorgabe: pilot")
    gemeinsam.add_argument("--wurzel", type=Path, help="Wurzel der Bilder statt KOLOPHON_BILDER")
    parser = argparse.ArgumentParser(prog="kolophon-pilot", description="Werkzeug für den Pilot")
    befehle = parser.add_subparsers(dest="befehl", required=True)
    start = befehle.add_parser("einlesen", parents=[gemeinsam], help="Fotos einlesen und lesen lassen")
    start.add_argument("ordner", type=Path, help="je Unterordner ein Regalboden oder ein Kasten")
    start.add_argument("--nur-schaetzen", action="store_true", help="nur die Kosten nennen")
    befehle.add_parser("vorlage", parents=[gemeinsam], help="Tabellen und Seiten zum Prüfen von Hand")
    werten = befehle.add_parser("auswerten", parents=[gemeinsam], help="ausgefüllte Vorlagen auswerten")
    werten.add_argument("--endgueltig", action="store_true", help="auch die zurückgehaltenen Böden")
    return parser.parse_args(argumente)


def _konfiguration():
    """Wie die Pipeline: config/ und prompts/, sonst aus KOLOPHON_REGELN und KOLOPHON_PROMPTS."""
    config = Path(os.environ.get("KOLOPHON_REGELN") or _REPOSITORY / "config")
    prompts = Path(os.environ.get("KOLOPHON_PROMPTS") or _REPOSITORY / "prompts")
    with (config / "pilot.toml").open("rb") as offen:
        pilot = tomllib.load(offen)
    return konfiguration.laden(config, prompts), pilot


def _orte(anschluss, sammlung: str) -> tuple[OrdnerAblage, Path]:
    """Die Ablage und der Ordner für die Ergebnisse, beide nur dort, wo Git nichts sieht."""
    wurzel = anschluss.wurzel
    ergebnisse = wurzel.parent / "pilot" / schema_name(sammlung)
    for ordner_ in (wurzel, ergebnisse):
        if meldung := pruefe_ausgeschlossen(ordner_):
            raise Abgelehnt(meldung)
    return OrdnerAblage(wurzel), ergebnisse


def _bestaetigt(eingabe: Callable) -> bool:
    try:
        return eingabe("Starten? Dafür ja tippen: ").strip().lower() == "ja"
    except (EOFError, KeyboardInterrupt):
        return False


def _zusammenfassung(tabellen: Tabellen, meldungen: dict, sekunden: float) -> None:
    auftraege = tabellen.lesen("auftraege")
    for stand, einer, mehrere in (("wartet", "Foto wartet", "Fotos warten"),
                                  ("fehlgeschlagen", "Foto fehlgeschlagen", "Fotos fehlgeschlagen")):
        gruende = Counter(z["fehler"] for z in auftraege if z["stand"] == stand)
        for code, anzahl in sorted(gruende.items(), key=str):
            print(f"{anzahl} {einer if anzahl == 1 else mehrere}: "
                  f"{meldungen.get(code, 'noch nicht verarbeitet')}")
    kosten = sum(z["kosten_usd"] or 0.0 for z in tabellen.lesen("ki_antworten"))
    minuten, rest = divmod(round(sekunden), 60)
    print(f"Dauer des Laufs: {minuten} min {rest} s.")
    print(f"{len(tabellen.lesen('exemplare'))} Bücher erfasst, bisher "
          f"{schaetzung.zahl(kosten)} US-Dollar ausgegeben. Weiter mit: kolophon-pilot vorlage")


def _einlesen(args, anschluss, eingabe: Callable) -> int:
    konfig, pilot = _konfiguration()
    gelesen = ordner.lies(args.ordner, konfig.grenzen)
    anzahl = sum(len(o.fotos) for o in gelesen)
    print(schaetzung.text(schaetzung.schaetze(anzahl, konfig.ki, pilot), konfig.ki))
    if args.nur_schaetzen:
        return 0
    anschluss = anschluss or Lokal(args.wurzel, konfig.ki["schluessel_variable"])
    if meldung := anschluss.bereit():
        raise Abgelehnt(meldung)
    ablage, _ = _orte(anschluss, args.sammlung)
    offen = einlesen.neue(args.sammlung, gelesen, ablage)
    if len(offen) < len(gelesen):
        print(f"Schon eingelesen: {len(gelesen) - len(offen)} Ordner. Schon Gelesenes kostet nicht "
              "noch einmal; die Schätzung oben zählt alle Fotos und liegt deshalb zu hoch.")
    print("Gefragt werden Mistral (kostet) und die Buchkataloge.")
    if not _bestaetigt(eingabe):
        print("Abgebrochen: nichts geschrieben, kein Aufruf.")
        return 1
    einlesen.schreibe(args.sammlung, offen, ablage, konfig.grenzen, zeit.jetzt())
    beginn = time.monotonic()
    if anschluss.lauf(args.sammlung) != 0:
        print(f"Der Lauf ist abgebrochen; nichts wird doppelt angelegt. {_STAND}", file=sys.stderr)
        return 1
    _zusammenfassung(Tabellen(anschluss.tabellen(), schema_name(args.sammlung)),
                     konfig.pipeline["meldungen"], time.monotonic() - beginn)
    return 0


def _vorlage(args, anschluss) -> int:
    konfig, pilot = _konfiguration()
    anschluss = anschluss or Lokal(args.wurzel, konfig.ki["schluessel_variable"])
    ablage, ziel = _orte(anschluss, args.sammlung)
    if ablage.stand_lesen(args.sammlung) is None or not ablage.dateien(args.sammlung, "eingang"):
        raise Abgelehnt("Noch nichts verarbeitet: zuerst `kolophon-pilot einlesen`.")
    tabellen = Tabellen(anschluss.tabellen(), schema_name(args.sammlung))
    alle = vorlage.sammle(tabellen)
    if not alle:
        raise Abgelehnt("Noch nichts verarbeitet: `kolophon-pilot einlesen` noch einmal.")
    zurueck = vorlage.aufteilung(ziel, alle, pilot["zurueckgehalten_anteil"])
    funde = {z["buchruecken"]: z for z in tabellen.lesen("buchruecken")}
    for boden in alle:
        if boden.wartet:
            fotos = "Foto wartet" if boden.wartet == 1 else "Fotos warten"
            print(f"{boden.name}: {boden.wartet} {fotos} noch, keine Vorlage. "
                  "Zuerst `einlesen` noch einmal.")
            continue
        datei = vorlage.datei(ziel, boden.name, zurueck[boden.name])
        wie = vorlage.schreibe_csv(datei, boden)
        if wie == "veraltet":
            print(f"{datei}: ausgefüllt, passt aber nicht mehr zum letzten Lauf. Die Datei bleibt; "
                  "für eine neue Vorlage umbenennen oder verschieben.")
            continue
        blatt = datei.with_suffix(".html")
        # Die Nummern der Seite gehören zur Tabelle: Bleibt diese, bleibt auch die Seite
        if wie == "neu" or not blatt.exists():
            seite.schreibe(blatt, boden, ablage=ablage, sammlung=args.sammlung, funde=funde,
                           grenzen=konfig.grenzen)
        zusatz = " (ausgefüllt, bleibt)" if wie == "bleibt" else ""
        if zurueck[boden.name]:
            zusatz += " (zurückgehalten)"
        print(f"{datei}: {len(boden.buecher)} Bücher{zusatz}")
    vorlage.halte_kosten_fest(ziel, tabellen)
    print("Je CSV die Seite daneben öffnen und je Zeile ein Kreuz setzen, dann: kolophon-pilot auswerten")
    return 0


def _auswerten(args, anschluss) -> int:
    konfig, _ = _konfiguration()
    anschluss = anschluss or Lokal(args.wurzel, konfig.ki["schluessel_variable"])
    _, ziel = _orte(anschluss, args.sammlung)
    text, vollstaendig = auswerten.bericht(ziel, konfig.schwellen, endgueltig=args.endgueltig)
    name = "auswertung-endgueltig.md" if args.endgueltig else "auswertung.md"
    (ziel / name).write_text(text, encoding="utf-8")
    print(text, end="")
    return 0 if vollstaendig else 1


def main(argumente=None, *, anschluss=None, eingabe: Callable = input) -> int:
    """`anschluss` und `eingabe` ersetzen in Tests die Umgebung und die Tastatur."""
    args = _argumente(argumente)
    try:
        try:
            schema_name(args.sammlung)
        except ValueError:
            raise Abgelehnt("--sammlung: Kleinbuchstaben, Ziffern und Bindestrich.") from None
        if args.befehl == "einlesen":
            return _einlesen(args, anschluss, eingabe)
        return {"vorlage": _vorlage, "auswerten": _auswerten}[args.befehl](args, anschluss)
    except Abgelehnt as fehler:
        print(fehler, file=sys.stderr)
        return 2
    except Exception as fehler:
        if not _ist_datenbank(fehler):
            raise
        # Ohne die Meldung der Datenbank: Sie kann Titel aus dem Bestand enthalten
        print(f"Die Datenbank antwortet nicht oder meldet einen Fehler ({type(fehler).__name__}). {_STAND}",
              file=sys.stderr)
        return 2
