"""Funde auf die Regalböden verteilen und je Boden `core` die Exemplare bestimmen lassen."""
from collections import Counter
from dataclasses import dataclass, field

from kolophon_core import boeden as core_boeden
from kolophon_core.ausrichtung import Foto
from kolophon_core.boeden import Bodenbild, Bodenfund
from kolophon_core.boden import lies_boden
from kolophon_core.ereignisse import Rahmen
from kolophon_core.funde import Fund, am_rand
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
    boeden: dict[tuple, Regalboden]  # je (kasten, boden, reihe, Nachbarreihe)
    zuordnung: dict[str, str]  # Fund -> Exemplar
    positionen: dict[str, int]  # Exemplar -> Platz am Boden
    aktuell: dict[str, Fund]  # Funde der jeweils jüngsten geltenden Antwort je Bild
    rahmen: dict[str, list[Rahmen]]  # je Bild
    luecken: dict[tuple, list[str]]  # je Boden: Arten der Lücken


def fund(zeile: dict, k: Kontext) -> Fund:
    """Wie gelesen, mit dem Vermerk, ob er am Bildrand angeschnitten sein kann."""
    daten = lesung(k, zeile["sha256"], None).daten or {}
    return am_rand(Fund(
        kennung=zeile["buchruecken"], foto=zeile["bild"], links=zeile["x"],
        rechts=zeile["x"] + zeile["breite"], oben=zeile["y"], unten=zeile["y"] + zeile["hoehe"],
        titel=daten.get("titel"), autor=daten.get("autor"), verlag=daten.get("verlag"),
        sprache=daten.get("sprache"), schrift=daten.get("schrift"),
        sicherheit=float(daten.get("selbsteinschaetzung") or 0.0),
    ), k.konfig.schwellen.bildrand_hoechstens)


def _bodenbild(k: Kontext, bild: str, foto: dict, antworten, zeilen: dict[str, dict]) -> Bodenbild:
    funde = {}
    for antwort in antworten:
        for r in antwort.daten["buchruecken"]:
            kennung = fund_kennung(bild, r["rahmen"])
            funde.setdefault(kennung, Bodenfund(
                _rahmenfund(zeilen[kennung]), antwort.zeile["ki_antwort"],
                antwort.zeile["zeitpunkt"], int(r["boden"])))
    return Bodenbild(bild, foto["bewegung_y"], tuple(funde.values()), bool(foto.get("naechster_boden")))


def _rahmenfund(zeile: dict) -> Fund:
    return Fund(zeile["buchruecken"], zeile["bild"], zeile["x"], zeile["x"] + zeile["breite"],
                oben=zeile["y"], unten=zeile["y"] + zeile["hoehe"])


def _boeden(k: Kontext, aufnahmen: list[dict], fotos: dict[str, dict], standorte: dict[str, dict],
            zeilen: dict[str, dict], geltend: dict[str, tuple]) -> dict[tuple, Regalboden]:
    """Welcher Boden welche Bilder und Funde hat; welcher Fund wo steht, sagt `core`."""
    boeden: dict[tuple, Regalboden] = {}
    for aufnahme in aufnahmen:
        standort = standorte[aufnahme["aufnahme"]]
        etikett, reihe = standort.get("boden"), standort.get("reihe")
        ansicht = [_bodenbild(k, b, fotos[b], geltend.get(b, ()), zeilen) for b in aufnahme["bilder"]]
        lagen = core_boeden.boeden(ansicht, etikett, k.konfig.schwellen)
        # Ein Etikett nennt den Boden, auch wenn darauf nichts gefunden wurde
        gesehen = {(l.code, l.neben) for l in lagen.values()} or ({(etikett, 0)} if etikett else set())
        for code, neben in sorted(gesehen):
            # Ohne den Raum: Die Nummer des Kastens gilt je Sammlung, der Raum wird oft nicht genannt
            boden = boeden.setdefault(
                (standort["kasten"], code, reihe or 0, neben),
                Regalboden(None, standort["kasten"], code, reihe))
            boden.raum = standort.get("raum") or boden.raum
            eigene = {f for f, l in lagen.items() if (l.code, l.neben) == (code, neben)}
            boden.funde |= eigene
            boden.bilder += [
                b.bild for b in ansicht
                if b.bild not in boden.bilder and any(f.fund.kennung in eigene for f in b.funde)
            ]
    return boeden


