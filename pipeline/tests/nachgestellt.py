"""Nachgestellte Antworten zum künstlichen Testkasten aus `lokal/`: ohne Netz und ohne Kosten.

Nur für Tests. Die Antworten folgen aus `wahrheit.json`; die Kataloge kennen genau
die erfundenen Titel des Testkastens.
"""
import json
import uuid
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from kolophon_pipeline import bilder, ids
from kolophon_pipeline.ablage import OrdnerAblage
from kolophon_pipeline.konfiguration import Konfiguration
from kolophon_pipeline.modell import Anfrage, Antwort
from kolophon_pipeline.vorbereiten import fuer_modell


def lade(ordner: Path) -> list[dict]:
    """Die Bilder eines gespeicherten Testkastens: name, boden, ruecken, inhalt."""
    ordner = Path(ordner)
    wahrheit = json.loads((ordner / "wahrheit.json").read_text(encoding="utf-8"))
    return [{**b, "inhalt": (ordner / f"{b['name']}.jpg").read_bytes()} for b in wahrheit["bilder"]]


def isbn_zu(titel: str) -> str:
    """Eine erfundene, aber gültige ISBN je Titel."""
    rumpf = "9783" + f"{int(ids.sha256(titel)[:12], 16) % 10**8:08d}"
    summe = sum(int(z) * (3 if i % 2 else 1) for i, z in enumerate(rumpf))
    return rumpf + str(-summe % 10)


class Modell:
    """Kennt jedes Bild und jeden Ausschnitt des Testkastens an seiner Prüfsumme."""

    def __init__(self, kasten: list[dict], konfig: Konfiguration, *, kyrillisch=("ru",)):
        self.aufrufe: list[Anfrage] = []
        self.finden: dict[str, dict] = {}
        self.ruecken: dict[str, dict] = {}
        self.seiten: dict[str, dict] = {}
        self.einordnungen: dict[str, dict] = {}  # je Titel; sonst nichts Besonderes
        for b in kasten:
            original = bilder.oeffnen(b["inhalt"], konfig.grenzen.bild_pixel)
            funde = []
            for r in b["ruecken"]:
                if r["rest"]:
                    continue
                links, oben, rechts, unten = r["rahmen"]
                rahmen = {"x": links / original.width, "y": oben / original.height,
                          "breite": (rechts - links) / original.width,
                          "hoehe": (unten - oben) / original.height}
                funde.append({"rahmen": rahmen, "winkel": 0, "boden": 1})
                teil = bilder.jpeg(bilder.ausschnitt(original, **rahmen, winkel=0.0))
                lesbar = r["titel"] is not None
                lesung = {
                    "autor": r["autor"], "titel": r["titel"], "verlag": None,
                    "sprache": r["sprache"],
                    "schrift": ("Cyrl" if r["sprache"] in kyrillisch else "Latn") if lesbar else None,
                    "selbsteinschaetzung": 0.95 if lesbar else 0.2,
                }
                self.ruecken[ids.sha256(teil)] = lesung
                if not lesbar:
                    self.ruecken[ids.sha256(bilder.gewendet(teil, konfig.grenzen.bild_pixel))] = lesung
            self.finden[ids.sha256(fuer_modell(b["inhalt"], konfig))] = {"buchruecken": funde}

    def antworte(self, anfrage: Anfrage) -> dict:
        if anfrage.aufgabe == "ausgabe_waehlen":
            daten = json.loads(anfrage.text)
            titel = daten["buch"]["titel"]
            index = next((i for i, a in enumerate(daten["ausgaben"]) if a["titel"] == titel), None)
            return {"index": index, "begruendung": "Titel stimmt" if index is not None else None}
        if anfrage.aufgabe == "buch_einordnen":
            titel = json.loads(anfrage.text).get("titel")
            return self.einordnungen.get(titel, {"gattung": None, "merkmale": [], "hinweise": []})
        tabelle = {"buchruecken_finden": self.finden, "ruecken_lesen": self.ruecken,
                   "seite_lesen": self.seiten}[anfrage.aufgabe]
        return tabelle[ids.sha256(anfrage.bild)]

    def frage(self, anfrage: Anfrage) -> Antwort:
        self.aufrufe.append(anfrage)
        return Antwort(json.dumps(self.antworte(anfrage), ensure_ascii=False), 1000, 100)


