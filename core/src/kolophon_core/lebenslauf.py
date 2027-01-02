"""Der Lebenslauf eines Buchs: was die Tabellen einer Sammlung über es wissen, der Reihe nach.

Rein aus Zeilen laut contracts/tabellen/. Nichts wird gedeutet oder ergänzt: Wo ein Beleg fehlt, steht
nichts. Entscheidung 0023.
"""
import hashlib
import json
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, field
from datetime import datetime

GEBRAUCHT = (
    "exemplare", "ausgaben", "standorte", "statusverlauf", "korrekturen", "sichtungen", "aufnahmen",
    "fotos", "buchseiten", "buchruecken", "ereignisse", "rueckmeldungen", "katalogantworten",
    "ki_antworten", "ki_aufrufe", "ki_eingaben", "ki_prompts", "spuren", "laeufe")
# Gleichzeitiges in dieser Folge; eine Fassung steht nach allem, woraus sie entstand
_FOLGE = ("gesehen", "aufgenommen", "eingabe", "standort", "status", "gefragt", "nachgeschlagen",
          "umgestellt", "fassung")
# In dieser Folge fragt die Pipeline; Unbekanntes kommt danach
_AUFGABEN = ("buchruecken_finden", "ruecken_lesen", "seite_lesen", "ausgabe_waehlen", "buch_einordnen")
_FASSUNG = ("titel", "autor", "verlag", "sprache", "ausgabe", "erkennung", "bestaetigt", "vorgemerkt",
            "standort", "ruecken_bild")
# Tiefer verschachtelt antwortet kein Schema; so etwas bleibt Text, sonst scheitert jede Ausgabe daran
_TIEFE = 20
_AUSGABE = ("titel", "autoren", "verlag", "auflage", "erscheinungsjahr", "isbn", "quelle")
ORT = ("raum", "kasten", "boden", "reihe", "position")
# Felder einer Korrektur, die eine Fassung anders nennt
_ANDERS_GENANNT = {"autoren": "autor"}


@dataclass(frozen=True)
class Bild:
    """`datei` ab dem Ordner der Sammlung; `rahmen`: links, oben, Breite und Höhe als Anteil."""

    art: str
    datei: str
    rahmen: tuple[float, float, float, float] | None = None


@dataclass(frozen=True)
class Eintrag:
    zeitpunkt: datetime
    art: str
    beleg: str
    daten: Mapping
    bilder: tuple[Bild, ...] = ()
    frueher: bool = False  # Der Beleg gehört inzwischen zu einem anderen Buch


@dataclass(frozen=True)
class Lebenslauf:
    exemplar: str
    jetzt: Mapping
    eintraege: tuple[Eintrag, ...]
    kennzahlen: Mapping
    bild: str | None = None  # das Rückenbild, `datei` wie bei `Bild`


def ausschnitt(sha256: str) -> str:
    return f"bilder/{sha256}.jpg"


def gewendete_eingabe(sha256: str) -> str:
    """Eingabe der Lesung eines um 180° gedrehten Rückens (contracts/README.md, „Gedrehte Lesung“)."""
    return hashlib.sha256(f"{sha256}gewendet".encode()).hexdigest()


def _flach(wert, tiefe: int = _TIEFE) -> bool:
    if not isinstance(wert, dict | list):
        return True
    return tiefe > 0 and all(_flach(w, tiefe - 1) for w in (wert.values() if isinstance(wert, dict) else wert))


def antwort(rohantwort: str | None):
    """Als JSON, wenn es eines ist, sonst wie es dasteht."""
    try:
        wert = json.loads(rohantwort) if rohantwort else None
    except (ValueError, RecursionError):
        return rohantwort
    return wert if _flach(wert) else rohantwort


def _nach(zeilen: Iterable[dict], *spalten: str) -> dict:
    schluessel = (lambda z: z[spalten[0]]) if len(spalten) == 1 else lambda z: tuple(z[s] for s in spalten)
    return {schluessel(z): z for z in zeilen}


def _gruppen(zeilen: Iterable[dict], *spalten: str) -> dict:
    ergebnis: dict = {}
    for z in zeilen:
        ergebnis.setdefault(z[spalten[0]] if len(spalten) == 1 else tuple(z[s] for s in spalten), []).append(z)
    return ergebnis


