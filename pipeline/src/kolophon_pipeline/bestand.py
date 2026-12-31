"""Aus Bronze: welche Exemplare es gibt und was über sie gilt.

Alles wird aus den Rohdaten neu gerechnet; aus Silber zählt nur, welcher Fund schon zu welchem
Exemplar gehört. Nach außen geht hier nichts, außer die Aufrufer geben mit `hole` und `waehle`
Funktionen mit, die Katalog und Modell fragen. So steht an einer Stelle, was gefragt wird.
"""
import json
from dataclasses import dataclass, field, replace
from datetime import datetime

from kolophon_core.ereignisse import AppEreignis, Rahmen, barcode_ereignis, je_exemplar
from kolophon_core.hinweise import gruende_von_hand
from kolophon_core.isbn import isbn13
from kolophon_core.korrekturen import Angabe, Ereignis, KiAngabe, aktueller_stand
from kolophon_core.sperre import Sperrangaben, gesperrt, sperrangaben, status_mit_sperre
from kolophon_core.status import Status, Verlauf, status_verlauf
from kolophon_core.vertragsfelder import gescannte_isbn
from kolophon_core.vergleich import lesbar, sprachkuerzel
from kolophon_core.vormerkung import unentschieden
from kolophon_core.zusammenfuehren import erkennung_nach_katalog, zusammenfuehren

from . import ausgaben, ids, regale
from .kataloge.basis import jahr
from .kontext import Kontext
from .schritte.dateien import abschluesse
from .vorbereiten import lesung

_SEITEN = ("impressum", "vorderseite", "rueckseite", "ruecken")  # Vorrang beim Zusammenführen
# Was `angabe_korrigiert` an einer Ausgabe ändern kann
_AUSGABE_KORRIGIERBAR = frozenset(ausgaben.FELDER) - {"themen", "orte", "reihe_baende",
                                                      "originalschreibweise", "umschrift"}


@dataclass
class Exemplar:
    kennung: str
    funde: list[str] = field(default_factory=list)
    aufnahme: str | None = None
    aufnahmen: list[str] = field(default_factory=list)
    orte: list[tuple[datetime, str, dict]] = field(default_factory=list)  # Zeit, Ursache, Standort
    gelesen: dict = field(default_factory=dict)  # vom Rücken
    seiten: dict = field(default_factory=dict)  # von den Seiten eines Buchs
    ruecken: object = None  # `core.funde.Ruecken`
    ruecken_sha256: str | None = None
    breite_relativ: float | None = None
    hoehe_relativ: float | None = None
    widmung_gesehen: bool = False
    barcodes: list[Ereignis] = field(default_factory=list)
    zeit: datetime | None = None
    wahl: ausgaben.Wahl = field(default_factory=ausgaben.Wahl)
    # nach den Ereignissen
    ereignisse: list[Ereignis] = field(default_factory=list)
    stand: dict[str, Angabe] = field(default_factory=dict)
    ausgabe: str | None = None
    erkennung: str = "unlesbar"
    bestaetigt: bool = False
    verlauf: Verlauf | None = None
    angaben: Sperrangaben | None = None

    def wert(self, feld: str):
        angabe = self.stand.get(feld)
        return angabe.wert if angabe else None

    def menschlich(self, feld: str):
        angabe = self.stand.get(feld)
        return angabe.wert if angabe and angabe.bestaetigt else None

    @property
    def isbn_gescannt(self) -> str | None:
        return gescannte_isbn(self.ereignisse)

    @property
    def standort(self) -> dict:
        return max(self.orte, key=lambda o: (o[0], o[1]))[2]

    @property
    def status(self) -> str:
        return str(status_mit_sperre(self.angaben))

    @property
    def vorgemerkt(self) -> bool:
        return gesperrt(self.angaben)

    @property
    def entscheidung(self) -> str | None:
        """Erst, wenn kein Grund mehr offen ist."""
        a = self.angaben
        if a.entscheidung is None or unentschieden(
            {g.art for g in a.gruende}, a.vorgemerkt_um, a.vorgemerkt_art, a.entscheidung
        ):
            return None
        return str(a.entscheidung.art)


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

    def katalog_offen(self) -> set[str]:
        """Für die Prüfung auf besondere Bücher: Exemplare, deren Abfrage noch aussteht."""
        return {n for n, e in self.exemplare.items() if e.wahl.abfrage == "offen"}


