"""Aus Bronze: welche Exemplare es gibt und was über sie gilt.

Alles wird aus den Rohdaten neu gerechnet; aus Silber zählt nur, was bleiben muss: welche Sichtung
schon zu welchem Exemplar gehört (Tabelle `sichtungen`, `umstellung`). Nach außen geht hier nichts, außer die
Aufrufer geben mit `hole` und `waehle` Funktionen mit, die Katalog und Modell fragen. So steht
an einer Stelle, was gefragt wird.
"""
import copy
import json
from dataclasses import dataclass, field, replace
from datetime import datetime

from kolophon_core.ereignisse import AppEreignis, genannte_ausgaben, je_exemplar
from kolophon_core.sichtungen import Wie
from kolophon_core.sperre import neu_zu_entscheiden
from kolophon_core.status import Status
from kolophon_core.vertragsfelder import gescannte_isbn

from . import ausgaben, bewerten, regale, scanzuordnung, umstellung
from . import zeilen as umstell_zeilen
from .auswerten import ausgabe_bestimmen, auswerten
from .bildstand import bildstand
from .exemplar import Exemplar
from .herkunft import buch_exemplare, regal_exemplare
from .kontext import Kontext
from .rueckenvergleich import Vergleiche
from .schritte.dateien import abgelegte_nachfotos, abschluesse
from .sichten import offene_abfrage
from .umstellung import Umstellung, ist_platzhalter
from .vorbereiten import fund_kennung

# Eine Sichtung, die zu einem vorhandenen Buch kam (Regel 9)
_ZUGEORDNET = (Wie.PLATZ, Wie.FACH, Wie.UMGESTELLT, Wie.GENANNT, Wie.ANTWORT)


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
    bisher: dict[str, str] = field(default_factory=dict)  # je Fund, wem er vor diesem Lauf gehörte
    umstellung: Umstellung | None = None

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


def _grundlage(
    k: Kontext, aufnahmen: list[dict], bisher: dict[str, str], nur_sichtung: frozenset[str],
) -> tuple[Bestand, list[dict]]:
    """Der Bestand ohne Exemplare und die fertigen Aufnahmen. `bisher`: je Fund, wem er gehört
    (`zeilen.funde_bisher`)."""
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
        {}, regale.zuordnen(k, regal, fotos, standorte, geltend, bisher, nur_sichtung),
        {z["ausgabe"]: z for z in k.tabellen.lesen("ausgaben")}, {}, fertig, gescheitert, aufnahmen,
        standorte, [], buecher, bisher=bisher,
    )
    return b, fertige


def _fotos(k: Kontext, b: Bestand) -> None:
    """Sobald alle Exemplare feststehen, auch die nur gescannten: was aus den Fotos geworden ist,
    die nur ein Buch zeigen."""
    b.nachfotos_offen = {e for e, _ in scanzuordnung.wartende_aufnahmen(k, b) if e}
    for a in b.aufnahmen:
        if a["art"] != "buch":
            continue
        kennung = a["exemplar"] or b.umstellung.buecher.get(a["aufnahme"])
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


def _vorgemerkt(k: Kontext, b: Bestand) -> None:
    """Was Vormerkungen beim Umstellen sperren (Regeln 8 und 9), und die Bilder offener Sichtungen."""
    u = b.umstellung
    vormerkungen = [x for x in b.ereignisse if x.art == "vorgemerkt" and isinstance(x.daten.get("bild"), str)]
    aufnahme_je_fund = {z["buchruecken"]: (z["aufnahme"], z["bild"]) for z in k.tabellen.lesen("buchruecken")}
    funde: dict[tuple, set[str]] = {}
    for fund, wem in b.regale.zuordnung.items():
        aufnahme, bild = aufnahme_je_fund[fund]
        funde.setdefault((aufnahme, wem), set()).add(bild)
    einzeln = {a["aufnahme"]: a["bilder"] for a in b.aufnahmen if a["art"] == "buch"}

    # Regel 9: Die Vormerkung kam mit einer Sichtung zu einem vorhandenen Buch
    seit: dict[str, dict] = {}
    for z in u.zeilen.values():
        if z.exemplar not in b.exemplare or not z.zugeordnet_um or z.entscheidung not in _ZUGEORDNET:
            continue
        aufnahme = aufnahme_je_fund.get(z.sichtung, (None, None))[0]
        bilder = funde.get((aufnahme, z.exemplar), set()) if aufnahme else set(einzeln.get(z.sichtung, ()))
        for x in vormerkungen:
            if x.daten["bild"] in bilder and z.exemplar in b.ziele.get(x.kennung, ()):
                # Auch nach dem Eintreffen der Vormerkung: Vorher kannte sie niemand
                um = max(filter(None, (z.zugeordnet_um, x.empfangen)))
                eigene = seit.setdefault(z.exemplar, {})
                eigene[x.kennung] = max(um, eigene.get(x.kennung, um))
    for kennung, um in seit.items():
        e = b.exemplare[kennung]
        e.offene = neu_zu_entscheiden(e.ereignisse, um)

    # Regel 8: Welches Buch gemeint ist, ist offen, also alle zurückhalten
    for x in vormerkungen:
        for platzhalter in filter(ist_platzhalter, b.ziele.get(x.kennung, ())):
            for kennung in u.kandidaten(platzhalter):
                if kennung in b.exemplare:
                    b.exemplare[kennung].zurueckgestellt = True
    # Ihre Bilder stehen bei jedem Kandidaten, damit auch der Server ihn zurückhalten kann
    for bild, wer in b.bild_exemplare.items():
        offen = set(filter(ist_platzhalter, wer))
        b.bild_exemplare[bild] = (wer - offen) | {
            n for p in offen for n in u.kandidaten(p) if n in b.exemplare}


