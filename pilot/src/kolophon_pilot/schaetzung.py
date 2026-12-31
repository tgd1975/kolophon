"""Was der Lauf an KI ungefähr kostet, aus der Zahl der Fotos und den Preisen in config/ki.toml."""
import math
from collections.abc import Mapping
from dataclasses import dataclass


@dataclass(frozen=True)
class Schaetzung:
    fotos: int
    ruecken: int
    erwartet_usd: float
    hoechstens_usd: float  # jeder Aufruf schöpft seine Obergrenze aus und wird wiederholt
    tageslimit_usd: float  # inf: kein eigenes


def schaetze(fotos: int, ki: Mapping, pilot: Mapping) -> Schaetzung:
    ruecken = fotos * pilot["ruecken_je_foto"]

    def kosten(eingabe: float, ausgabe: float) -> float:
        return (eingabe * ki["preis_eingabe_usd_je_million"]
                + ausgabe * ki["preis_ausgabe_usd_je_million"]) / 1_000_000

    erwartet = hoechstens = 0.0
    for aufgabe, grenzen in ki["aufgaben"].items():
        oben = (grenzen["eingabe_token_hoechstens"], grenzen["ausgabe_token_hoechstens"])
        annahme = pilot["schaetzung"].get(aufgabe, {"je": "ruecken"})
        anzahl = {"foto": fotos, "ruecken": ruecken, "nie": 0}[annahme["je"]]
        if not anzahl:
            continue
        erwartet += anzahl * kosten(annahme.get("eingabe_token", oben[0]),
                                    annahme.get("ausgabe_token", oben[1]))
        versuche = annahme.get("hoechstens_mal", 1) * ki["ungueltige_antworten_hoechstens"]
        hoechstens += anzahl * versuche * kosten(*oben)
    return Schaetzung(fotos, ruecken, erwartet, hoechstens, ki["tageslimit_usd"])


def zahl(wert: float, stellen: int = 2) -> str:
    return f"{wert:.{stellen}f}".replace(".", ",")


def text(s: Schaetzung, ki: Mapping) -> str:
    zeilen = [
        f"{s.fotos} Fotos, geschätzt {s.ruecken} Buchrücken.",
        f"Modell {ki['modell']}: {zahl(ki['preis_eingabe_usd_je_million'])} US-Dollar je Million "
        f"Eingabe-Token, {zahl(ki['preis_ausgabe_usd_je_million'])} je Million Ausgabe-Token.",
        f"Geschätzte KI-Kosten: {zahl(s.erwartet_usd)} US-Dollar, "
        f"höchstens etwa {zahl(s.hoechstens_usd)} US-Dollar.",
        "Kein eigenes Tageslimit, es gilt das Ausgabenlimit beim Anbieter."
        if math.isinf(s.tageslimit_usd) else
        f"Tageslimit {zahl(s.tageslimit_usd)} US-Dollar je Sammlung (config/ki.toml).",
    ]
    if s.hoechstens_usd > s.tageslimit_usd:
        zeilen.append("Reicht das Tageslimit nicht, wartet der Rest; am nächsten Tag (UTC) "
                      "denselben Befehl noch einmal.")
    return "\n".join(zeilen)
