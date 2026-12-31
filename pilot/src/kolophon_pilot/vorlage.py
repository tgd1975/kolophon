"""Die Vorlage zum Prüfen von Hand: je Regalboden eine CSV und eine Seite mit den Rückenbildern.

Was von Hand in einer CSV steht, wird nie überschrieben.
"""
import csv
import json
from dataclasses import dataclass, field
from pathlib import Path

from kolophon_core.vergleich import sprachkuerzel
from kolophon_pipeline.tabellen import Tabellen

from . import boeden, tabellendatei

SPALTEN = (
    "nr", "gelesener_autor", "gelesener_titel", "bestimmter_autor", "bestimmter_titel", "sprache",
    "richtig", "falsch", "erfunden", "übersehen", "nicht_werten", "richtiger_titel", "exemplar",
)
ZURUECKGEHALTEN = "zurueckgehalten"


@dataclass
class Buch:
    zeile: dict  # die Spalten der Vorlage
    ruecken_sha256: str | None
    funde: list[str]


@dataclass
class Boden:
    name: str  # <kasten>.<boden>, ein Punkt kommt in beiden nie vor
    buecher: list[Buch] = field(default_factory=list)
    fotos: dict[str, dict] = field(default_factory=dict)  # je Bild die Zeile aus `fotos`
    wartet: int = 0
    gescheitert: int = 0


def _abschnitte(tabellen: Tabellen) -> dict[str, list[str]]:
    """Je Boden laut Ordnern seine Bilder; so fehlt auch ein Boden ohne jeden Fund nicht."""
    fotos = {f["bild"]: f for f in tabellen.lesen("fotos")}
    ergebnis: dict[str, list[str]] = {}
    for a in sorted(tabellen.lesen("aufnahmen"), key=lambda a: a["aufnahme"]):
        nummer = 1
        for bild in a["bilder"]:
            nummer += bool(fotos[bild].get("naechster_boden"))
            ergebnis.setdefault(f"{a['kasten']}.{a['boden'] or f'B{nummer}'}", []).append(bild)
    return ergebnis


def sammle(tabellen: Tabellen) -> list[Boden]:
    fotos = {f["bild"]: f for f in tabellen.lesen("fotos")}
    funde = {z["buchruecken"]: z for z in tabellen.lesen("buchruecken")}
    ausgaben = {z["ausgabe"]: z for z in tabellen.lesen("ausgaben")}
    orte = {s["exemplar"]: s for s in tabellen.lesen("standorte") if s["gueltig_bis"] is None}
    staende = {z["bild"]: z["stand"] for z in tabellen.lesen("auftraege")}

    ergebnis = {}
    for name, bilder in _abschnitte(tabellen).items():
        boden = ergebnis[name] = Boden(name, fotos={b: fotos[b] for b in bilder})
        boden.wartet = sum(staende.get(b, "wartet") == "wartet" for b in bilder)
        boden.gescheitert = sum(staende.get(b) == "fehlgeschlagen" for b in bilder)

    def platz(e):
        ort = orte[e["exemplar"]]
        return (ort["position"] is None, ort["position"] or 0, e["exemplar"])

    for e in sorted((e for e in tabellen.lesen("exemplare") if e["exemplar"] in orte), key=platz):
        ort = orte[e["exemplar"]]
        name = f"{ort['kasten']}.{ort['boden'] or 'ohne-Boden'}"
        boden = ergebnis.setdefault(name, Boden(name))
        ausgabe = ausgaben.get(e["ausgabe"]) or {}
        eigene = [f for f in e["buchruecken"] if f in funde]
        boden.fotos.update({funde[f]["bild"]: fotos[funde[f]["bild"]] for f in eigene})
        boden.buecher.append(Buch({
            "nr": str(len(boden.buecher) + 1),
            "gelesener_autor": e["gelesen_autor"] or "",
            "gelesener_titel": e["gelesen_titel"] or "",
            "bestimmter_autor": "; ".join(ausgabe.get("autoren") or ()),
            "bestimmter_titel": ausgabe.get("titel") or "",
            "sprache": sprachkuerzel(e["gelesen_sprache"] or ausgabe.get("sprache")),
            "exemplar": e["exemplar"],
        }, e["ruecken_sha256"], eigene))
    return [ergebnis[n] for n in sorted(ergebnis)]


def datei(ordner: Path, name: str, zurueck: bool) -> Path:
    return ordner / "vorlage" / (ZURUECKGEHALTEN if zurueck else "") / f"{name}.csv"


def _von_hand(zeilen: list[dict], boden: Boden) -> bool:
    """Ein Kreuz oder Titel, eine eigene Zeile oder eine berichtigte Sprache."""
    spalten = ("richtig", "falsch", "erfunden", "übersehen", "nicht_werten", "richtiger_titel")
    sprachen = {b.zeile["exemplar"]: b.zeile["sprache"] for b in boden.buecher}
    return any(
        any((z.get(s) or "").strip() for s in spalten) or not z.get("exemplar")
        or z.get("sprache", "") != sprachen.get(z["exemplar"], z.get("sprache", ""))
        for z in zeilen
    )


def schreibe_csv(ziel: Path, boden: Boden) -> str:
    """"neu", "bleibt" oder "veraltet": von Hand geändert und passt nicht mehr zum letzten Lauf."""
    if ziel.exists():
        vorhanden = tabellendatei.lies(ziel)
        if _von_hand(vorhanden, boden):
            da = {z.get("exemplar") for z in vorhanden} - {"", None}
            return "bleibt" if da == {b.zeile["exemplar"] for b in boden.buecher} else "veraltet"
    ziel.parent.mkdir(parents=True, exist_ok=True)
    with ziel.open("w", encoding="utf-8-sig", newline="") as offen:
        schreiber = csv.DictWriter(offen, SPALTEN, delimiter=";", restval="")
        schreiber.writeheader()
        schreiber.writerows(
            {n: tabellendatei.entschaerft(w) for n, w in b.zeile.items()} for b in boden.buecher)
    return "neu"


def aufteilung(ordner: Path, alle: list[Boden], anteil: float) -> dict[str, bool]:
    return boeden.aufteilung(ordner / "zurueckgehalten.json", [b.name for b in alle], anteil)


def halte_kosten_fest(ordner: Path, tabellen: Tabellen) -> None:
    """Damit `auswerten` ohne laufende Dienste auskommt."""
    kosten = {
        "kosten_usd": sum(z["kosten_usd"] or 0.0 for z in tabellen.lesen("ki_antworten")),
        "buecher": len(tabellen.lesen("exemplare")),
    }
    ordner.mkdir(parents=True, exist_ok=True)
    (ordner / "kosten.json").write_text(json.dumps(kosten), encoding="utf-8")