@dataclass
class _Entstehung:
    """Ein Eintrag mit der Zeit, nach der er einsortiert wird."""

    eintrag: Eintrag
    platz: datetime = field(default=None)

    def schluessel(self):
        e = self.eintrag
        aufgabe = e.daten.get("aufgabe")
        schritt = _AUFGABEN.index(aufgabe) if aufgabe in _AUFGABEN else len(_AUFGABEN)
        nummer = e.daten.get("nummer") or e.daten.get("versuch") or 0
        return self.platz or e.zeitpunkt, _FOLGE.index(e.art), schritt, nummer, e.beleg


class Sammlung:
    """Die Zeilen einer Sammlung, nachschlagbar. `zeilen`: je Tabelle aus `GEBRAUCHT` ihre Zeilen."""

    def __init__(self, zeilen: Mapping[str, list[dict]]):
        self.exemplare = _nach(zeilen["exemplare"], "exemplar")
        self.ausgaben = _nach(zeilen["ausgaben"], "ausgabe")
        self.fotos = _nach(zeilen["fotos"], "bild")
        self.funde = _nach(zeilen["buchruecken"], "buchruecken")
        self.aufnahmen = _nach(zeilen["aufnahmen"], "aufnahme")
        self.eigene_aufnahmen = _gruppen(zeilen["aufnahmen"], "exemplar")
        self.seiten = _gruppen(zeilen["buchseiten"], "aufnahme")
        self.ereignisse = _nach(zeilen["ereignisse"], "ereignis")
        self.katalogantworten = _nach(zeilen["katalogantworten"], "katalogantwort")
        self.antworten = _gruppen(zeilen["ki_antworten"], "aufgabe", "eingabe")
        self.aufrufe = _nach(zeilen["ki_aufrufe"], "ki_antwort")
        self.fragen = _gruppen(zeilen["ki_eingaben"], "aufgabe", "eingabe")
        self.prompts = _nach(zeilen["ki_prompts"], "prompt_sha256")
        self.laeufe = sorted(zeilen["laeufe"], key=lambda z: z["beginn"])
        self.orte = _gruppen(zeilen["standorte"], "exemplar")
        self.status = _gruppen(zeilen["statusverlauf"], "exemplar")
        self.korrekturen = _gruppen(zeilen["korrekturen"], "exemplar")
        self.korrigiert = _gruppen(zeilen["korrekturen"], "ereignis")
        self.sichtungen = [z for z in zeilen["sichtungen"] if z["umstellung"]]
        self.fassungen = _gruppen(
            sorted((z for z in zeilen["rueckmeldungen"] if z["art"] == "buch"), key=lambda z: z["nummer"]),
            "kennung")
        self.spuren: dict[str, dict[str, list[str]]] = {}
        for z in sorted(zeilen["spuren"], key=lambda z: z["beleg"]):
            self.spuren.setdefault(z["exemplar"], {}).setdefault(z["art"], []).append(z["beleg"])

    def heutiges(self, exemplar: str) -> dict | None:
        """Die Zeile, solange es das Buch gibt: In `exemplare` bleibt sie auch danach stehen."""
        fassungen = self.fassungen.get(exemplar)
        return None if fassungen and fassungen[-1]["geloescht"] else self.exemplare.get(exemplar)

    def kennungen(self) -> list[str]:
        """Auch Bücher, die es nicht mehr gibt, etwa nach dem Zusammenlegen zweier Funde."""
        return sorted({*self.exemplare, *self.fassungen, *self.spuren})

    def funde_von(self, exemplar: str) -> dict[str, bool]:
        """Je Fund, ob er noch zu diesem Buch gehört."""
        jetzt = set((self.exemplare.get(exemplar) or {}).get("buchruecken") or ())
        alle = jetzt | set(self.spuren.get(exemplar, {}).get("fund", ()))
        return {f: f in jetzt for f in sorted(alle) if f in self.funde}

    def buchaufnahmen_von(self, exemplar: str) -> list[str]:
        eigene = (self.exemplare.get(exemplar) or {}).get("aufnahme")
        alle = {eigene, *self.spuren.get(exemplar, {}).get("aufnahme", ())}
        alle |= {a["aufnahme"] for a in self.eigene_aufnahmen.get(exemplar, ())}
        return sorted(a for a in alle if a in self.aufnahmen and self.aufnahmen[a]["art"] == "buch")

    def textfragen_von(self, exemplar: str) -> list[tuple[str, str]]:
        """Aufgabe und Eingabe der Fragen, die nicht schon aus einem Bild des Buchs folgen."""
        return [tuple(b.split("/", 1)) for b in self.spuren.get(exemplar, {}).get("ki_eingabe", ())]

    def frage_zu(self, ki_antwort: dict) -> dict | None:
        """Die Zeile aus `ki_eingaben`. Ist der Aufruf nicht mitgeschrieben, die nachgetragene."""
        fragen = self.fragen.get((ki_antwort["aufgabe"], ki_antwort["eingabe"]), [])
        aufruf = self.aufrufe.get(ki_antwort["ki_antwort"])
        if aufruf:
            return next((f for f in fragen if f["inhalt"] == aufruf["inhalt"]), None)
        return next((f for f in fragen if f["nachgetragen"]), None)

    def lauf_der_rueckmeldung(self, nummer: int) -> dict | None:
        return next((z for z in self.laeufe if z["vorige_rueckmeldung"] < nummer <= z["letzte_rueckmeldung"]), None)