def _zustand_bild(k: Kontext, aufnahme: dict, bild: str, foto: dict, seite: dict | None,
                  zeilen: list[dict]) -> tuple[bool, str | None]:
    """(fertig, Fehlercode eines endgültigen Scheiterns)"""
    if bild in k.unlesbar:
        return True, "bild_unlesbar"
    aufgabe = "seite_lesen" if aufnahme["art"] == "buch" else "buchruecken_finden"
    if k.ki.gespeichert(aufgabe, foto["sha256"]) is None:
        aufgegeben = k.ki.aufgegeben(aufgabe, foto["sha256"])
        return aufgegeben, "ki_antwort_ungueltig" if aufgegeben else None
    if aufnahme["art"] == "buch":
        return True, None
    return all(lesung(k, z["sha256"], None).fertig for z in zeilen), None


def _standorte(k: Kontext, aufnahmen: list[dict]) -> dict[str, dict]:
    """Der Standort aus der Abschlussdatei, denn die Tabelle kennt Reihe und Platz nicht."""
    dateien = {d["aufnahme"]: d["standort"] for d in abschluesse(k)}
    return {
        a["aufnahme"]: dateien.get(a["aufnahme"])
        or {"raum": a["raum"], "kasten": a["kasten"], "boden": a["boden"]}
        for a in aufnahmen
    }


def _ort(raum, kasten, boden, reihe=None, position=None) -> dict:
    return {"raum": raum, "kasten": kasten, "boden": boden, "reihe": reihe, "position": position}


def _regal_exemplare(k: Kontext, b: Bestand, fertige: list[dict]) -> None:
    zeilen = {z["buchruecken"]: z for z in k.tabellen.lesen("buchruecken")}
    aufnahmen = {a["aufnahme"]: a for a in fertige}
    bisher = {e["exemplar"]: e["buchruecken"] for e in k.tabellen.lesen("exemplare")}
    funde: dict[str, set[str]] = {}
    for fund, exemplar in b.regale.zuordnung.items():
        funde.setdefault(exemplar, set(bisher.get(exemplar, ()))).add(fund)
    for bild, rahmen in b.regale.rahmen.items():
        b.bild_exemplare[bild] = {r.exemplar for r in rahmen}

    for kennung, eigene in sorted(funde.items()):
        alle = sorted((zeilen[f] for f in eigene if f in zeilen),
                      key=lambda z: (z["gefunden"], z["buchruecken"]))
        e = b.exemplare[kennung] = Exemplar(kennung, funde=[z["buchruecken"] for z in alle])
        e.aufnahme = alle[0]["aufnahme"]
        e.aufnahmen = sorted({z["aufnahme"] for z in alle if z["aufnahme"] in aufnahmen})
        e.zeit = max(aufnahmen[a]["abgeschlossen"] for a in e.aufnahmen)

        aktuell = [b.regale.aktuell[z["buchruecken"]] for z in alle if z["buchruecken"] in b.regale.aktuell]
        aktuell = aktuell or [regale.fund(z, k) for z in alle]
        # Derselbe Rücken auf mehreren Fotos: `core` entscheidet, was davon gilt
        e.ruecken = zusammenfuehren(
            [replace(f, links=0.0, rechts=1.0) for f in aktuell], k.konfig.schwellen)[0]
        r = e.ruecken
        e.gelesen = {"autor": r.autor, "titel": r.titel, "verlag": r.verlag, "sprache": r.sprache,
                     "schrift": r.schrift}
        bester = max(aktuell, key=lambda f: (f.titel is not None, f.sicherheit, f.rechts - f.links,
                                             f.kennung))
        e.ruecken_sha256 = lesung(k, zeilen[bester.kennung]["sha256"], None).sha
        e.breite_relativ = bester.rechts - bester.links
        e.hoehe_relativ = bester.unten - bester.oben

        for schluessel, boden in sorted(b.regale.boeden.items()):
            for aufnahme in e.aufnahmen:
                a = aufnahmen[aufnahme]
                if any(zeilen[f]["aufnahme"] == aufnahme for f in eigene & boden.funde):
                    e.orte.append((a["abgeschlossen"], aufnahme, _ort(
                        boden.raum, boden.kasten, boden.boden, boden.reihe,
                        b.regale.positionen.get(kennung))))


