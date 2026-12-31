"""Funde auf die Regalböden verteilen und je Boden `core` die Exemplare bestimmen lassen."""
from collections import Counter
from dataclasses import dataclass, field

from kolophon_core.ausrichtung import Foto
from kolophon_core.boden import lies_boden
from kolophon_core.ereignisse import Rahmen
from kolophon_core.funde import Fund
from kolophon_core.kennungen import Antwort, exemplare_zuordnen

from . import ids
from .kontext import Kontext
from .vorbereiten import fund_kennung, lesung


@dataclass
class Regalboden:
    raum: str | None
    kasten: str
    boden: str
    reihe: int | None
    bilder: list[str] = field(default_factory=list)  # in Aufnahmereihenfolge
    funde: set[str] = field(default_factory=set)


@dataclass
class Regale:
    boeden: dict[tuple, Regalboden]
    zuordnung: dict[str, str]  # Fund -> Exemplar
    positionen: dict[str, int]  # Exemplar -> Platz am Boden
    aktuell: dict[str, Fund]  # Funde der jeweils jüngsten Antwort je Bild
    rahmen: dict[str, list[Rahmen]]  # je Bild
    luecken: dict[tuple, list[str]]  # je Boden: Arten der Lücken


def fund(zeile: dict, k: Kontext) -> Fund:
    daten = lesung(k, zeile["sha256"], None).daten or {}
    return Fund(
        kennung=zeile["buchruecken"], foto=zeile["bild"], links=zeile["x"],
        rechts=zeile["x"] + zeile["breite"], oben=zeile["y"], unten=zeile["y"] + zeile["hoehe"],
        titel=daten.get("titel"), autor=daten.get("autor"), verlag=daten.get("verlag"),
        sprache=daten.get("sprache"), schrift=daten.get("schrift"),
        sicherheit=float(daten.get("selbsteinschaetzung") or 0.0),
    )


def _boeden(k: Kontext, aufnahmen: list[dict], fotos: dict[str, dict], standorte: dict[str, dict],
            zeilen: dict[str, dict]) -> dict[tuple, Regalboden]:
    """Welcher Boden welche Bilder und Funde hat.

    Beim Abfahren eines Kastens zeigt jedes Foto oft nur einen Boden. Ein senkrechter Sprung laut
    Bewegungsdaten beginnt deshalb den nächsten; ein Etikett am Regalfoto gilt vor der Zählung.
    """
    sprung = k.konfig.pipeline["neuer_boden_ab_bewegung"]
    je_bild: dict[str, list[dict]] = {}
    for zeile in zeilen.values():
        je_bild.setdefault(zeile["bild"], []).append(zeile)
    boeden: dict[tuple, Regalboden] = {}
    for aufnahme in aufnahmen:
        standort = standorte[aufnahme["aufnahme"]]
        davor, hoechster, nummern = 0, 0, {}  # Fund -> Nummer des Bodens in dieser Aufnahme
        for i, bild in enumerate(aufnahme["bilder"]):
            bewegung = fotos[bild]["bewegung_y"]
            if i and bewegung is not None and abs(bewegung) >= sprung:
                davor = hoechster
            for zeile in je_bild.get(bild, ()):
                nummer = davor + zeile["boden_im_bild"]
                nummern[zeile["buchruecken"]] = nummer
                hoechster = max(hoechster, nummer)
        etikett = standort.get("boden")
        haupt = Counter(nummern.values()).most_common(1)[0][0] if nummern else 1

        def schluessel(nummer: int) -> tuple:
            code = etikett or f"B{nummer}"
            # Eine angeschnittene Nachbarreihe im selben Foto wird nicht mit dem Boden vermischt
            nebenbei = nummer if etikett and nummer != haupt else 0
            return (standort.get("raum") or "", standort["kasten"], code, standort.get("reihe") or 0,
                    nebenbei)

        gesehen = {schluessel(n) for n in nummern.values()} or ({schluessel(haupt)} if etikett else set())
        for s in sorted(gesehen):
            boden = boeden.setdefault(
                s, Regalboden(standort.get("raum"), s[1], s[2], standort.get("reihe")))
            eigene = {f for f, n in nummern.items() if schluessel(n) == s}
            boden.funde |= eigene
            bilder = [b for b in aufnahme["bilder"]
                      if any(z["buchruecken"] in eigene for z in je_bild.get(b, ()))]
            boden.bilder += [b for b in bilder if b not in boden.bilder]
    return boeden


def zuordnen(k: Kontext, aufnahmen: list[dict], fotos: dict[str, dict],
             standorte: dict[str, dict]) -> Regale:
    """`aufnahmen`: die fertigen Regalaufnahmen in ihrer Reihenfolge."""
    bilder_dabei = {b for a in aufnahmen for b in a["bilder"]}
    zeilen = {z["buchruecken"]: z for z in k.tabellen.lesen("buchruecken") if z["bild"] in bilder_dabei}
    bisher = {f: e["exemplar"] for e in k.tabellen.lesen("exemplare") for f in e["buchruecken"]}
    funde = {kennung: fund(z, k) for kennung, z in zeilen.items()}
    regale = Regale(_boeden(k, aufnahmen, fotos, standorte, zeilen), {}, {}, {}, {}, {})

    for schluessel in sorted(regale.boeden):
        boden = regale.boeden[schluessel]
        antworten, juengste = [], {}
        for bild in boden.bilder:
            for ergebnis in k.ki.alle("buchruecken_finden", fotos[bild]["sha256"]):
                eigene = [
                    funde[kennung] for r in ergebnis.daten["buchruecken"]
                    if (kennung := fund_kennung(bild, r["rahmen"])) in boden.funde
                ]
                if eigene:
                    antworten.append(Antwort(f"{ergebnis.zeile['ki_antwort']}:{bild}",
                                             ergebnis.zeile["zeitpunkt"], tuple(eigene)))
                    juengste[bild] = eigene  # `alle` ist nach Zeit geordnet
        zuordnung = exemplare_zuordnen(
            antworten, boden.bilder, bisher, lambda f: ids.kennung("exemplar", f),
            k.konfig.schwellen, k.konfig.grenzen)
        regale.zuordnung.update({f: zuordnung[f] for f in boden.funde if f in zuordnung})

        ansicht = [Foto(b, tuple(juengste[b])) for b in boden.bilder if b in juengste]
        gelesen = lies_boden(ansicht, k.konfig.schwellen, k.konfig.grenzen)
        platz, luecken = 0, []
        for abschnitt in gelesen.abschnitte:
            for ruecken in abschnitt.ruecken:
                stimmen = Counter(zuordnung[f] for f in ruecken.funde)
                for exemplar, _ in sorted(stimmen.items(), key=lambda s: (-s[1], s[0])):
                    if exemplar not in regale.positionen:
                        platz += 1
                        regale.positionen[exemplar] = platz
                        break
            luecken += [luecke.art for luecke in abschnitt.luecken]
        if len(gelesen.abschnitte) > 1:
            luecken.append("anschluss_unsicher")
        regale.luecken[schluessel] = list(dict.fromkeys(luecken))
        for bild, eigene in juengste.items():
            for f in eigene:
                regale.aktuell[f.kennung] = f
                regale.rahmen.setdefault(bild, []).append(Rahmen(
                    zuordnung[f.kennung], f.links, f.oben, f.rechts - f.links, f.unten - f.oben))
    return regale
