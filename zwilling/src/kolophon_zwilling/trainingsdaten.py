"""Beispiele aus den digitalen Zwillingen: Frage, richtige Antwort und was das Modell daneben sagte.

Was richtig ist, entscheidet `core/trainingswahrheit.py`. Trainiert wird hier nichts.
"""
import json
from collections import Counter
from collections.abc import Iterator, Mapping
from pathlib import Path

from kolophon_core import lebenslauf
from kolophon_core.lebenslauf import Sammlung, antwort, ausschnitt, gewendete_eingabe
from kolophon_core.suchfassungen import titelform
from kolophon_core.trainingswahrheit import Wahrheit, im_pruefteil, platz, stimmt, wahrheit
from kolophon_pipeline import bilder, ids, vorbereiten
from kolophon_pipeline.ablage import OrdnerAblage
from kolophon_pipeline.ki import auslesen

from . import ordner
from .zugang import ist_bild

AUFGABEN = ("ruecken_lesen", "seite_lesen", "ausgabe_waehlen", "buchruecken_finden")
# Der Rest ist nur zum Ansehen da; die Antworten der Kataloge sind der größte Posten
GEBRAUCHT = tuple(t for t in lebenslauf.GEBRAUCHT if t not in (
    "statusverlauf", "sichtungen", "katalogantworten", "ki_aufrufe", "ki_prompts", "laeufe"))


class _Bilder:
    """Das Bild, das die KI bekam: mitgeschrieben, sonst so nachgerechnet, wie es die Pipeline tut."""

    def __init__(self, s: Sammlung, lager: OrdnerAblage, sammlung: str, konfig, ziel: Path):
        self.s, self.lager, self.sammlung, self.konfig, self.ziel = s, lager, sammlung, konfig, ziel
        self._da: dict[tuple[str, str], str | None] = {}

    def _lies(self, datei: str) -> bytes | None:
        return self.lager.lesen(self.sammlung, datei) if ist_bild(datei) else None

    def _bytes(self, aufgabe: str, eingabe: str, datei: str, gewendet: bool) -> bytes | None:
        for z in self.s.fragen.get((aufgabe, eingabe), ()):
            if z["bild_sha256"] and (roh := self._lies(ausschnitt(z["bild_sha256"]))):
                return roh
        roh = self._lies(datei)
        try:
            if roh is None:
                return None
            if aufgabe == "ruecken_lesen":
                return bilder.gewendet(roh, self.konfig.grenzen.bild_pixel) if gewendet else roh
            return vorbereiten.fuer_modell(roh, self.konfig)
        except bilder.BildUnlesbar:
            return None

    def hole(self, aufgabe: str, eingabe: str, datei: str, *, gewendet: bool = False) -> str | None:
        """Legt das Bild zu den Beispielen; der Pfad steht im Beispiel. None: nicht mehr da."""
        if (aufgabe, eingabe) not in self._da:
            roh = self._bytes(aufgabe, eingabe, datei, gewendet)
            pfad = roh and f"bilder/{ids.sha256(roh)}.jpg"
            if pfad and not (self.ziel / pfad).exists():
                ordner.schreibe(self.ziel / pfad, roh)
            self._da[aufgabe, eingabe] = pfad
        return self._da[aufgabe, eingabe]


def _antworten(s: Sammlung, aufgabe: str, eingabe: str) -> list[dict]:
    """Was das Modell sagte, das Älteste zuerst. Ausfälle ohne Antwort sagen nichts."""
    zeilen = sorted(s.antworten.get((aufgabe, eingabe), ()), key=lambda z: (z["zeitpunkt"], z["ki_antwort"]))
    return [{"antwort": antwort(z["rohantwort"]), "gueltig": z["gueltig"], "modell": z["modell"],
             "prompt_version": z["prompt_version"]} for z in zeilen if z["rohantwort"]]


def _lesung(s: Sammlung, aufgabe: str, eingabe: str, w: Wahrheit) -> dict:
    """`richtig` sagt nur, was geprüft ist: Titel und, wenn er feststeht, Autor.

    Ist jedes Wort einer Lesung belegt, gilt ihr Umfang: Sie hält sich an das, was dasteht. Sie steht dann
    auch ganz da; ihre übrigen Felder hat niemand geprüft.
    """
    alle = _antworten(s, aufgabe, eingabe)
    urteil = [a["gueltig"] and stimmt(a["antwort"], w) for a in alle]
    namen = "autoren" if aufgabe == "seite_lesen" else "autor"
    passend = [a for a, u in zip(alle, urteil) if u]
    # Die jüngste, aber lieber eine, die auch den Autor nennt
    lesung = max(reversed(passend), key=lambda a: bool(a["antwort"].get(namen)), default={}).get("antwort")
    autoren = list(w.autoren or ())
    werk = lesung or {"titel": w.titel, namen: autoren if namen == "autoren" else "; ".join(autoren) or None}
    return {
        # Ohne Autor in der Lesung fehlt er auch hier: Leer hieße, dass keiner dasteht
        "richtig": {n: werk[n] for n in ("titel", namen) if n == "titel" or w.autoren and werk.get(n)},
        "lesung": lesung,
        # None, also unklar, ist weder das eine noch das andere
        "falsch": [a for a, u in zip(alle, urteil) if u is False],
    }