def _gesehen(s: Sammlung, exemplar: str) -> Iterator[Eintrag]:
    for fund, gehoert in s.funde_von(exemplar).items():
        z = s.funde[fund]
        foto = s.fotos.get(z["bild"])
        if foto is None:
            continue
        bilder = (Bild("foto", foto["datei"], (z["x"], z["y"], z["breite"], z["hoehe"])),
                  Bild("ausschnitt", ausschnitt(z["sha256"])))
        yield Eintrag(foto["aufgenommen"], "gesehen", fund, {
            "aufnahme": z["aufnahme"], "kasten": foto["kasten"], "boden": foto["boden"],
            "boden_im_bild": z["boden_im_bild"], "winkel": z["winkel"], "gefunden": z["gefunden"],
        }, bilder, not gehoert)


def _aufgenommen(s: Sammlung, exemplar: str) -> Iterator[Eintrag]:
    for aufnahme in s.buchaufnahmen_von(exemplar):
        a = s.aufnahmen[aufnahme]
        seiten = sorted(s.seiten.get(aufnahme, ()), key=lambda z: z["bild"])
        yield Eintrag(a["abgeschlossen"], "aufgenommen", aufnahme, {
            "seiten": [z["seite"] for z in seiten], "barcodes": [z["barcode"] for z in seiten if z["barcode"]],
            **{n: a[n] for n in ORT},
        }, tuple(Bild(z["seite"], s.fotos[z["bild"]]["datei"]) for z in seiten if z["bild"] in s.fotos))


def _ki(s: Sammlung, aufgabe: str, eingabe: str, *, bild: Bild | None = None, frueher: bool = False,
        gewendet: bool = False) -> Iterator[Eintrag]:
    """Jeder Aufruf zu einer Frage, auch gescheiterte. `bild` ersetzt das nicht mitgeschriebene."""
    for z in s.antworten.get((aufgabe, eingabe), ()):
        frage = s.frage_zu(z) or {}
        aufruf = s.aufrufe.get(z["ki_antwort"]) or {}
        gesendet = Bild("gefragt", ausschnitt(frage["bild_sha256"])) if frage.get("bild_sha256") else bild
        yield Eintrag(z["zeitpunkt"], "gefragt", z["ki_antwort"], {
            "aufgabe": aufgabe, "modell": z["modell"], "prompt_version": z["prompt_version"],
            "versuch": z["versuch"], "gueltig": z["gueltig"], "antwort": antwort(z["rohantwort"]),
            "gewendet": gewendet, "text": frage.get("text"), "nachgetragen": bool(frage.get("nachgetragen")),
            "gedanken": aufruf.get("gedanken"), "prompt_sha256": aufruf.get("prompt_sha256"),
            "eingabe_token": z["eingabe_token"], "ausgabe_token": z["ausgabe_token"],
            "kosten_usd": z["kosten_usd"],
        }, (gesendet,) if gesendet else (), frueher)


