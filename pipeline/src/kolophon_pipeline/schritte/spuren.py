"""Welcher Beleg zu welchem Buch gehört (`spuren`), und Fragen, die noch niemand mitgeschrieben hat.

Silber sagt nur, was jetzt gilt. Geht ein Fund an ein anderes Buch oder ändert eine Korrektur die
Frage an die KI, bleibt hier stehen, was davor dazugehörte.
"""
from collections.abc import Iterator

from .. import bestand
from ..bewerten import AUFGABE as EINORDNEN
from ..bewerten import anfrage, nichts_zu_fragen
from ..exemplar import Exemplar
from ..kontext import Kontext
from ..mitschrift import eingabe_zeile, spur_der_frage


def _fragen(k: Kontext, e: Exemplar) -> dict[tuple[str, str], str]:
    """Aufgabe und Eingabe der Fragen zu diesem Buch, die aus Text bestehen, mit dem Text."""
    fragen = dict(e.fragen)
    if k.zweck != "bibliothek":
        eingabe, text = anfrage(e, k.konfig.ki["aufgaben"][EINORDNEN])
        if not nichts_zu_fragen(text, e):
            fragen[EINORDNEN, eingabe] = text
    return fragen


def _belege(k: Kontext, e: Exemplar, buchaufnahmen: set[str]) -> Iterator[tuple[str, str]]:
    yield from (("fund", fund) for fund in e.funde)
    yield from (("aufnahme", a) for a in e.aufnahmen if a in buchaufnahmen)
    # Erst jetzt: Scheitert ein Katalog, fragt vielleicht ein späteres Buch dasselbe noch einmal
    antworten = set().union(*(k.kataloge.antworten(quelle, suche) for quelle, suche in e.nachgeschlagen))
    yield from (("katalogantwort", antwort) for antwort in sorted(antworten))
    if e.ausgabe:
        yield "ausgabe", e.ausgabe


def lauf(k: Kontext) -> None:
    b = bestand.holen(k)
    k.ki.spuelen(alles=True)  # Was schon mitgeschrieben ist, wird nicht nachgetragen
    buchaufnahmen = {a["aufnahme"] for a in b.aufnahmen if a["art"] == "buch"}
    beantwortet = {(z["aufgabe"], z["eingabe"]) for z in k.tabellen.lesen("ki_antworten")}
    mitgeschrieben = {(z["aufgabe"], z["eingabe"]) for z in k.tabellen.abfragen(
        "SELECT DISTINCT aufgabe, eingabe FROM {ki_eingaben}")}
    spuren, nachtrag = [], []

    def spur(exemplar: str, art: str, beleg: str) -> None:
        spuren.append({"exemplar": exemplar, "art": art, "beleg": beleg})

    for kennung, e in sorted(b.exemplare.items()):
        for art, beleg in _belege(k, e, buchaufnahmen):
            spur(kennung, art, beleg)
        for (aufgabe, eingabe), text in _fragen(k, e).items():
            if (aufgabe, eingabe) not in beantwortet:
                continue
            spuren.append(spur_der_frage(kennung, aufgabe, eingabe))
            if (aufgabe, eingabe) not in mitgeschrieben:
                nachtrag.append(eingabe_zeile(aufgabe, eingabe, text, nachgetragen=True))
    bekannt = {x.kennung for x in b.ereignisse}
    for ereignis, exemplare in sorted(b.ziele.items()):
        if ereignis in bekannt:
            for exemplar in sorted(exemplare):
                spur(exemplar, "ereignis", ereignis)
    k.tabellen.ergaenzen("spuren", spuren)
    k.tabellen.ergaenzen("ki_eingaben", nachtrag)
