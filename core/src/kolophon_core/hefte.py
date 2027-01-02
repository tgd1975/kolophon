"""Hefte ohne ISBN: die ISSN einer Zeitschrift oder Reihe und die Bestellnummer eines Reclam-Hefts.

Geraten wird nie: Eine ISSN braucht die richtige Prüfziffer, eine Bestellnummer „Reclam“ oder
„Universal-Bibliothek“ im Bild, und von zweien zählt keine. Ob auch eine ISBN da ist, fragt der
Aufrufer: Dann zählt nur sie.
"""
import re
from collections.abc import Mapping, Sequence
from typing import NamedTuple

from .isbn import pruefziffer


class Kennzeichen(NamedTuple):
    art: str  # „issn“ oder „reclam“
    nummer: str  # „1234-5679“ oder „4711“


# Die Texterkennung verschluckt Leerzeichen und verwechselt I, l und 1
_I = "[Il1|]"
_ISSN = re.compile(
    rf"{_I}\s?SSN(?:\s?-\s?L)?[^0-9]{{0,10}}?([0-9]{{4}})[-‐-―. ·:]{{0,2}}([0-9]{{3}}[0-9X])(?![0-9])",
    re.IGNORECASE)
_UNIVERSAL = rf"Universal\W{{0,3}}B{_I}b{_I}{{2}}othek"
_RECLAM = re.compile(rf"Rec{_I}am|{_UNIVERSAL}", re.IGNORECASE)
# Bei „99991/92“ und „99991 [2]“ zählt die erste Nummer. Folgt ein Zeichen, das auch eine Ziffer sein
# kann, ist die Nummer nicht ganz gelesen
_BESTELLNUMMER = re.compile(
    rf"(?:Beste{_I}{{2}}|{_UNIVERSAL})\W{{0,3}}Nr\W{{0,3}}([0-9]{{1,6}})(?![0-9Il|OS])", re.IGNORECASE)
# Deutschsprachige Verlage (978-3), Reclam in Stuttgart (15)
_RECLAM_ISBN = "978315"


def _issn(sieben: str, pruef: str | None = None) -> str | None:
    """`1234-567X` aus den sieben Ziffern; None, wenn `pruef` eine andere Prüfziffer nennt."""
    rest = -sum(int(z) * (8 - i) for i, z in enumerate(sieben)) % 11
    richtig = "X" if rest == 10 else str(rest)
    if pruef is not None and pruef.upper() != richtig:
        return None
    return f"{sieben[:4]}-{sieben[4:]}{richtig}"


def issn_gueltig(issn: str) -> bool:
    """`1234-567X` mit richtiger Prüfziffer, genau in dieser Form."""
    t = re.fullmatch(r"([0-9]{4})-([0-9]{3})([0-9X])", issn)
    return bool(t) and _issn(t[1] + t[2], t[3]) == issn


def issn_aus_strichcode(code: str) -> str | None:
    """Der EAN-13 einer Zeitschrift beginnt mit 977; danach die ISSN ohne ihre Prüfziffer.

    Andere Codes, etwa die mit 4, nennen keine ISSN.
    """
    if not re.fullmatch(r"977[0-9]{10}", code) or code[12] != pruefziffer(code[:12]):
        return None
    return _issn(code[3:10])


def kennzeichen_im_text(zeilen: Sequence[str]) -> Kennzeichen | None:
    """Die gelesenen Zeilen eines Bildes. Die Reclam-Nummer geht vor, sie nennt auch das Werk."""
    text = "  ".join(zeilen)
    if _RECLAM.search(text):
        if nummern := {int(n) for n in _BESTELLNUMMER.findall(text)} - {0}:
            return Kennzeichen("reclam", str(nummern.pop())) if len(nummern) == 1 else None
    issns = set(filter(None, (_issn(t[1] + t[2][:3], t[2][3]) for t in _ISSN.finditer(text))))
    return Kennzeichen("issn", issns.pop()) if len(issns) == 1 else None


def reclam_isbn(nummer: str) -> str:
    """Die ISBN eines Reclam-Hefts zu seiner Bestellnummer. Ob es sie gibt, sagt erst ein Katalog."""
    rumpf = _RECLAM_ISBN + nummer.zfill(6)
    return rumpf + pruefziffer(rumpf)


def ist_reclam_heft(angabe: Mapping, nummer: str) -> bool:
    """Nennt der Katalogsatz die Universal-Bibliothek und genau diese Nummer?"""
    reihe = re.sub(r"\W", "", angabe.get("reihe") or "").casefold()
    band = re.search(r"[0-9]+", angabe.get("band") or "")
    return "universalbibliothek" in reihe and band is not None and int(band[0]) == int(nummer)