def _buch_exemplare(k: Kontext, b: Bestand, fertige: list[dict]) -> None:
    fotos = {f["bild"]: f for f in k.tabellen.lesen("fotos")}
    seiten: dict[str, list[dict]] = {}
    for s in k.tabellen.lesen("buchseiten"):
        seiten.setdefault(s["aufnahme"], []).append(s)
    bisher = {e["exemplar"] for e in k.tabellen.lesen("exemplare")}
    for aufnahme in fertige:
        nachscan = aufnahme["exemplar"]
        kennung = nachscan or ids.kennung("exemplar", "aufnahme", aufnahme["aufnahme"])
        if kennung not in b.exemplare:
            # Ein Nachscan legt kein zweites Exemplar an; ein unbekanntes Ziel wartet
            if nachscan and nachscan not in bisher:
                continue
            b.exemplare[kennung] = Exemplar(kennung, aufnahme=aufnahme["aufnahme"])
        e = b.exemplare[kennung]
        e.aufnahmen.append(aufnahme["aufnahme"])
        e.zeit = max(filter(None, (e.zeit, aufnahme["abgeschlossen"])))
        standort = b.standorte[aufnahme["aufnahme"]]
        e.orte.append((aufnahme["abgeschlossen"], aufnahme["aufnahme"], _ort(
            standort.get("raum"), standort["kasten"], standort.get("boden"), standort.get("reihe"),
            standort.get("position"))))
        eigene = sorted(seiten.get(aufnahme["aufnahme"], ()),
                        key=lambda s: (_SEITEN.index(s["seite"]) if s["seite"] in _SEITEN else 9, s["bild"]))
        gelesen: dict = {}
        for seite in eigene:
            b.bild_exemplare.setdefault(seite["bild"], set()).add(kennung)
            b.regale.rahmen.setdefault(seite["bild"], []).append(Rahmen(kennung, 0.0, 0.0, 1.0, 1.0))
            if seite["seite"] == "ruecken":
                e.ruecken_sha256 = fotos[seite["bild"]]["sha256"]
            if barcode := barcode_ereignis(seite["bild"], aufnahme["geraet"],
                                           aufnahme["abgeschlossen"], seite["barcode"]):
                e.barcodes.append(barcode)
            antwort = k.ki.gespeichert("seite_lesen", seite["sha256"])
            if antwort is None:
                continue
            d = antwort.daten
            e.widmung_gesehen = e.widmung_gesehen or d["widmung_handschriftlich"] is True
            werte = {
                "titel": lesbar(d["titel"]), "autoren": tuple(filter(lesbar, d["autoren"])),
                "verlag": lesbar(d["verlag"]), "auflage": lesbar(d["auflage"]),
                "erscheinungsjahr": jahr(d["erscheinungsjahr"]), "druckjahr": jahr(d["druckjahr"]),
                "sprache": sprachkuerzel(d["sprache"]) or None, "isbn": isbn13(d["isbn_text"]),
            }
            for feld, wert in werte.items():
                if wert and feld not in gelesen:
                    gelesen[feld] = wert
        e.seiten.update(gelesen)


def _gescannt(b: Bestand, ereignisse: list[AppEreignis]) -> dict[str, str | None]:
    """Je Exemplar der gültige Scan; ein Mensch kann ihn mit einer Korrektur verwerfen.

    Ausgaben braucht es dafür nicht: Die Verteilung läuft deshalb hier ohne sie vorab.
    """
    vorab = je_exemplar(ereignisse, b.regale.rahmen, {}).je_exemplar
    return {
        kennung: gescannte_isbn([*vorab.get(kennung, ()), *e.barcodes])
        for kennung, e in b.exemplare.items()
    }


def _ausgabe_bestimmen(k: Kontext, e: Exemplar, isbn: str | None, hole, waehle) -> None:
    autor = "; ".join(e.seiten.get("autoren", ())) or e.gelesen.get("autor")
    autor = autor.split(";")[0].strip() if autor else None
    sprache = e.seiten.get("sprache") or sprachkuerzel(e.gelesen.get("sprache")) or None
    e.wahl = ausgaben.bestimmen(
        k.kataloge, hole, lambda eingabe, text, anzahl: waehle(e, eingabe, text, anzahl),
        titel=e.seiten.get("titel") or e.gelesen.get("titel"), autor=autor,
        verlag=e.seiten.get("verlag") or e.gelesen.get("verlag"), sprache=sprache, isbn=isbn)