def _hat_titel(antworten: list[dict]) -> bool:
    return any(a["gueltig"] and a["antwort"].get("titel") for a in antworten)


def _wahrheiten(s: Sammlung) -> dict[str, Wahrheit]:
    ergebnis = {}
    freigaben = {k for k, x in s.ereignisse.items() if x["art"] == "freigegeben"}
    for kennung in sorted(s.exemplare):
        e, fragen = s.heutiges(kennung), []
        if e is None:
            continue
        for fund in e["buchruecken"]:
            if z := s.funde.get(fund):
                fragen += [("ruecken_lesen", z["sha256"]), ("ruecken_lesen", gewendete_eingabe(z["sha256"]))]
        for aufnahme in s.buchaufnahmen_von(kennung):
            fragen += [("seite_lesen", z["sha256"]) for z in s.seiten.get(aufnahme, ())]
        lesungen = [a["antwort"] for f in fragen for a in _antworten(s, *f) if a["gueltig"]]
        if w := wahrheit(e, s.ausgaben.get(e["ausgabe"]), s.korrekturen.get(kennung, ()), lesungen, freigaben):
            ergebnis[kennung] = w
    return ergebnis


def boden(z: Mapping) -> str:
    """Geschrieben wie im Pilot (pilot/src/kolophon_pilot/vorlage.py)."""
    return f"{z['kasten']}.{z['boden'] or 'ohne-Boden'}"


def _boeden(s: Sammlung, kennung: str) -> set[str]:
    """Jeder Boden, auf dem das Buch je stand."""
    return {boden(z) for z in s.orte.get(kennung, ())}


def _vom_ruecken(s: Sammlung, kennung: str, w: Wahrheit, hole) -> Iterator[dict]:
    for fund in sorted(s.exemplare[kennung]["buchruecken"]):
        if not (z := s.funde.get(fund)):
            continue
        sha = z["sha256"]
        beide = [(sha, False), (gewendete_eingabe(sha), True)]
        lesungen = {e: _lesung(s, "ruecken_lesen", e, w) for e, _ in beide}
        for eingabe, gewendet in beide:
            if ("ruecken_lesen", eingabe) not in s.antworten:
                continue
            # War der Rücken nur andersherum zu lesen, ist leer hier keine falsche Antwort
            andere = next(e for e, _ in beide if e != eingabe)
            if lesungen[andere]["lesung"] and not lesungen[eingabe]["lesung"]:
                continue
            if bild := hole("ruecken_lesen", eingabe, ausschnitt(sha), gewendet=gewendet):
                yield {"aufgabe": "ruecken_lesen", "eingabe": eingabe, "bild": bild, **lesungen[eingabe]}


def _von_den_seiten(s: Sammlung, kennung: str, w: Wahrheit, hole) -> Iterator[dict]:
    for aufnahme in s.buchaufnahmen_von(kennung):
        for z in sorted(s.seiten.get(aufnahme, ()), key=lambda z: z["bild"]):
            # Auf Rückseite und Impressum steht oft kein Titel: Dann ist leer richtig und lehrt nichts
            if z["bild"] not in s.fotos or not _hat_titel(_antworten(s, "seite_lesen", z["sha256"])):
                continue
            if bild := hole("seite_lesen", z["sha256"], s.fotos[z["bild"]]["datei"]):
                yield {"aufgabe": "seite_lesen", "eingabe": z["sha256"], "bild": bild, "seite": z["seite"],
                       **_lesung(s, "seite_lesen", z["sha256"], w)}


def _aus_der_liste(s: Sammlung, kennung: str, w: Wahrheit, zeichen: Mapping[str, int]) -> Iterator[dict]:
    for aufgabe, eingabe in s.textfragen_von(kennung):
        texte = [z["text"] for z in s.fragen.get((aufgabe, eingabe), ()) if z["text"]]
        if aufgabe != "ausgabe_waehlen" or not texte:
            continue
        fest, index = platz(texte[0], w, zeichen)
        if fest:
            alle = _antworten(s, aufgabe, eingabe)
            richtig = lambda a: a["gueltig"] and a["antwort"].get("index") == index
            yield {"aufgabe": aufgabe, "eingabe": eingabe, "text": texte[0], "richtig": {"index": index},
                   "lesung": next((a["antwort"] for a in reversed(alle) if richtig(a)), None),
                   "falsch": [a for a in alle if not richtig(a)]}


