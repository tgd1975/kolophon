"""Was zum Prüfen von Hand ansteht: je Regalboden seine Bücher und Fotos aus den Tabellen.

Ein Kasten, von dem noch Fotos warten, bekommt nichts: Seine Böden und Titel stehen nicht fest.
"""
import json
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

import kolophon_contracts as vertrag
from kolophon_core.vergleich import sprachkuerzel
from kolophon_pipeline import bestand, lauf
from kolophon_pipeline.ablage import OrdnerAblage
from kolophon_pipeline.tabellen import Tabellen

from . import boeden


@dataclass
class Buch:
    zeile: dict  # die vorausgefüllten Spalten der Vorlage
    ruecken_sha256: str | None
    funde: list[str]


@dataclass
class Boden:
    name: str  # <kasten>.<boden>, ein Punkt kommt in beiden nie vor
    kasten: str
    buecher: list[Buch] = field(default_factory=list)
    fotos: dict[str, dict] = field(default_factory=dict)  # je Bild die Zeile aus `fotos`
    gescheitert: int = 0  # Fotos des Kastens, die sich nicht verarbeiten ließen


@dataclass
class Gesammelt:
    boeden: list[Boden]
    wartet: dict[str, int]  # je Kasten die Fotos, die noch warten
    funde: dict[str, dict]  # je Fund die Zeile aus `buchruecken`
    nummern: dict[str, tuple[str, str]]  # je Fund eines Buchs sein Boden und seine Nummer


def _wartend(aufnahmen: list[dict], staende: dict, ablage: OrdnerAblage, sammlung: str) -> Counter:
    wartet = Counter()
    for a in aufnahmen:
        if offen := sum(staende.get(b, "wartet") == "wartet" for b in a["bilder"]):
            wartet[a["kasten"]] += offen
    # Was der Lauf noch nicht übernommen oder beiseitegelegt hat, fehlt in den Tabellen ganz
    da = {a["aufnahme"] for a in aufnahmen}
    for teil in ("eingang", "abgelegt"):
        for name in ablage.dateien(sammlung, teil):
            try:
                datei = json.loads(ablage.lesen(sammlung, f"{teil}/{name}"))
                kasten, anzahl = datei["standort"]["kasten"], datei["anzahl"]
                uebernommen = datei.get("aufnahme") in da
            except (ValueError, KeyError, TypeError):
                continue  # keine Aufnahme
            # In abgelegt/ liegt auch Unbrauchbares: Nichts daraus ungeprüft anzeigen
            if not uebernommen and type(anzahl) is int and vertrag.ist_gueltig("gemeinsam/Code", kasten):
                wartet[kasten] += anzahl
    return wartet


def _abschnitte(aufnahme: dict, fotos: dict) -> list[tuple[int, list[str]]]:
    """Die Bilder einer Aufnahme, je Boden laut Ordnern."""
    abschnitte: dict[int, list[str]] = {}
    nummer = 1
    for bild in aufnahme["bilder"]:
        nummer += bool(fotos[bild].get("naechster_boden"))
        abschnitte.setdefault(nummer, []).append(bild)
    return list(abschnitte.items())


