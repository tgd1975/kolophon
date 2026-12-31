"""Alles, was der Funktionstest aufnimmt, ist erfunden und entsteht hier."""
import json
from pathlib import Path

from PIL import Image, ImageDraw

from ..regalbilder import erzeuge_kasten

SAMMLUNG, ZWEITE = "funktionstest-a", "funktionstest-b"
# Ein einzeln aufgenommenes Buch mit Barcode
TITEL, AUTOR, ISBN = "Der Garten der leisen Uhren", "Erna Erfunden", "9783000000010"
SEITEN = ("vorderseite", "rueckseite", "impressum")


def _antwort(**werte) -> dict:
    """Was das nachgestellte Modell auf einer Seite liest (contracts/ki/seite_lesen)."""
    leer = {"titel": None, "autoren": [], "verlag": None, "auflage": None, "erscheinungsjahr": None,
            "druckjahr": None, "isbn_text": None, "widmung_handschriftlich": False, "sprache": None}
    return leer | werte


def _seite(datei: Path, text: str) -> None:
    bild = Image.new("RGB", (600, 900), (230, 225, 210))
    zeichner = ImageDraw.Draw(bild)
    zeichner.rectangle((20, 20, 580, 80), outline=(0, 0, 0), width=4)
    zeichner.text((40, 40), text, fill=(0, 0, 0))
    bild.save(datei, "JPEG", quality=90)


def erzeuge(ordner: Path) -> None:
    erzeuge_kasten(7).speichere(ordner / "kasten-a")
    erzeuge_kasten(11, boeden=1, bilder_je_boden=1).speichere(ordner / "kasten-b")
    (ordner / "buch").mkdir()
    for name in SEITEN:
        _seite(ordner / "buch" / f"{name}.jpg", f"{name} {TITEL}")
    antworten = {
        "vorderseite": _antwort(titel=TITEL, sprache="de"),
        "rueckseite": _antwort(titel="Werbetext"),
        "impressum": _antwort(titel=TITEL, autoren=[AUTOR], auflage="2. Auflage", sprache="de"),
    }
    buch = {"titel": TITEL, "autor": AUTOR, "isbn": ISBN, "seiten": antworten}
    (ordner / "buch" / "buch.json").write_text(json.dumps(buch, ensure_ascii=False), encoding="utf-8")
    # Eine eigene Liste besonderer Bücher, damit nie die echte aus data/ gelesen wird
    (ordner / "a").mkdir()
    (ordner / "a" / "besondere.toml").write_text('[listen]\nthemen = ["Erfundenes Testthema"]\n',
                                                 encoding="utf-8")


def kasten(ordner: Path, name: str) -> list[dict]:
    """Je Bild: name, boden, ruecken (die Wahrheit) und inhalt."""
    wahrheit = json.loads((ordner / name / "wahrheit.json").read_text(encoding="utf-8"))
    return [{**b, "inhalt": (ordner / name / f"{b['name']}.jpg").read_bytes()}
            for b in wahrheit["bilder"]]


def buecher(kasten: list[dict]) -> int:
    """So viele Bücher stehen im Kasten; schmale Anschnitte zählen nicht."""
    return len({(b["boden"], r["exemplar"]) for b in kasten for r in b["ruecken"] if not r["rest"]})


def bewegung(kasten: list[dict], platz: int) -> dict | None:
    """Wie das Handy beim Abfahren: seitwärts, zum nächsten Boden hinunter und zurück."""
    if platz == 0:
        return None
    if kasten[platz]["boden"] != kasten[platz - 1]["boden"]:
        return {"x": -1.33, "y": 1.0}
    return {"x": 0.67, "y": 0.0}
