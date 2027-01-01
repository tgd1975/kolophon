"""Woran man eine Ausgabe in der Hand erkennt: Einband, Seitenzahl und Höhe laut Katalog.

Jede Funktion bekommt alle Angaben, die es zu einer Ausgabe gibt. Fehlt etwas oder widerspricht es
sich, bleibt es leer.
"""
import re
import unicodedata
from collections.abc import Iterable, Mapping, Sequence

# Nur ganze Arabische Zahlen; römisch gezählte Vorseiten zählen nicht mit
_SEITEN = re.compile(r"(?<!\d)(\d{1,5})[\s,]*(?:seiten|seite|s\b|pages|page\b|p\b)", re.IGNORECASE)
_UNGEFAEHR = re.compile(r"\b(?:ca|circa|etwa|env|ungefähr|ungef)\b", re.IGNORECASE)
_EIN_BAND = re.compile(r"\b1\s+(?:vol\b\.?|band\b|bd\b\.?)", re.IGNORECASE)
_EINGEKLAMMERT = re.compile(r"\[[^\[\]]*\]")
_ZAHL = r"\d{1,3}(?:[.,]\d+)?"
# Höchstens ein Leerzeichen je Stelle (`_glatt`): Mehrere `\s*` hintereinander kosten quadratische Zeit
_HOEHE = re.compile(rf"({_ZAHL}) ?(cm|mm)?(?: ?[x×] ?{_ZAHL})? ?(cm|mm)?")


def _form(text: str) -> str:
    return unicodedata.normalize("NFC", text).casefold()


def _glatt(angabe: str) -> str:
    """Zusammengesetzte Zeichen und je Lücke ein Leerzeichen."""
    return " ".join(unicodedata.normalize("NFC", angabe).split())


def einband(stellen: Iterable[str], woerter: Mapping[str, Sequence[str]]) -> str | None:
    """`woerter`: je Einband die Wörter, an denen man ihn erkennt. Nennen die Stellen zwei, keiner."""
    alles = " \n ".join(map(_form, stellen))
    gefunden = {
        art for art, liste in woerter.items()
        if any(re.search(rf"(?<!\w){re.escape(_form(wort))}(?!\w)", alles) for wort in liste)
    }
    return gefunden.pop() if len(gefunden) == 1 else None


def _eines(werte: Iterable):
    da = {w for w in werte if w is not None}
    return da.pop() if len(da) == 1 else None


def _seitenzahl(angabe: str) -> int | None:
    # Nach dem Doppelpunkt stehen Abbildungen, nach dem Strichpunkt die Maße
    text = _EIN_BAND.sub(" ", re.split(r"[:;]", _glatt(angabe))[0])
    if _UNGEFAEHR.search(text):
        return None
    # In eckigen Klammern: ungezählte Blätter neben der Zählung, sonst die ermittelte Zahl selbst
    ohne = _EINGEKLAMMERT.sub(" ", text)
    if not _SEITEN.search(ohne):
        ohne = text.replace("[", "").replace("]", "")
    treffer = _SEITEN.search(ohne)
    # Mehrere Zahlen: Teile, Tafeln oder Bände, die niemand zusammenzählen soll
    if not treffer or len(re.findall(r"\d+", ohne)) != 1:
        return None
    return int(treffer[1]) or None


def seiten(angaben: Iterable[str]) -> int | None:
    return _eines(map(_seitenzahl, angaben))


def _hoehe(angabe: str) -> int | float | None:
    # Beilagen und Gewicht gehören nicht zur Höhe; „20,5“ bleibt ganz
    text = re.split(r"\+|, ", _glatt(angabe))[0].strip(" .;").lower()
    treffer = _HOEHE.fullmatch(text)
    einheit = treffer and (treffer[2] or treffer[3])
    if not einheit:
        return None
    wert = float(treffer[1].replace(",", "."))
    wert = round(wert / 10 if einheit == "mm" else wert, 1)
    if not wert:
        return None
    return int(wert) if wert.is_integer() else wert


def hoehe_cm(angaben: Iterable[str]) -> int | float | None:
    """Die erste Zahl einer Angabe wie „21 x 13 cm“ ist die Höhe."""
    return _eines(map(_hoehe, angaben))