def zuordnen(k: Kontext, aufnahmen: list[dict], fotos: dict[str, dict],
             standorte: dict[str, dict], geltend: dict[str, tuple]) -> Regale:
    """`aufnahmen`: die fertigen Regalaufnahmen in ihrer Reihenfolge. `geltend`: je Bild die
    Finde-Antworten, deren Funde gelesen sind.
    """
    bilder_dabei = {b for a in aufnahmen for b in a["bilder"]}
    zeilen = {z["buchruecken"]: z for z in k.tabellen.lesen("buchruecken") if z["bild"] in bilder_dabei}
    bisher = {f: e["exemplar"] for e in k.tabellen.lesen("exemplare") for f in e["buchruecken"]}
    funde = {kennung: fund(z, k) for kennung, z in zeilen.items()}
    regale = Regale(_boeden(k, aufnahmen, fotos, standorte, zeilen, geltend), {}, {}, {}, {}, {})

    aufnahme_je_bild = {b: a["aufnahme"] for a in aufnahmen for b in a["bilder"]}
    for schluessel in sorted(regale.boeden):
        boden = regale.boeden[schluessel]
        antworten, juengste, alle = [], {}, {}
        for bild in boden.bilder:
            for ergebnis in geltend.get(bild, ()):
                eigene = [
                    funde[kennung] for r in ergebnis.daten["buchruecken"]
                    if (kennung := fund_kennung(bild, r["rahmen"])) in boden.funde
                ]
                if eigene:
                    antworten.append(Antwort(
                        f"{ergebnis.zeile['ki_antwort']}:{bild}", ergebnis.zeile["zeitpunkt"],
                        tuple(eigene), aufnahme_je_bild[bild]))
                    juengste[bild] = eigene  # nach Zeit geordnet
                    alle.setdefault(bild, {}).update({f.kennung: f for f in eigene})
        zuordnung = exemplare_zuordnen(
            antworten, boden.bilder, bisher, lambda f: ids.kennung("exemplar", f),
            k.konfig.schwellen, k.konfig.grenzen)
        regale.zuordnung.update({f: zuordnung[f] for f in boden.funde if f in zuordnung})
        # Wer den Rücken ganz zeigt, bekommt den Platz vor einem, das nur Anschnitte kennt
        mit_ganzem = {zuordnung[f] for f, x in funde.items() if f in zuordnung and not x.angeschnitten}

        ansicht = [Foto(b, tuple(juengste[b])) for b in boden.bilder if b in juengste]
        gelesen = lies_boden(ansicht, k.konfig.schwellen, k.konfig.grenzen)
        platz, luecken = 0, []
        for abschnitt in gelesen.abschnitte:
            for ruecken in abschnitt.ruecken:
                stimmen = Counter(zuordnung[f] for f in ruecken.funde)
                for exemplar, _ in sorted(
                        stimmen.items(), key=lambda s: (s[0] not in mit_ganzem, -s[1], s[0])):
                    if exemplar not in regale.positionen:
                        platz += 1
                        regale.positionen[exemplar] = platz
                        break
            luecken += [luecke.art for luecke in abschnitt.luecken]
        if len(gelesen.abschnitte) > 1:
            luecken.append("anschluss_unsicher")
        regale.luecken[schluessel] = list(dict.fromkeys(luecken))
        regale.aktuell.update({f.kennung: f for eigene in juengste.values() for f in eigene})
        # Auch frühere Funde: Eine Vormerkung trifft ihr Buch, selbst wenn die neue Antwort es nicht sieht
        for bild, eigene in alle.items():
            regale.rahmen.setdefault(bild, []).extend(
                Rahmen(zuordnung[f.kennung], f.links, f.oben, f.rechts - f.links, f.unten - f.oben)
                for f in eigene.values())
    return regale