class Kataloge:
    """`abruf` für den Katalogdienst: Nur Open Library kennt die Titel, die anderen finden nichts."""

    def __init__(self, kasten: list[dict]):
        self.abrufe: list[str] = []
        self.buecher = {r["titel"]: r for b in kasten for r in b["ruecken"] if r["titel"]}

    def __call__(self, url: str) -> tuple[int, str]:
        self.abrufe.append(url)
        teile = urlsplit(url)
        if teile.netloc != "openlibrary.org":
            return 200, ('<searchRetrieveResponse xmlns="http://www.loc.gov/zing/srw/">'
                         "<numberOfRecords>0</numberOfRecords></searchRetrieveResponse>")
        werte = {n: w[0] for n, w in parse_qs(teile.query).items()}
        titel = werte.get("title") or next(
            (t for t in self.buecher if isbn_zu(t) == werte.get("isbn")), None)
        buch = self.buecher.get(titel)
        docs = [] if buch is None else [{
            "title": titel, "author_name": [buch["autor"]],
            "editions": {"docs": [{
                "key": f"/books/OL{int(ids.sha256(titel)[:8], 16)}M", "title": titel,
                "publisher": ["Erfundener Verlag"], "publish_date": ["1998"],
                "isbn": [isbn_zu(titel)], "language": [buch["sprache"]],
            }]},
        }]
        return 200, json.dumps({"docs": docs}, ensure_ascii=False)


def bewegung(kasten: list[dict], platz: int) -> dict | None:
    """Wie das Handy beim Abfahren: seitwärts, zum nächsten Boden hinunter und zurück."""
    if platz == 0:
        return None
    if kasten[platz]["boden"] != kasten[platz - 1]["boden"]:
        return {"x": -1.33, "y": 1.0}
    return {"x": 0.67, "y": 0.0}


def lege_ab(ablage: OrdnerAblage, sammlung: str, kasten: list[dict], *, aufnahme: str | None = None,
            art: str = "kasten", standort: dict | None = None, zeit: str = "2026-11-01T10:00:00Z",
            angaben: list[dict] | None = None, zeichen: bool = False) -> str:
    """Schreibt Bilder und Abschlussdatei wie der Server. `angaben`: je Bild zusätzliche Felder.

    `zeichen`: ohne Bewegung, nur mit `naechster_boden`, wie beim Auslösen von Hand.
    """
    ablage.anlegen(sammlung)
    aufnahme = aufnahme or str(uuid.uuid5(uuid.NAMESPACE_OID, f"{sammlung}:{zeit}:{art}"))
    eintraege = []
    for platz, b in enumerate(kasten):
        sha = ids.sha256(b["inhalt"])
        ablage.speichern(sammlung, f"bilder/{sha}.jpg", b["inhalt"])
        eintrag = {"bild": str(uuid.uuid5(uuid.NAMESPACE_OID, f"{aufnahme}:{platz}")), "sha256": sha,
                   "datei": f"bilder/{sha}.jpg", "aufgenommen": zeit}
        if art == "kasten" and zeichen:
            eintrag["naechster_boden"] = platz > 0 and b["boden"] != kasten[platz - 1]["boden"]
        elif art == "kasten" and (verschoben := bewegung(kasten, platz)):
            eintrag["bewegung"] = verschoben
        eintraege.append(eintrag | (angaben[platz] if angaben else {}))
    datei = {
        "aufnahme": aufnahme, "sammlung": sammlung,
        "geraet": "00000000-0000-4000-8000-000000000001", "art": art,
        "standort": standort or {"raum": None, "kasten": "K01", "boden": None},
        "begonnen": zeit, "abgeschlossen": zeit, "anzahl": len(eintraege), "bilder": eintraege,
    }
    ablage.speichern(sammlung, f"eingang/{aufnahme}.json", ids.kanonisch(datei).encode())
    return aufnahme


def lege_ereignis_ab(ablage: OrdnerAblage, sammlung: str, art: str, daten: dict, *,
                     kennung: str | None = None, zeit: str = "2026-11-02T10:00:00Z") -> str:
    ablage.anlegen(sammlung)
    kennung = kennung or str(uuid.uuid4())
    datei = {"empfangen": zeit, "ereignis": {
        "kennung": kennung, "geraet": "00000000-0000-4000-8000-000000000001", "zeitpunkt": zeit,
        "sammlung": sammlung, "art": art, "daten": daten}}
    ablage.speichern(sammlung, f"ereignisse/{kennung}.json", ids.kanonisch(datei).encode())
    return kennung