def _gefragt(s: Sammlung, exemplar: str) -> Iterator[Eintrag]:
    for fund, gehoert in s.funde_von(exemplar).items():
        sha = s.funde[fund]["sha256"]
        bild = Bild("ausschnitt", ausschnitt(sha))
        yield from _ki(s, "ruecken_lesen", sha, bild=bild, frueher=not gehoert)
        yield from _ki(s, "ruecken_lesen", gewendete_eingabe(sha), bild=bild, frueher=not gehoert, gewendet=True)
    for aufnahme in s.buchaufnahmen_von(exemplar):
        for z in s.seiten.get(aufnahme, ()):
            foto = s.fotos.get(z["bild"])
            yield from _ki(s, "seite_lesen", z["sha256"], bild=foto and Bild(z["seite"], foto["datei"]))
    for aufgabe, eingabe in s.textfragen_von(exemplar):
        yield from _ki(s, aufgabe, eingabe)


def _nachgeschlagen(s: Sammlung, exemplar: str) -> Iterator[Eintrag]:
    for kennung in s.spuren.get(exemplar, {}).get("katalogantwort", ()):
        if z := s.katalogantworten.get(kennung):
            yield Eintrag(z["zeitpunkt"], "nachgeschlagen", kennung, {
                n: z[n] for n in ("quelle", "anfrage", "status", "rohantwort")})


def _ort(z: Mapping | None) -> dict | None:
    return z and {n: z.get(n) for n in ORT}


def _kurz(ausgabe: Mapping | None) -> dict | None:
    return ausgabe and {n: ausgabe.get(n) for n in _AUSGABE}


def _angaben(s: Sammlung, kennung: str | None) -> dict:
    """Was eine bestätigte Ausgabe sagt. Nichts bei der eigenen eines berichtigten Buchs: Ihre Kennung bleibt,
    ihr Inhalt ändert sich mit jeder Korrektur, und wie er damals lautete, steht nirgends.
    """
    ausgabe = s.ausgaben.get(kennung) or {}
    return {} if ausgabe.get("quelle") == "hand" else ausgabe


def _davor(s: Sammlung, exemplar: str, x: Mapping) -> dict:
    """Was vor einer Eingabe galt: `{"vorher": …}`, oder nichts, wenn es niemand mehr weiß."""
    daten, wann = json.loads(x["daten"]), x["zeitpunkt"]
    if x["art"] == "status_geaendert":
        zeilen = [z for z in s.status.get(exemplar, ()) if z["zeitpunkt"] < wann]
        return {"vorher": max(zeilen, key=lambda z: z["zeitpunkt"])["status"]} if zeilen else {}
    if x["art"] == "standort_geaendert":
        zeilen = [z for z in s.orte.get(exemplar, ()) if z["gueltig_von"] < wann]
        return {"vorher": _ort(max(zeilen, key=lambda z: z["gueltig_von"]))} if zeilen else {}
    if x["art"] not in ("angabe_korrigiert", "ausgabe_bestaetigt", "freigegeben"):
        return {}
    feld = daten.get("feld", "ausgabe")
    fruehere = [z for z in s.korrekturen.get(exemplar, ()) if z["zeitpunkt"] < wann]
    if feld != "ausgabe":
        for z in sorted(fruehere, key=lambda z: (z["zeitpunkt"], z["ereignis"]), reverse=True):
            wert = None if z["wert"] is None else json.loads(z["wert"])
            if z["feld"] == feld:
                return {"vorher": wert}
            # Eine bestätigte Ausgabe setzt, was sie weiß, auch früher Berichtigtes
            if z["feld"] == "ausgabe" and (gesetzt := _angaben(s, wert).get(feld)) not in (None, "", []):
                return {"vorher": gesetzt}
    # Die Zeit einer Rückmeldung ist die ihres jüngsten Belegs: Liegt sie davor, kannte sie die Eingabe nicht
    fassungen = [z for z in s.fassungen.get(exemplar, ()) if z["daten"] and z["zeitpunkt"] < wann]
    if not fassungen:
        return {}
    alt = json.loads(fassungen[-1]["daten"])
    if feld == "ausgabe":
        # Was seit dieser Fassung berichtigt wurde, steht noch in keiner
        neuer = any(z["zeitpunkt"] > fassungen[-1]["zeitpunkt"] for z in fruehere)
        return {} if neuer else {"vorher": _kurz(alt["ausgabe"])}
    name = _ANDERS_GENANNT.get(feld, feld)
    if name in alt:
        return {"vorher": alt[name]}
    return {"vorher": alt["ausgabe"][feld]} if feld in (alt["ausgabe"] or {}) else {}