def _scans_ohne_exemplar(k: Kontext, b: Bestand, ereignisse: list[AppEreignis], hole,
                         waehle) -> list[AppEreignis]:
    """Ein Scan am Regal gehört zum Buch mit dieser ISBN am selben Standort, sonst legt er eines an.

    Einmal angelegt, bleibt es: Die Kennung folgt aus dem Ereignis.
    """
    bisher = {e["exemplar"] for e in k.tabellen.lesen("exemplare")}
    gescannt = _gescannt(b, ereignisse)
    ergebnis = []
    for x in sorted(ereignisse, key=lambda x: (x.zeitpunkt, x.kennung)):
        if x.art != "isbn_gescannt" or "exemplar" in x.daten:
            ergebnis.append(x)
            continue
        isbn, standort = x.daten["isbn"], x.daten["standort"]
        neu = ids.kennung("exemplar", "ereignis", x.kennung)

        def hier(e: Exemplar) -> bool:
            ort = e.standort
            return (ort["kasten"] == standort["kasten"]
                    and standort.get("boden") in (None, ort["boden"])
                    and (not standort.get("raum") or not ort["raum"] or standort["raum"] == ort["raum"]))

        passend = sorted(
            (e for e in b.exemplare.values()
             if e.orte and not gescannt.get(e.kennung) and e.wahl.gewaehlt is not None
             and e.wahl.kandidaten[e.wahl.gewaehlt]["isbn"] == isbn and hier(e)),
            key=lambda e: (e.standort["position"] or 0, e.kennung))
        ziel = neu if neu in bisher or not passend else passend[0].kennung
        e = b.exemplare.get(ziel)
        if e is None:
            e = b.exemplare[ziel] = Exemplar(ziel, zeit=x.zeitpunkt)
        if ziel == neu:
            e.orte.append((x.zeitpunkt, x.kennung, _ort(
                standort.get("raum"), standort["kasten"], standort.get("boden"), standort.get("reihe"),
                standort.get("position"))))
        gescannt[ziel] = isbn
        x = replace(x, daten={"exemplar": ziel, "isbn": isbn})
        ergebnis.append(x)
        _ausgabe_bestimmen(k, e, isbn, hole, waehle)
    return ergebnis


def _ki_angaben(e: Exemplar) -> list[KiAngabe]:
    """Was Lesung, Katalog und Seiten sagen; später Genanntes gilt."""
    werte: dict = {}
    gelesen = e.gelesen
    if gelesen.get("titel"):
        werte["titel"] = gelesen["titel"]
    if gelesen.get("autor"):
        werte["autoren"] = tuple(t.strip() for t in gelesen["autor"].split(";") if t.strip())
    for feld in ("verlag", "schrift"):
        if gelesen.get(feld):
            werte[feld] = gelesen[feld]
    if sprachkuerzel(gelesen.get("sprache")):
        werte["sprache"] = sprachkuerzel(gelesen["sprache"])
    if e.wahl.gewaehlt is not None:
        gewaehlt = e.wahl.kandidaten[e.wahl.gewaehlt]
        werte["ausgabe"] = gewaehlt["ausgabe"]
        for feld in ausgaben.FELDER:
            if gewaehlt[feld] not in (None, []):
                werte[feld] = tuple(gewaehlt[feld]) if isinstance(gewaehlt[feld], list) else gewaehlt[feld]
    werte.update(e.seiten)  # Die Seiten stammen vom Buch selbst
    if e.wahl.treffer is not None:
        werte["katalogtreffer"] = e.wahl.treffer
    return [KiAngabe(f"ki:{e.kennung}", e.zeit, feld, wert) for feld, wert in werte.items()]