def _rahmen(s: Sammlung, wahrheiten: Mapping[str, Wahrheit], hole) -> Iterator[dict]:
    """Die Rahmen der jüngsten Antwort. `buchruecken` sammelt die aller Antworten: Derselbe Rücken stünde
    nach einem neuen Versuch leicht versetzt zweimal da.
    """
    buch_zu = {f: k for k, e in s.exemplare.items() for f in e["buchruecken"]}
    for kennung, foto in sorted(s.fotos.items()):
        gueltige = [z for z in s.antworten.get(("buchruecken_finden", foto["sha256"]), ()) if z["gueltig"]]
        if not gueltige:
            continue
        # Wie die Pipeline: am Bildrand gestutzt, sonst passt auch die Kennung des Funds nicht
        juengste = max(gueltige, key=lambda z: (z["zeitpunkt"], z["ki_antwort"]))
        rahmen = (auslesen("buchruecken_finden", juengste["rohantwort"]) or {"buchruecken": []})["buchruecken"]
        je = [wahrheiten.get(buch_zu.get(vorbereiten.fund_kennung(kennung, r["rahmen"]), "")) for r in rahmen]
        if any(je) and (bild := hole("buchruecken_finden", foto["sha256"], foto["datei"])):
            yield {"aufgabe": "buchruecken_finden", "eingabe": foto["sha256"], "bild": bild, "kasten": foto["kasten"],
                   "richtig": {"buchruecken": rahmen}, "herkunft": [w and w.herkunft for w in je]}


def beispiele(s: Sammlung, hole, anteil: float, zurueck: set[str], zeichen: Mapping[str, int]) -> Iterator[dict]:
    """`hole`: wie `_Bilder.hole`. `zurueck`: Böden, die nie in den Lernteil kommen. `zeichen`: wie bei `platz`."""
    wahrheiten = _wahrheiten(s)
    # Auch ein Buch, zu dem nichts bestätigt ist: Sein Werk ist trotzdem zum Prüfen aufgehoben
    nur_pruefen = {titelform(t) for k, e in s.exemplare.items() if _boeden(s, k) & zurueck
                   for t in ((s.ausgaben.get(e["ausgabe"]) or {}).get("titel"), e["gelesen_titel"]) if t}
    for kennung, w in wahrheiten.items():
        teil = "pruefen" if w.werk in nur_pruefen or im_pruefteil(f"werk:{w.werk}", anteil) else "lernen"
        for b in (*_vom_ruecken(s, kennung, w, hole), *_von_den_seiten(s, kennung, w, hole),
                  *_aus_der_liste(s, kennung, w, zeichen)):
            yield {**b, "teil": teil, "herkunft": w.herkunft, "exemplar": kennung,
                   "werk": {"titel": w.titel, "autoren": w.autoren and list(w.autoren)},
                   "sprache": (s.ausgaben.get(s.exemplare[kennung]["ausgabe"]) or {}).get("sprache")}
    # Ein Regalfoto zeigt viele Werke: Geteilt wird nach Kasten, damit derselbe Boden nie auf beiden Seiten steht
    kaesten = {b.rsplit(".", 1)[0] for b in zurueck}
    for b in _rahmen(s, wahrheiten, hole):
        kasten = b.pop("kasten")
        pruefen = kasten in kaesten or im_pruefteil(f"kasten:{kasten}", anteil)
        yield {**b, "teil": "pruefen" if pruefen else "lernen"}


def zurueckgehalten(bilder_wurzel: Path, schema: str) -> set[str] | None:
    """Die Böden, die der Pilot zum Prüfen aufhebt (pilot/README.md); None: Er hat noch nicht aufgeteilt."""
    datei = bilder_wurzel.parent / "pilot" / schema / "zurueckgehalten.json"
    if not datei.is_file():
        return None
    return {name for name, zurueck in json.loads(datei.read_text(encoding="utf-8")).items() if zurueck}


def schreibe(zeilen: Mapping[str, list[dict]], sammlung: str, lager: OrdnerAblage, konfig, anteil: float,
             zurueck: set[str], ziel: Path, inhalt: str) -> Counter:
    """Je Aufgabe eine JSONL-Datei, die Bilder daneben. Gibt die Zahl je Aufgabe, Teil und Herkunft."""
    s = Sammlung(zeilen)
    zahlen: Counter = Counter()

    def fuelle(neu: Path) -> None:
        (neu / "bilder").mkdir(mode=0o700)
        hole = _Bilder(s, lager, sammlung, konfig, neu).hole
        je: dict[str, list[dict]] = {a: [] for a in AUFGABEN}
        fertig = set()
        zeichen = konfig.ki["aufgaben"]["ausgabe_waehlen"]["zeichen_hoechstens"]
        for b in beispiele(s, hole, anteil, zurueck, zeichen):
            # Dieselbe Frage kann zu zwei Exemplaren gehören, etwa zwei gleichen Büchern
            if (b["aufgabe"], b["eingabe"]) not in fertig:
                fertig.add((b["aufgabe"], b["eingabe"]))
                je[b["aufgabe"]].append(b)
                zahlen[b["aufgabe"], b["teil"], "gemischt" if isinstance(b["herkunft"], list) else b["herkunft"]] += 1
        for aufgabe, alle in je.items():
            alle.sort(key=lambda b: b["eingabe"])
            ordner.schreibe(neu / f"{aufgabe}.jsonl", "".join(ids.kanonisch(b) + "\n" for b in alle))

    ordner.ersetze(ziel, inhalt, fuelle)
    return zahlen