def _eingaben(s: Sammlung, exemplar: str) -> Iterator[Eintrag]:
    for kennung in s.spuren.get(exemplar, {}).get("ereignis", ()):
        x = s.ereignisse.get(kennung)
        if x is None:
            continue
        daten = json.loads(x["daten"])
        if x["art"] == "freigegeben":
            daten["ausgabe"] = next((z.get("ausgabe") for z in daten["exemplare"] if z["exemplar"] == exemplar), None)
        if x["art"] in ("ausgabe_bestaetigt", "freigegeben"):
            daten["angaben"] = _kurz(_angaben(s, daten["ausgabe"]) or None)
        davor = {} if x["art"] == "freigegeben" and not daten["ausgabe"] else _davor(s, exemplar, x)
        gilt_fuer = {z["exemplar"] for z in s.korrigiert.get(kennung, ())}
        yield Eintrag(x["zeitpunkt"], "eingabe", kennung, {
            "was": x["art"], "geraet": x["geraet"], "empfangen": x["empfangen"], "daten": daten, **davor,
        }, (), bool(gilt_fuer) and exemplar not in gilt_fuer)


def _orte_und_status(s: Sammlung, exemplar: str) -> Iterator[Eintrag]:
    for z in s.orte.get(exemplar, ()):
        yield Eintrag(z["gueltig_von"], "standort", exemplar, {**_ort(z), "bis": z["gueltig_bis"]})
    for z in s.status.get(exemplar, ()):
        yield Eintrag(z["zeitpunkt"], "status", z["ereignis"] or exemplar, {"status": z["status"]})
    for z in s.sichtungen:
        if exemplar not in (z["exemplar"], z["umgestelltes_exemplar"]):
            continue
        bilder = tuple(Bild(art, ausschnitt(z[n])) for art, n in
                       (("vorher", "ruecken_vorher"), ("nachher", "ruecken_nachher")) if z[n])
        yield Eintrag(z["zeitpunkt"], "umgestellt", z["sichtung"], {
            "von": antwort(z["von"]), "nach": antwort(z["nach"]), "vergleich": z["vergleich"],
            "entscheidung": z["entscheidung"]}, bilder, z["exemplar"] not in (None, exemplar))


def _fassung(daten: Mapping) -> dict:
    return {n: _kurz(daten.get(n)) if n == "ausgabe" else _ort(daten.get(n)) if n == "standort"
            else daten.get(n) for n in _FASSUNG}


def _platz_ohne_lauf(zeitpunkt: datetime, antwortzeiten: list[datetime], marken: list[datetime]) -> datetime:
    """Wann diese Fassung entstand, weiß niemand. Sicher ist nur: nicht vor den Antworten, auf denen sie beruht.

    Ihr Zeitpunkt ist der des jüngsten Belegs, etwa des Fotos. Gefragt wurde danach, aber vor der
    nächsten Marke.
    """
    def bis(wann: datetime) -> list[datetime]:
        ende = next((m for m in marken if m > wann), None)
        return [t for t in antwortzeiten if ende is None or t < ende]

    # Kam vor der ersten Frage schon die nächste Eingabe, zählt, was ab der ersten Frage zusammengehört
    davor = bis(zeitpunkt) or (bis(min(antwortzeiten)) if antwortzeiten else [])
    return max([zeitpunkt, *davor])


