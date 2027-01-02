"""Was im Lebenslauf steht, in Worten. Nur Text: Das Maskieren macht die Seite."""
from collections.abc import Mapping

from kolophon_core.lebenslauf import ORT, Eintrag

AUFGABEN = {
    "buchruecken_finden": "Rücken finden", "ruecken_lesen": "Rücken lesen", "seite_lesen": "Seite lesen",
    "ausgabe_waehlen": "Ausgabe wählen", "buch_einordnen": "Einordnen", "ruecken_vergleichen": "Rücken vergleichen",
}
EINGABEN = {
    "ausgabe_bestaetigt": "Ausgabe bestätigt", "angabe_korrigiert": "Korrigiert", "isbn_gescannt": "ISBN gescannt",
    "freigegeben": "Freigegeben", "vorgemerkt": "Vorgemerkt", "entscheidung_besonders": "Entschieden",
    "status_geaendert": "Status geändert", "standort_geaendert": "Umgestellt",
    "ankauf_gemeldet": "Antwort eines Ankäufers", "paket_zugeordnet": "Paket zugeordnet",
    "doch_zwei_buecher": "Doch zwei Bücher",
    "umstellung_geklaert": "Umstellung geklärt",
}
_ARTEN = {
    "gesehen": "Im Regal fotografiert", "aufgenommen": "Einzeln fotografiert", "standort": "Standort",
    "status": "Status", "nachgeschlagen": "Im Katalog gesucht", "umgestellt": "Als umgestellt erkannt",
}
BILDER = {
    "foto": "Foto des Regals", "ausschnitt": "Buchrücken", "gefragt": "Bild, das die KI bekam",
    "vorderseite": "Vorderseite", "ruecken": "Rücken", "rueckseite": "Rückseite", "impressum": "Impressum",
    "vorher": "Rücken am alten Platz", "nachher": "Rücken am neuen Platz",
}
FELDER = {
    "titel": "Titel", "autor": "Autor", "autoren": "Autoren", "verlag": "Verlag", "sprache": "Sprache",
    "ausgabe": "Ausgabe", "erkennung": "Erkennung", "bestaetigt": "bestätigt", "vorgemerkt": "vorgemerkt",
    "standort": "Standort", "ruecken_bild": "Rückenbild",
    "uebersetzer": "Übersetzer", "illustratoren": "Illustratoren",
    "originaltitel": "Originaltitel", "originalsprache": "Originalsprache", "reihe": "Reihe", "band": "Band",
    "auflage": "Auflage", "erscheinungsjahr": "Erscheinungsjahr", "druckjahr": "Druckjahr", "isbn": "ISBN",
    "zustand": "Zustand", "signiert": "signiert", "widmung": "Widmung", "schrift": "Schrift",
    "selbsteinschaetzung": "wie sicher", "isbn_text": "gedruckte ISBN", "gattung": "Gattung", "merkmale": "Merkmale",
    "begruendung": "Begründung",
}
_STATUS = {"zurueckgehalten": "zurückgehalten"}
_QUELLE = {"hand": "von Hand", "lesung": "laut Lesung"}
_ORT = {"raum": "", "kasten": "", "boden": "Boden ", "reihe": "Reihe ", "position": "Platz "}


def ort(wo: Mapping | None) -> str:
    return ", ".join(f"{_ORT[n]}{wo[n]}" for n in ORT if wo.get(n) is not None) if wo else "unbekannt"


def status(s: str | None) -> str | None:
    return _STATUS.get(s, s)


def ausgabe(a: Mapping | None) -> str:
    if not a:
        return "keine"
    teile = ("; ".join(a["autoren"] or ()), a["titel"], a["verlag"], a["auflage"], a["erscheinungsjahr"],
             a["isbn"] and f"ISBN {a['isbn']}", a["quelle"] and _QUELLE.get(a["quelle"], f"laut {a['quelle']}"))
    return ", ".join(str(t) for t in teile if t) or "ohne Angaben"


def wert(feld: str, w) -> str:
    if feld == "ausgabe":
        return ausgabe(w)
    if feld == "standort":
        return ort(w)
    if w is None or w == []:
        return "leer"
    if isinstance(w, bool):
        return "ja" if w else "nein"
    if feld == "ruecken_bild":
        return str(w)[:8]
    if isinstance(w, float):
        return str(w).replace(".", ",")
    return "; ".join(map(str, w)) if isinstance(w, list) else str(w)