def _bauen(k: Kontext, b: Bestand, fertige: list[dict], hole, waehle, alle_bestimmen) -> None:
    """Die Exemplare zu `b.regale.zuordnung` und `b.umstellung`, mit allem, was über sie gilt."""
    ereignisse = b.ereignisse
    regal_exemplare(k, b, [a for a in fertige if a["art"] != "buch"])
    buch_exemplare(k, b, [a for a in fertige if a["art"] == "buch"], ereignisse)

    # Die ISBN vom Barcode; Ausgaben braucht es dafür nicht
    vorab = je_exemplar(
        scanzuordnung.abgetrennte_umbenannt(b, ereignisse), b.regale.rahmen, {}).je_exemplar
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
    ereignisse = scanzuordnung.zuordnen(k, b, ereignisse, hole, waehle)
    _fotos(k, b)

    zuordnung = je_exemplar(ereignisse, b.regale.rahmen, b.ausgaben)
    b.offene = list(zuordnung.offen)
    b.abgelehnt = frozenset(zuordnung.abgelehnt)
    for kennung, eigene in zuordnung.je_exemplar.items():
        for x in eigene:
            b.ziele.setdefault(x.kennung, set()).add(kennung)
    for kennung, e in b.exemplare.items():
        e.ereignisse = list(zuordnung.je_exemplar.get(kennung, ())) + e.barcodes
    _vorgemerkt(k, b)
    for e in b.exemplare.values():
        auswerten(b, e, korrekturen, k.konfig.schwellen, start)


def zusammensetzen(k: Kontext, hole=None, waehle=None, alle_bestimmen=None, vergleiche=None) -> Bestand:
    """`alle_bestimmen(k, [(exemplar, isbn)])` bestimmt die Ausgaben auf einmal statt mit `hole` und
    `waehle` nacheinander; Scans am Regal nehmen immer die beiden. `vergleiche` wie in
    `core.sichtungen.Umfeld`, ohne sie zählen nur gespeicherte Antworten."""
    def gewaehlt(e, eingabe, text, anzahl):
        return k.ki.gespeichert("ausgabe_waehlen", eingabe)

    hole = hole or k.kataloge.gespeichert
    waehle = waehle or gewaehlt
    ereignisse = app_ereignisse(k)
    aufnahmen = sorted(k.tabellen.lesen("aufnahmen"), key=lambda a: (a["abgeschlossen"], a["aufnahme"]))
    # Was schon ein Exemplar hat, ist entschieden, auch aus der Zeit vor der Tabelle
    funde = {z["buchruecken"]: z for z in k.tabellen.lesen("buchruecken")}
    zeilen = umstell_zeilen.lesen(k)
    zeilen |= umstell_zeilen.uebernommen(
        k, zeilen, aufnahmen, funde, {x.kennung: x for x in ereignisse if scanzuordnung.ist_ortsscan(x)})
    bisher, nur_sichtung = umstell_zeilen.funde_bisher(
        k, zeilen, {f: z["aufnahme"] for f, z in funde.items()})
    b, fertige = _grundlage(k, aufnahmen, bisher, nur_sichtung)
    b.ereignisse = ereignisse

    def vorher(zuordnung: dict, buecher: dict, scans: dict) -> Bestand:
        """Der Bestand aus dem, was schon entschieden ist, ohne etwas zu fragen."""
        kopie = replace(
            b, exemplare={}, ausgaben=dict(b.ausgaben), bild_exemplare={}, regale=copy.copy(b.regale),
            ortsscans={}, ziele={}, nachfotos_verarbeitet=set(), abgelegt_um={}, fotos_gescheitert=set(),
            umstellung=Umstellung(zeilen, buecher=buecher, scans=scans))
        kopie.regale.umsetzen(zuordnung)
        _bauen(k, kopie, fertige, k.kataloge.gespeichert, gewaehlt, nachholen)
        return kopie

    def nachholen(k: Kontext, exemplare: list) -> None:
        """Worauf eine Entscheidung warten müsste, wird vorher gefragt: Sonst fiele sie erst im
        nächsten Lauf, der dann etwas änderte."""
        for e, isbn in exemplare:
            ausgabe_bestimmen(k, e, isbn, k.kataloge.gespeichert, gewaehlt)
            if offene_abfrage(e):
                ausgabe_bestimmen(k, e, isbn, hole, waehle)

    b.umstellung = umstellung.entscheiden(
        k, b, zeilen, fertige, vorher=vorher, besondere=bewerten.von_menschen(k),
        vergleiche=vergleiche or Vergleiche(k, fragen=False), hole=hole, waehle=waehle)
    _bauen(k, b, fertige, hole, waehle, alle_bestimmen)
    bewerten.bewerten(k, b)
    return b


def holen(k: Kontext) -> Bestand:
    """Je Lauf einmal zusammengesetzt; ein einzeln aufgerufener Schritt rechnet selbst."""
    if k.bestand is None:
        k.bestand = zusammensetzen(k)
    return k.bestand