def _fassungen(s: Sammlung, exemplar: str, antwortzeiten: list[datetime],
               eingabezeiten: list[datetime]) -> Iterator[_Entstehung]:
    """Was das System wann für dieses Buch hielt, jeweils nur, was sich geändert hat."""
    alt = dict.fromkeys(_FASSUNG)
    marken = sorted({*eingabezeiten, *(z["zeitpunkt"] for z in s.fassungen.get(exemplar, ())),
                     *(x["beginn"] for x in s.laeufe[:1])})
    for z in s.fassungen.get(exemplar, ()):
        neu = _fassung(json.loads(z["daten"])) if z["daten"] else dict.fromkeys(_FASSUNG)
        lauf = s.lauf_der_rueckmeldung(z["nummer"])
        if lauf is None:
            platz = _platz_ohne_lauf(z["zeitpunkt"], antwortzeiten, marken)
        else:
            spaeter = next((x["beginn"] for x in s.laeufe if x["beginn"] > lauf["beginn"]), None)
            im_lauf = [t for t in antwortzeiten if t >= lauf["beginn"] and (spaeter is None or t < spaeter)]
            platz = max([lauf["beginn"], z["zeitpunkt"], *im_lauf])
        yield _Entstehung(Eintrag(lauf["beginn"] if lauf else z["zeitpunkt"], "fassung", str(z["nummer"]), {
            "nummer": z["nummer"], "geloescht": z["geloescht"],
            "geaendert": {n: {"alt": alt[n], "neu": neu[n]} for n in _FASSUNG if alt[n] != neu[n]},
            "programm": lauf and lauf["programm"], "zeit_bekannt": lauf is not None}), platz)
        alt = neu


def _jetzt(s: Sammlung, exemplar: str) -> dict:
    fassungen = s.fassungen.get(exemplar, ())
    e = s.heutiges(exemplar)
    letzte = next((json.loads(z["daten"]) for z in reversed(fassungen) if z["daten"]), {})
    ausgabe = s.ausgaben.get(e["ausgabe"]) if e else letzte.get("ausgabe")
    orte = [z for z in s.orte.get(exemplar, ()) if z["gueltig_bis"] is None]
    return {
        "vorhanden": e is not None, "titel": letzte.get("titel"), "autor": letzte.get("autor"),
        "ausgabe": _kurz(ausgabe), "standort": _ort(orte[0]) if orte else _ort(letzte.get("standort")),
        "status": e and e["status"], "erkennung": e["erkennung"] if e else letzte.get("erkennung"),
        "bestaetigt": e["bestaetigt"] if e else letzte.get("bestaetigt"),
    }


def _kennzahlen(s: Sammlung, exemplar: str, eintraege: list[Eintrag]) -> dict:
    # Was inzwischen zu einem anderen Buch gehört, zählt dort
    eintraege = [e for e in eintraege if not e.frueher]
    gefragt = [e for e in eintraege if e.art == "gefragt"]
    eingaben = [e.daten["was"] for e in eintraege if e.art == "eingabe"]
    return {
        "sichtungen": len({e.daten.get("aufnahme", e.beleg) for e in eintraege if e.art in ("gesehen", "aufgenommen")}),
        "versuche": len(gefragt), "gescheitert": sum(not e.daten["gueltig"] for e in gefragt),
        "korrekturen": eingaben.count("angabe_korrigiert"),
        "eingaben": len(eingaben), "umzuege": max(0, len(s.orte.get(exemplar, ())) - 1),
        "kosten_usd": round(sum(e.daten["kosten_usd"] or 0.0 for e in gefragt), 6),
    }


def lebenslauf(s: Sammlung, exemplar: str) -> Lebenslauf:
    eintraege = [
        *_gesehen(s, exemplar), *_aufgenommen(s, exemplar), *_gefragt(s, exemplar),
        *_nachgeschlagen(s, exemplar), *_eingaben(s, exemplar), *_orte_und_status(s, exemplar)]
    antworten = [e.zeitpunkt for e in eintraege if e.art in ("gefragt", "nachgeschlagen")]
    eingaben = [e.zeitpunkt for e in eintraege if e.art == "eingabe"]
    alle = sorted([*map(_Entstehung, eintraege), *_fassungen(s, exemplar, antworten, eingaben)],
                  key=_Entstehung.schluessel)
    geordnet = [x.eintrag for x in alle]
    sha = (s.exemplare.get(exemplar) or {}).get("ruecken_sha256")
    return Lebenslauf(exemplar, _jetzt(s, exemplar), tuple(geordnet), _kennzahlen(s, exemplar, geordnet),
                      sha and ausschnitt(sha))