def _antwort(a) -> str:
    if not isinstance(a, dict):
        return "keine Antwort" if a in (None, "") else str(a)
    if "index" in a and (a["index"] is None or type(a["index"]) is int):
        wahl = "keine davon" if a["index"] is None else f"Nummer {a['index'] + 1} der Liste"
        return f"{wahl}. {a.get('begruendung') or ''}".strip()
    # Ohne Feldnamen: Was die KI unter „standort“ oder „ausgabe“ schreibt, ist keiner und keine
    teile = [f"{FELDER.get(n, n)}: {wert('', w)}"
             for n, w in a.items() if w not in (None, [], "")]
    return ", ".join(teile) or "keine Angabe"


def titel(e: Eintrag) -> str:
    d = e.daten
    if e.art == "gefragt":
        gewendet = ", um 180° gedreht" if d["gewendet"] else ""
        return f"KI gefragt: {AUFGABEN.get(d['aufgabe'], d['aufgabe'])}{gewendet}"
    if e.art == "eingabe":
        return EINGABEN.get(d["was"], d["was"])
    if e.art == "fassung":
        if d["geloescht"]:
            return "Das Buch fällt weg"
        return "Neuer Stand" if d["zeit_bekannt"] else "Neuer Stand (wann genau, ist nicht festgehalten)"
    return _ARTEN[e.art]


def _bestaetigte(daten: Mapping) -> str:
    return ausgabe(daten["angaben"]) if daten["angaben"] else "so, wie die Angaben von Hand damals lauteten"


def _eingabe(d: Mapping) -> list[str]:
    daten, was = d["daten"], d["was"]
    vorher = lambda feld: [f"vorher: {wert(feld, d['vorher'])}"] if "vorher" in d else []
    if was == "angabe_korrigiert":
        feld = daten["feld"]
        return [f"{FELDER.get(feld, feld)}: {wert(feld, daten['wert'])}", *vorher(feld)]
    if was == "ausgabe_bestaetigt":
        return [_bestaetigte(daten), *vorher("ausgabe")]
    if was == "standort_geaendert":
        return [ort(daten.get("standort")), *vorher("standort")]
    if was == "status_geaendert":
        return [status(daten["status"]), *(["vorher: " + status(d["vorher"])] if "vorher" in d else [])]
    if was == "freigegeben":
        return [ort(daten), *([_bestaetigte(daten), *vorher("ausgabe")] if daten["ausgabe"]
                              else ["nur gesehen, keine Ausgabe bestätigt"])]
    if was == "isbn_gescannt":
        return [daten["isbn"], *([ort(daten["standort"])] if daten.get("standort") else [])]
    # Andere Exemplare derselben Eingabe gehören nicht auf diese Seite
    return [f"{FELDER.get(n, n)}: {wert(n, w)}" for n, w in daten.items()
            if n not in ("exemplar", "exemplare") and not isinstance(w, dict) and w is not None]


def zeilen(e: Eintrag) -> list[str]:
    """Was unter der Überschrift steht, das Wichtigste zuerst."""
    d = e.daten
    if e.art == "gesehen":
        return [ort({n: d.get(n) for n in ORT})]
    if e.art == "aufgenommen":
        return [ort(d), *(f"Strichcode: {b}" for b in d["barcodes"])]
    if e.art == "gefragt":
        brauchbar = "" if d["gueltig"] else "Nicht brauchbar: "
        kosten = f", {d['kosten_usd']:.4f} US-Dollar".replace(".", ",") if d["kosten_usd"] else ""
        return [f"{brauchbar}{_antwort(d['antwort'])}",
                f"{d['modell']}, Prompt {d['prompt_version']}, Versuch {d['versuch']}{kosten}"]
    if e.art == "nachgeschlagen":
        return [d["quelle"], "keine Antwort" if d["status"] is None else
                "beantwortet" if d["status"] == 200 else f"gescheitert (HTTP {d['status']})"]
    if e.art == "eingabe":
        return _eingabe(d)
    if e.art == "standort":
        return [ort(d)]
    if e.art == "status":
        return [status(d["status"])]
    if e.art == "umgestellt":
        return [f"von {ort(d['von'])}", f"nach {ort(d['nach'])}", f"Rückenvergleich: {d['vergleich'] or 'keiner'}"]
    if d["geloescht"]:
        return []
    vorher = lambda n, alt: "" if alt in (None, False) else f" (vorher: {wert(n, alt)})"
    return [f"{FELDER[n]}: {wert(n, x['neu'])}{vorher(n, x['alt'])}" for n, x in d["geaendert"].items()
            if not (x["alt"] is None and x["neu"] is False)] or ["andere Angaben geändert"]
