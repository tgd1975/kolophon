"""Aus Bronze: welche Exemplare es gibt und was über sie gilt.

Alles wird aus den Rohdaten neu gerechnet; aus Silber zählt nur, was bleiben muss: welcher Fund
und welcher Scan schon zu welchem Exemplar gehört. Nach außen geht hier nichts, außer die
Aufrufer geben mit `hole` und `waehle` Funktionen mit, die Katalog und Modell fragen. So steht
an einer Stelle, was gefragt wird.
"""
import json
from dataclasses import dataclass, field
from datetime import datetime

from kolophon_core.ereignisse import AppEreignis, genannte_ausgaben, je_exemplar
from kolophon_core.status import Status
from kolophon_core.vertragsfelder import gescannte_isbn

from . import ausgaben, bewerten, ids, regale, scanzuordnung
from .auswerten import ausgabe_bestimmen, auswerten
from .bildstand import bildstand
from .exemplar import Exemplar
from .herkunft import buch_exemplare, regal_exemplare
from .kontext import Kontext
from .schritte.dateien import abgelegte_nachfotos, abschluesse
from .vorbereiten import fund_kennung


@dataclass
class Bestand:
    exemplare: dict[str, Exemplar]
    regale: regale.Regale
    ausgaben: dict[str, dict]  # alle bekannten Zeilen aus `ausgaben`
    bild_exemplare: dict[str, set[str]]
    fertig: dict[str, bool]  # je Bild; True auch für endgültig gescheiterte
    gescheitert: dict[str, str]  # je Bild der Fehlercode
    aufnahmen: list[dict]  # alle, in ihrer Reihenfolge
    standorte: dict[str, dict]  # je Aufnahme
    offene: list[AppEreignis]
    buecher: dict[str, int]  # je Regalbild: Funde der jüngsten geltenden Antwort
    ortsscans: dict[str, str] = field(default_factory=dict)  # Scan am Regal -> Exemplar
    ereignisse: list[AppEreignis] = field(default_factory=list)  # die hier gerechnet sind
    ziele: dict[str, set[str]] = field(default_factory=dict)  # je Ereignis die Exemplare
    abgelehnt: frozenset[str] = frozenset()  # fehlerhafte Ereignisse
    nachfotos_offen: set[str] = field(default_factory=set)  # Exemplare, deren Fotos noch warten
    fotos_gescheitert: set[str] = field(default_factory=set)  # Exemplare, ein Foto ganz unlesbar
    nachfotos_verarbeitet: set[str] = field(default_factory=set)  # Aufnahmen, über die Gold Bescheid weiß
    abgelegt_um: dict[str, datetime] = field(default_factory=dict)  # je Exemplar das jüngste abgelegte

    def katalog_offen(self) -> set[str]:
        """Exemplare, deren Abfrage noch aussteht: Sie sind noch nicht geprüft."""
        # Auch solange die Wahl der Ausgabe aussteht: Danach ist über das Buch mehr bekannt
        return {n for n, e in self.exemplare.items() if e.wahl.abfrage == "offen" or e.wahl_offen}


def _einmal_je_exemplar(eintraege: list) -> list:
    """Nennt eine Freigabe ein Exemplar zweimal, gilt die letzte Ausgabe."""
    je: dict = {}
    for i, x in enumerate(eintraege):
        kennung = x.get("exemplar") if isinstance(x, dict) else None
        if kennung is None:
            je[i] = x
        elif x.get("ausgabe") or kennung not in je:
            je[kennung] = x
    return list(je.values())


def app_ereignisse(k: Kontext) -> list[AppEreignis]:
    ergebnis = []
    for z in k.tabellen.lesen("ereignisse"):
        daten = json.loads(z["daten"])
        if z["art"] == "freigegeben" and isinstance(daten.get("exemplare"), list):
            daten["exemplare"] = _einmal_je_exemplar(daten["exemplare"])
        ergebnis.append(AppEreignis(
            z["ereignis"], z["geraet"], z["zeitpunkt"], z["art"], daten, z["empfangen"]))
    return ergebnis


def _standorte(aufnahmen: list[dict]) -> dict[str, dict]:
    return {
        a["aufnahme"]: {n: a[n] for n in ("raum", "kasten", "boden", "reihe", "position")}
        for a in aufnahmen
    }


def _grundlage(k: Kontext) -> tuple[Bestand, list[dict]]:
    """Der Bestand ohne Exemplare und die fertigen Aufnahmen."""
    aufnahmen = sorted(k.tabellen.lesen("aufnahmen"), key=lambda a: (a["abgeschlossen"], a["aufnahme"]))
    fotos = {f["bild"]: f for f in k.tabellen.lesen("fotos")}
    zeilen = {z["buchruecken"]: z for z in k.tabellen.lesen("buchruecken")}

    fertig, gescheitert, geltend, buecher, fertige = {}, {}, {}, {}, []
    for a in aufnahmen:
        for bild in a["bilder"]:
            stand = bildstand(k, a["art"], bild, fotos[bild]["sha256"], zeilen)
            fertig[bild] = stand.fertig
            if stand.fehler:
                gescheitert[bild] = stand.fehler
            geltend[bild] = stand.antworten
            if stand.antworten:
                buecher[bild] = len(
                    {fund_kennung(bild, r["rahmen"]) for r in stand.antworten[-1].daten["buchruecken"]})
        if all(fertig[bild] for bild in a["bilder"]):
            fertige.append(a)

    standorte = _standorte(aufnahmen)
    regal = [a for a in fertige if a["art"] != "buch"]
    b = Bestand(
        {}, regale.zuordnen(k, regal, fotos, standorte, geltend),
        {z["ausgabe"]: z for z in k.tabellen.lesen("ausgaben")}, {}, fertig, gescheitert, aufnahmen,
        standorte, [], buecher,
    )
    return b, fertige


