"""Woran es lag, wenn ein Buch nicht oder nur langsam erkannt wurde."""
import statistics
from collections import Counter

GRUENDE = {
    "zwei_isbn": "zwei verschiedene ISBN im Bild",
    "issn": "nur eine ISSN, keine ISBN",
    "reclam": "nur eine Reclam-Nummer, keine ISBN",
    "nummer_ungueltig": "Nummer gesehen, aber falsch oder unvollständig gelesen",
    "einmal_gelesen": "ISBN gelesen, aber nicht oft genug gleich",
    "code_schmal": "Strichcode zu klein im Bild",
    "code_breit": "Strichcode zu groß im Bild",
    "code_unlesbar": "Strichcode gesehen, aber nicht lesbar",
    "scharfstellen": "Schärfe wurde gesucht",
    "verwackelt": "lag nicht ruhig",
    "dunkel": "zu dunkel",
    "lichtfleck": "Lichtfleck im Bild",
    "unscharf": "Bild unscharf",
    "rechner": "Rechner ausgelastet",
    "textlesen": "Texterkennung zu langsam oder noch mit dem vorigen Bild beschäftigt",
    "kein_text": "kein Text im Bild gefunden",
    "keine_nummer": "Text gelesen, aber keine Nummer darin",
    "unklar": "unklar",
}
_NUMMERN = ("zwei_isbn", "issn", "reclam", "nummer_ungueltig")


def gruende(auflage, lesungen, wartezeit: float, konfig) -> list[str]:
    """Schlüssel aus `GRUENDE`, der wichtigste zuerst; leer, wenn es flott ging."""
    k, lesen = konfig["messung"], konfig["lesen"]
    # Wo gefragt werden musste, steht das immer da, auch wenn es flott ging
    if auflage.fertig and wartezeit < k["langsam_sekunden"]:
        return ["zwei_isbn"] if auflage.auswahl else []
    befunde = Counter(z.befund for z in lesungen)
    # Steht am Ende doch eine ISBN da, war die Nummer des Hefts nicht das Hindernis
    gefunden = [n for n in _NUMMERN if befunde[n] and not (auflage.isbn and n in ("issn", "reclam"))]
    if (auflage.mehrere or auflage.auswahl) and "zwei_isbn" not in gefunden:
        gefunden.insert(0, "zwei_isbn")  # Strichcodes: Davon weiß keine Lesung des Aufdrucks
    if befunde["gelesen"] and not auflage.isbn and not auflage.auswahl:
        gefunden.append("einmal_gelesen")
    gefunden += _strichcode(auflage, k, lesen)
    if auflage.sucht > k["scharfstellen_sekunden"]:
        gefunden.append("scharfstellen")
    if auflage.bildzeiten and auflage.ruhezeit < k["ruhig_anteil"] * wartezeit:
        gefunden.append("verwackelt")
    gefunden += _bild(auflage, k, lesen)
    gefunden += _tempo(auflage, lesungen, wartezeit, k)
    if not set(gefunden) & {*_NUMMERN, "einmal_gelesen"}:
        gefunden += [n for n in ("kein_text", "keine_nummer") if befunde[n] > k["befund_anteil"] * len(lesungen)]
    return gefunden or ["unklar"]


def _strichcode(auflage, k, lesen) -> list[str]:
    if auflage.art == "strichcode" or len(auflage.breiten) < k["code_bilder"]:
        return []
    schmal, breit = lesen["code_breite"]
    weite = statistics.median(auflage.breiten)
    return ["code_schmal" if weite < schmal else "code_breit" if weite > breit else "code_unlesbar"]


def _bild(auflage, k, lesen) -> list[str]:
    if not auflage.guete:
        return []
    schaerfe, fleck, hell = (auflage.mittel(n) for n in range(3))
    return [name for name, trifft in (("dunkel", hell < lesen["dunkel"]), ("lichtfleck", fleck > k["lichtfleck"]),
                                      ("unscharf", schaerfe < k["unscharf"])) if trifft]


def _tempo(auflage, lesungen, wartezeit: float, k) -> list[str]:
    lesezeit = sum(z.ende - z.beginn for z in lesungen)
    bildzeit = statistics.median(auflage.bildzeiten) if auflage.bildzeiten else 0
    if bildzeit > k["bildzeit_hoechstens"] or lesungen and lesezeit / len(lesungen) > k["lesung_hoechstens"]:
        return ["rechner"]
    if auflage.art == "strichcode" or wartezeit < k["erste_lesung_hoechstens"]:
        return []
    spaet = not lesungen or lesungen[0].beginn - auflage.ab > k["erste_lesung_hoechstens"]
    return ["textlesen"] if spaet or auflage.isbn and lesezeit > k["lesezeit_anteil"] * wartezeit else []
