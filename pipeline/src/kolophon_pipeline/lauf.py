"""Ein Lauf: dieselben Schritte in derselben Reihenfolge, im Test wie im Echtbetrieb.

Jeder Schritt darf wiederholt werden. Nach einem Abbruch holt der nächste Lauf alles nach.
"""
import logging
from collections.abc import Callable

from . import programm, zeit
from .ablage import OrdnerAblage, schema_name
from .kataloge import KatalogDienst
from .ki import KiDienst
from .konfiguration import Konfiguration
from .kontext import Kontext
from .mitschrift import Mitschrift
from .modell import Bildmodell
from .schritte import (aenderungen, auftraege, bestimmen, eingang, einordnen, ereignisse, finden,
                       gold_verkauf, laeufe, lesen, rueckmeldungen, seiten, silber, spuren, stand,
                       thumbnails, verarbeitet)
from .tabellen import Speicher, Tabellen
from .vorbereiten import bilddatei

protokoll = logging.getLogger("kolophon_pipeline")


def _gold_und_verarbeitet(k: Kontext) -> None:
    verarbeitet.lauf(k, gold_verkauf.lauf(k))


def _nebenbei(schritt: Callable[[Kontext], None]) -> Callable[[Kontext], None]:
    """Für Schritte, von denen kein Ergebnis abhängt: Scheitern sie, geht der Lauf weiter."""
    def lauf_(k: Kontext) -> None:
        try:
            schritt(k)
        except Exception as fehler:
            protokoll.warning("Für den digitalen Zwilling fehlt etwas: %s", type(fehler).__name__)
    return lauf_


SCHRITTE: tuple[tuple[str, Callable], ...] = (
    ("eingang", eingang.lauf),
    ("ereignisse", ereignisse.lauf),
    ("finden", finden.lauf),
    ("lesen", lesen.lauf),
    ("seiten", seiten.lauf),
    ("bestimmen", bestimmen.lauf),
    ("einordnen", einordnen.lauf),
    ("silber", silber.lauf),
    ("spuren", _nebenbei(spuren.lauf)),
    ("gold_verkauf", _gold_und_verarbeitet),  # `verarbeitet` erst danach
    ("auftraege", auftraege.lauf),
    ("rueckmeldungen", rueckmeldungen.lauf),
    ("aenderungen", aenderungen.lauf),
    ("thumbnails", thumbnails.lauf),
    ("laeufe", _nebenbei(laeufe.lauf)),
    ("stand", stand.lauf),
)


def kontext(sammlung: str, *, speicher: Speicher, ablage: OrdnerAblage, konfig: Konfiguration,
            modell: Bildmodell | None, abruf: Callable | None, zweck: str = "aufloesen",
            uhr: Callable = zeit.jetzt, neu: bool = False,
            schlaf: Callable | None = None) -> Kontext:
    tabellen = Tabellen(speicher, schema_name(sammlung))
    kataloge = KatalogDienst(tabellen, konfig.kataloge, abruf, uhr,
                             **({"schlaf": schlaf} if schlaf else {}))
    mitschrift = Mitschrift(
        tabellen, lambda sha, bild: ablage.speichern(sammlung, bilddatei(sha), bild),
        konfig.pipeline["mitschrift_gebuendelt"])
    return Kontext(sammlung, zweck, tabellen, ablage, konfig,
                   KiDienst(tabellen, modell, konfig, uhr, neu=neu, mitschrift=mitschrift), kataloge, uhr)


def anlegen(k: Kontext) -> None:
    """Ordner, Schema, Tabellen und `stand.json`; Vorhandenes bleibt."""
    k.ablage.anlegen(k.sammlung)
    k.tabellen.anlegen()
    stand.anlegen(k)


def _spuelen(k: Kontext, *, warten: bool) -> None:
    try:
        k.ki.beenden(warten=warten)
    finally:
        k.kataloge.spuelen()


def lauf(k: Kontext, nach_schritt: Callable[[str], None] | None = None) -> None:
    with k.ablage.lauf_sperre(k.sammlung):
        anlegen(k)
        k.beginn, k.programm = k.uhr(), programm.stand()
        try:
            for name, schritt in SCHRITTE:
                protokoll.info("Sammlung %s: %s", k.sammlung, name)
                schritt(k)
                if nach_schritt:
                    nach_schritt(name)
        except BaseException as fehler:
            # Bezahlte Antworten gehen auch bei einem Fehler mitten im Schritt nicht verloren. Nach
            # Strg+C ist für die, die noch ausstehen, keine Zeit
            _spuelen(k, warten=isinstance(fehler, Exception))
            raise
        _spuelen(k, warten=True)