def _auswerten(b: Bestand, e: Exemplar, korrekturen: set[str], schwellen, start: Status) -> None:
    e.stand = aktueller_stand(_ki_angaben(e), e.ereignisse)
    e.zeit = max([e.zeit, *(x.zeitpunkt for x in e.ereignisse)])
    gewaehlt = None if e.wahl.gewaehlt is None else e.wahl.kandidaten[e.wahl.gewaehlt]["ausgabe"]
    bestaetigte = e.menschlich("ausgabe")
    basis = bestaetigte or gewaehlt
    e.ausgabe = basis
    korrigiert = {
        feld for feld, a in e.stand.items()
        if a.bestaetigt and a.kennung in korrekturen and feld in _AUSGABE_KORRIGIERBAR
    }
    if korrigiert:
        grundlage = b.ausgaben.get(basis, {})
        werte = {}
        for feld in ausgaben.FELDER:
            wert = e.wert(feld) if feld in e.stand else grundlage.get(feld)
            werte[feld] = list(wert) if isinstance(wert, tuple) else wert
        eigene = ausgaben.von_hand(e.kennung, werte)
        b.ausgaben[eigene["ausgabe"]] = eigene
        e.ausgabe = eigene["ausgabe"]
    e.bestaetigt = bool(
        bestaetigte or korrigiert
        or any(x.feld in ("freigegeben", "ausgabe") for x in e.ereignisse)
    )

    if e.ruecken is not None:
        eindeutig = gewaehlt is not None and len(e.wahl.kandidaten) == 1
        e.erkennung = str(erkennung_nach_katalog(e.ruecken, eindeutig, schwellen))
    elif gewaehlt is not None and gescannte_isbn(e.ereignisse):
        e.erkennung = "sicher"  # Der Barcode entscheidet
    elif e.wert("titel") or e.wert("autoren"):
        e.erkennung = "unsicher"

    e.verlauf = status_verlauf(e.ereignisse, start)
    e.angaben = sperrangaben(
        e.stand, e.verlauf.status, gruende_von_hand(e.ereignisse),
        geprueft=False,  # Die Prüfung auf besondere Bücher kommt mit Gold Verkauf
    )


def app_ereignisse(k: Kontext) -> list[AppEreignis]:
    return [
        AppEreignis(z["ereignis"], z["geraet"], z["zeitpunkt"], z["art"], json.loads(z["daten"]),
                    z["empfangen"])
        for z in k.tabellen.lesen("ereignisse")
    ]


def zusammensetzen(k: Kontext, hole=None, waehle=None) -> Bestand:
    hole = hole or k.kataloge.gespeichert
    waehle = waehle or (lambda e, eingabe, text, anzahl: k.ki.gespeichert("ausgabe_waehlen", eingabe))

    aufnahmen = sorted(k.tabellen.lesen("aufnahmen"), key=lambda a: (a["abgeschlossen"], a["aufnahme"]))
    fotos = {f["bild"]: f for f in k.tabellen.lesen("fotos")}
    seiten = {s["bild"]: s for s in k.tabellen.lesen("buchseiten")}
    zeilen: dict[str, list[dict]] = {}
    for z in k.tabellen.lesen("buchruecken"):
        zeilen.setdefault(z["bild"], []).append(z)

    fertig, gescheitert, fertige = {}, {}, []
    for a in aufnahmen:
        for bild in a["bilder"]:
            fertig[bild], code = _zustand_bild(k, a, bild, fotos[bild], seiten.get(bild),
                                               zeilen.get(bild, []))
            if code:
                gescheitert[bild] = code
        if all(fertig[bild] for bild in a["bilder"]):
            fertige.append(a)

    standorte = _standorte(k, aufnahmen)
    regal = [a for a in fertige if a["art"] != "buch"]
    b = Bestand(
        {}, regale.zuordnen(k, regal, fotos, standorte),
        {z["ausgabe"]: z for z in k.tabellen.lesen("ausgaben")}, {}, fertig, gescheitert, aufnahmen,
        standorte, [],
    )
    _regal_exemplare(k, b, regal)
    _buch_exemplare(k, b, [a for a in fertige if a["art"] == "buch"])

    ereignisse = app_ereignisse(k)
    gescannt = _gescannt(b, ereignisse)
    for e in list(b.exemplare.values()):
        _ausgabe_bestimmen(k, e, gescannt[e.kennung], hole, waehle)
    ereignisse = _scans_ohne_exemplar(k, b, ereignisse, hole, waehle)

    for e in b.exemplare.values():
        for z in e.wahl.kandidaten:
            b.ausgaben[z["ausgabe"]] = z
    zuordnung = je_exemplar(ereignisse, b.regale.rahmen, b.ausgaben)
    b.offene = list(zuordnung.offen)
    korrekturen = {x.kennung for x in ereignisse if x.art == "angabe_korrigiert"}
    # Die Bibliothek verkauft nichts: Ihre Bücher sind von Anfang an vorhanden
    start = Status.VORHANDEN if k.zweck == "bibliothek" else Status.OFFEN
    for kennung, e in b.exemplare.items():
        e.ereignisse = list(zuordnung.je_exemplar.get(kennung, ())) + e.barcodes
        _auswerten(b, e, korrekturen, k.konfig.schwellen, start)
    return b
