"""Beispiele aus den digitalen Zwillingen: Frage, richtige Antwort und was das Modell daneben sagte.

Was richtig ist, entscheidet `core/trainingswahrheit.py`. Trainiert wird hier nichts.
"""
import json
from collections import Counter
from collections.abc import Iterator, Mapping
from pathlib import Path

from kolophon_core.lebenslauf import Sammlung, antwort, ausschnitt, gewendete_eingabe
from kolophon_core.trainingswahrheit import Wahrheit, im_pruefteil, platz, stimmt, wahrheit
from kolophon_pipeline import bilder, ids, vorbereiten
from kolophon_pipeline.ablage import OrdnerAblage

from . import ordner

AUFGABEN = ("ruecken_lesen", "seite_lesen", "ausgabe_waehlen", "buchruecken_finden")


class _Bilder:
    """Das Bild, das die KI bekam: mitgeschrieben, sonst so nachgerechnet, wie es die Pipeline tut."""

    def __init__(self, s: Sammlung, lager: OrdnerAblage, sammlung: str, konfig, ziel: Path):
        self.s, self.lager, self.sammlung, self.konfig, self.ziel = s, lager, sammlung, konfig, ziel
        self._da: dict[tuple[str, str], str | None] = {}

    def _bytes(self, aufgabe: str, eingabe: str, datei: str, gewendet: bool) -> bytes | None:
        for z in self.s.fragen.get((aufgabe, eingabe), ()):
            if z["bild_sha256"] and (roh := self.lager.lesen(self.sammlung, ausschnitt(z["bild_sha256"]))):
                return roh
        roh = self.lager.lesen(self.sammlung, datei)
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
    """Die richtige Antwort ist die Lesung, die das Werk nennt: Sie hält sich an das, was dasteht.

    Ohne so eine steht nur das Werk da und `gelesen` ist false: Vielleicht ist es auf dem Bild nicht zu lesen.
    """
    alle = _antworten(s, aufgabe, eingabe)
    richtig = [a for a in alle if a["gueltig"] and stimmt(a["antwort"], w)]
    autor = {"autoren": list(w.autoren)} if aufgabe == "seite_lesen" else {"autor": "; ".join(w.autoren) or None}
    return {
        "richtig": richtig[-1]["antwort"] if richtig else {"titel": w.titel, **autor},
        "gelesen": bool(richtig),
        "falsch": [a for a in alle if a not in richtig],
    }


def _hat_titel(antworten: list[dict]) -> bool:
    return any(a["gueltig"] and a["antwort"].get("titel") for a in antworten)


def _wahrheiten(s: Sammlung) -> dict[str, Wahrheit]:
    ergebnis = {}
    for kennung, e in sorted(s.exemplare.items()):
        fragen = []
        for fund in e["buchruecken"]:
            if z := s.funde.get(fund):
                fragen += [("ruecken_lesen", z["sha256"]), ("ruecken_lesen", gewendete_eingabe(z["sha256"]))]
        for aufnahme in s.buchaufnahmen_von(kennung):
            fragen += [("seite_lesen", z["sha256"]) for z in s.seiten.get(aufnahme, ())]
        lesungen = [a["antwort"] for f in fragen for a in _antworten(s, *f) if a["gueltig"]]
        if w := wahrheit(e, s.ausgaben.get(e["ausgabe"]), s.korrekturen.get(kennung, ()), lesungen):
            ergebnis[kennung] = w
    return ergebnis


def _boeden(s: Sammlung, kennung: str) -> set[str]:
    """Jeder Boden, auf dem das Buch je stand, geschrieben wie im Pilot."""
    return {f"{z['kasten']}.{z['boden'] or 'ohne-Boden'}" for z in s.orte.get(kennung, ())}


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
            if lesungen[andere]["gelesen"] and not lesungen[eingabe]["gelesen"]:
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


def _aus_der_liste(s: Sammlung, kennung: str, w: Wahrheit) -> Iterator[dict]:
    for aufgabe, eingabe in s.textfragen_von(kennung):
        texte = [z["text"] for z in s.fragen.get((aufgabe, eingabe), ()) if z["text"]]
        if aufgabe != "ausgabe_waehlen" or not texte:
            continue
        fest, index = platz(texte[0], w)
        if fest:
            alle = _antworten(s, aufgabe, eingabe)
            richtig = lambda a: a["gueltig"] and a["antwort"].get("index") == index
            yield {"aufgabe": aufgabe, "eingabe": eingabe, "text": texte[0], "richtig": {"index": index},
                   "gelesen": any(map(richtig, alle)), "falsch": [a for a in alle if not richtig(a)]}