def sammle(tabellen: Tabellen, ablage: OrdnerAblage, sammlung: str) -> Gesammelt:
    fotos = {f["bild"]: f for f in tabellen.lesen("fotos")}
    funde = {z["buchruecken"]: z for z in tabellen.lesen("buchruecken")}
    ausgaben = {z["ausgabe"]: z for z in tabellen.lesen("ausgaben")}
    orte = {s["exemplar"]: s for s in tabellen.lesen("standorte") if s["gueltig_bis"] is None}
    staende = {z["bild"]: z["stand"] for z in tabellen.lesen("auftraege")}
    aufnahmen = sorted(tabellen.lesen("aufnahmen"), key=lambda a: a["aufnahme"])
    wartet = _wartend(aufnahmen, staende, ablage, sammlung)
    ergebnis: dict[str, Boden] = {}
    nummern: dict[str, tuple[str, str]] = {}

    def boden(name: str, kasten: str) -> Boden:
        return ergebnis.setdefault(name, Boden(name, kasten))

    def platz(e):
        ort = orte[e["exemplar"]]
        return (ort["position"] is None, ort["position"] or 0, e["exemplar"])

    # Die Böden zählt die Pipeline, auch angeschnittene; die Ordner zählen nur die fotografierten
    for e in sorted((e for e in tabellen.lesen("exemplare") if e["exemplar"] in orte), key=platz):
        ort = orte[e["exemplar"]]
        if ort["kasten"] in wartet:
            continue
        eigener = boden(f"{ort['kasten']}.{ort['boden'] or 'ohne-Boden'}", ort["kasten"])
        ausgabe = ausgaben.get(e["ausgabe"]) or {}
        eigene = [f for f in e["buchruecken"] if f in funde]
        nr = str(len(eigener.buecher) + 1)
        nummern.update({f: (eigener.name, nr) for f in eigene})
        eigener.fotos.update({funde[f]["bild"]: fotos[funde[f]["bild"]] for f in eigene})
        eigener.buecher.append(Buch({
            "nr": nr,
            "gelesener_autor": e["gelesen_autor"] or "",
            "gelesener_titel": e["gelesen_titel"] or "",
            "bestimmter_autor": "; ".join(ausgabe.get("autoren") or ()),
            "bestimmter_titel": ausgabe.get("titel") or "",
            "sprache": sprachkuerzel(e["gelesen_sprache"] or ausgabe.get("sprache")),
            "exemplar": e["exemplar"],
        }, e["ruecken_sha256"], eigene))

    je_bild: dict[str, list[str]] = {}
    for kennung, fund in funde.items():
        je_bild.setdefault(fund["bild"], []).append(kennung)
    reihe, gescheitert = {}, Counter()
    for i, a in enumerate(aufnahmen):
        reihe.update({bild: (i, j) for j, bild in enumerate(a["bilder"])})
        if a["kasten"] in wartet:
            continue
        gescheitert[a["kasten"]] += sum(staende.get(b) == "fehlgeschlagen" for b in a["bilder"])
        for nummer, bilder in _abschnitte(a, fotos):
            je_boden = {b: Counter(nummern[f][0] for f in je_bild.get(b, ()) if f in nummern)
                        for b in bilder}
            # Ein Foto ohne jedes Buch gehört zu dem Boden, den die anderen seines Ordners zeigen
            stimmen = sum(je_boden.values(), Counter())
            name = (stimmen.most_common(1)[0][0] if stimmen
                    else f"{a['kasten']}.{a['boden'] or f'ordner-B{nummer}'}")
            for bild in (b for b in bilder if not je_boden[b]):
                boden(name, a["kasten"]).fotos[bild] = fotos[bild]

    for eigener in ergebnis.values():
        eigener.fotos = dict(sorted(eigener.fotos.items(), key=lambda f: reihe.get(f[0], (0, 0))))
        eigener.gescheitert = gescheitert[eigener.kasten]
    return Gesammelt([ergebnis[n] for n in sorted(ergebnis)], dict(wartet), funde, nummern)


def offen_beim_bestimmen(speicher, ablage: OrdnerAblage, konfig, sammlung: str) -> set[str]:
    """Exemplare, bei denen Katalog oder Wahl der Ausgabe noch ausstehen: Ihr Titel kann sich ändern."""
    k = lauf.kontext(sammlung, speicher=speicher, ablage=ablage, konfig=konfig, modell=None, abruf=None)
    b = bestand.zusammensetzen(k)
    return b.katalog_offen() | {n for n, e in b.exemplare.items() if e.wahl_offen}


def aufteilung(ordner: Path, alle: list[Boden], anteil: float) -> dict[str, bool]:
    return boeden.aufteilung(ordner / "zurueckgehalten.json", [b.name for b in alle], anteil)


def halte_fest(ordner: Path, tabellen: Tabellen, lauf_stand: str | None, gesammelt: Gesammelt) -> None:
    """`vorlage.json`: Damit kommt `auswerten` ohne laufende Dienste aus und sieht, was fehlt."""
    werte = {
        "lauf": lauf_stand,
        "boeden": [b.name for b in gesammelt.boeden],
        "wartet": sorted(gesammelt.wartet),
        "kosten_usd": sum(z["kosten_usd"] or 0.0 for z in tabellen.lesen("ki_antworten")),
        "buecher": len(tabellen.lesen("exemplare")),
    }
    ordner.mkdir(parents=True, exist_ok=True)
    (ordner / "vorlage.json").write_text(json.dumps(werte, indent=1), encoding="utf-8")