def _fotos(k: Kontext, b: Bestand) -> None:
    """Sobald alle Exemplare feststehen, auch die nur gescannten: was aus den Fotos geworden ist,
    die nur ein Buch zeigen."""
    b.nachfotos_offen = {e for e, _ in scanzuordnung.wartende_aufnahmen(k, b) if e}
    for a in b.aufnahmen:
        if a["art"] != "buch":
            continue
        kennung = a["exemplar"] or ids.kennung("exemplar", "aufnahme", a["aufnahme"])
        e = b.exemplare.get(kennung)
        # Nur was eingerechnet ist: Es ist ganz gelesen oder endgültig gescheitert
        if e is None or a["aufnahme"] not in e.aufnahmen:
            continue
        if a["exemplar"]:
            b.nachfotos_verarbeitet.add(a["aufnahme"])
        if any(bild in b.gescheitert for bild in a["bilder"]):
            b.fotos_gescheitert.add(kennung)
    # Eine abgelegte Aufnahme wird nie mehr gelesen, außer der Server schreibt sie noch einmal
    noch = {a["aufnahme"] for a in b.aufnahmen} | {d["aufnahme"] for d in abschluesse(k)}
    for aufnahme, exemplar, wann in abgelegte_nachfotos(k):
        if aufnahme in noch:
            continue
        if exemplar is None:
            # Welches Buch, weiß nur der Server: Er soll es nicht für immer ausblenden
            b.nachfotos_verarbeitet.add(aufnahme)
        elif exemplar in b.exemplare:
            b.nachfotos_verarbeitet.add(aufnahme)
            b.fotos_gescheitert.add(exemplar)
            b.abgelegt_um[exemplar] = max(wann, b.abgelegt_um.get(exemplar, wann))


def zusammensetzen(k: Kontext, hole=None, waehle=None, alle_bestimmen=None) -> Bestand:
    """`alle_bestimmen(k, [(exemplar, isbn)])` bestimmt die Ausgaben auf einmal statt mit `hole` und
    `waehle` nacheinander; Scans am Regal nehmen immer die beiden."""
    hole = hole or k.kataloge.gespeichert
    waehle = waehle or (lambda e, eingabe, text, anzahl: k.ki.gespeichert("ausgabe_waehlen", eingabe))
    b, fertige = _grundlage(k)
    ereignisse = b.ereignisse = app_ereignisse(k)
    regal_exemplare(k, b, [a for a in fertige if a["art"] != "buch"])
    buch_exemplare(k, b, [a for a in fertige if a["art"] == "buch"], ereignisse)

    # Die ISBN vom Barcode; Ausgaben braucht es dafür nicht
    vorab = je_exemplar(ereignisse, b.regale.rahmen, {}).je_exemplar
    exemplare = [(e, gescannte_isbn([*vorab.get(kennung, ()), *e.barcodes]))
                 for kennung, e in b.exemplare.items()]
    if alle_bestimmen:
        alle_bestimmen(k, exemplare)
    else:
        for e, isbn in exemplare:
            ausgabe_bestimmen(k, e, isbn, hole, waehle)
    for e in b.exemplare.values():
        for z in e.wahl.kandidaten:
            b.ausgaben[z["ausgabe"]] = z
    # Was ein Mensch bestätigt hat, bleibt, auch wenn keine Suche es mehr nennt. Nur dann werden alle
    # gespeicherten Antworten gelesen
    if fehlen := genannte_ausgaben(ereignisse) - b.ausgaben.keys():
        b.ausgaben |= ausgaben.nachschlagen(fehlen, k.kataloge.gespeicherte_saetze())

    korrekturen = {x.kennung for x in ereignisse if x.art == "angabe_korrigiert"}
    # Die Bibliothek verkauft nichts: Ihre Bücher sind von Anfang an vorhanden
    start = Status.VORHANDEN if k.zweck == "bibliothek" else Status.OFFEN
    ereignisse = scanzuordnung.zuordnen(k, b, ereignisse, korrekturen, start, hole, waehle)
    _fotos(k, b)

    zuordnung = je_exemplar(ereignisse, b.regale.rahmen, b.ausgaben)
    b.offene = list(zuordnung.offen)
    b.abgelehnt = frozenset(zuordnung.abgelehnt)
    for kennung, eigene in zuordnung.je_exemplar.items():
        for x in eigene:
            b.ziele.setdefault(x.kennung, set()).add(kennung)
    for kennung, e in b.exemplare.items():
        e.ereignisse = list(zuordnung.je_exemplar.get(kennung, ())) + e.barcodes
        auswerten(b, e, korrekturen, k.konfig.schwellen, start)
    bewerten.bewerten(k, b)
    return b


def holen(k: Kontext) -> Bestand:
    """Je Lauf einmal zusammengesetzt; ein einzeln aufgerufener Schritt rechnet selbst."""
    if k.bestand is None:
        k.bestand = zusammensetzen(k)
    return k.bestand