def _rahmen(s: Sammlung, wahrheiten: Mapping[str, Wahrheit], hole) -> Iterator[dict]:
    buch_zu = {f: k for k, e in s.exemplare.items() for f in e["buchruecken"]}
    je_bild: dict[str, list[dict]] = {}
    for z in s.funde.values():
        je_bild.setdefault(z["bild"], []).append(z)
    for kennung, funde in sorted(je_bild.items()):
        foto = s.fotos.get(kennung)
        rahmen = []
        for z in sorted(funde, key=lambda z: (z["boden_im_bild"], z["x"], z["y"], z["buchruecken"])):
            w = wahrheiten.get(buch_zu.get(z["buchruecken"], ""))
            rahmen.append({
                "rahmen": {n: z[n] for n in ("x", "y", "breite", "hoehe")}, "winkel": z["winkel"],
                "boden": z["boden_im_bild"], "herkunft": w and w.herkunft})
        if foto is None or not any(r["herkunft"] for r in rahmen):
            continue
        if bild := hole("buchruecken_finden", foto["sha256"], foto["datei"]):
            yield {"aufgabe": "buchruecken_finden", "eingabe": foto["sha256"], "bild": bild,
                   "kasten": foto["kasten"], "richtig": {"buchruecken": rahmen}}


def beispiele(s: Sammlung, hole, anteil: float, zurueckgehalten: set[str]) -> Iterator[dict]:
    """`hole`: wie `_Bilder.hole`. `zurueckgehalten`: Böden, die nie in den Lernteil kommen."""
    wahrheiten = _wahrheiten(s)
    nur_pruefen = {w.werk for k, w in wahrheiten.items() if _boeden(s, k) & zurueckgehalten}
    for kennung, w in wahrheiten.items():
        teil = "pruefen" if w.werk in nur_pruefen or im_pruefteil(f"werk:{w.werk}", anteil) else "lernen"
        for b in (*_vom_ruecken(s, kennung, w, hole), *_von_den_seiten(s, kennung, w, hole),
                  *_aus_der_liste(s, kennung, w)):
            yield {**b, "teil": teil, "herkunft": w.herkunft, "exemplar": kennung,
                   "werk": {"titel": w.titel, "autoren": list(w.autoren)},
                   "sprache": (s.ausgaben.get(s.exemplare[kennung]["ausgabe"]) or {}).get("sprache")}
    # Ein Regalfoto zeigt viele Werke: Geteilt wird nach Kasten, damit derselbe Boden nie auf beiden Seiten steht
    kaesten = {b.rsplit(".", 1)[0] for b in zurueckgehalten}
    for b in _rahmen(s, wahrheiten, hole):
        kasten = b.pop("kasten")
        pruefen = kasten in kaesten or im_pruefteil(f"kasten:{kasten}", anteil)
        yield {**b, "teil": "pruefen" if pruefen else "lernen"}


def _zurueckgehalten(bilder_wurzel: Path, schema: str) -> set[str]:
    datei = bilder_wurzel.parent / "pilot" / schema / "zurueckgehalten.json"
    if not datei.is_file():
        return set()
    return {boden for boden, zurueck in json.loads(datei.read_text(encoding="utf-8")).items() if zurueck}


def schreibe(zeilen: Mapping[str, list[dict]], sammlung: str, lager: OrdnerAblage, konfig, anteil: float,
             ziel: Path) -> Counter:
    """Je Aufgabe eine JSONL-Datei, die Bilder daneben. Gibt die Zahl je Aufgabe, Teil und Herkunft."""
    s = Sammlung(zeilen)
    zahlen: Counter = Counter()

    def fuelle(neu: Path) -> None:
        (neu / "bilder").mkdir(mode=0o700)
        hole = _Bilder(s, lager, sammlung, konfig, neu).hole
        je: dict[str, list[dict]] = {a: [] for a in AUFGABEN}
        fertig = set()
        for b in beispiele(s, hole, anteil, _zurueckgehalten(lager.wurzel, lager.ordner(sammlung).name)):
            # Dieselbe Frage kann zu zwei Exemplaren gehören, etwa zwei gleichen Büchern
            if (b["aufgabe"], b["eingabe"]) not in fertig:
                fertig.add((b["aufgabe"], b["eingabe"]))
                je[b["aufgabe"]].append(b)
                zahlen[b["aufgabe"], b["teil"], b.get("herkunft", "gemischt")] += 1
        for aufgabe, alle in je.items():
            alle.sort(key=lambda b: b["eingabe"])
            ordner.schreibe(neu / f"{aufgabe}.jsonl", "".join(ids.kanonisch(b) + "\n" for b in alle))

    ordner.ersetze(ziel, fuelle)
    return zahlen
