"""Mehrere gedruckte ISBN: Welche steht ausdrücklich für eine andere Ausgabe?

Nur was direkt bei der Nummer steht, in ihrer Zeile oder als Beschriftung unmittelbar davor, und
nichts anderes sagt: Original, E-Book oder Gesamtwerk. „Originalausgabe“ allein genügt nicht, denn
oft ist genau dieses Buch das Original. Im Zweifel bleibt die Nummer, dann fragt das Programm.
"""
import re
from collections.abc import Callable, Sequence

Finde = Callable[[Sequence[str]], set[str]]  # die ISBN in diesen Zeilen, als ISBN-13

# Die Texterkennung liest in Wörtern o als Null und l als Eins: „E-B00k“, „0riginalausgabe“. Nach einem
# Strich ist die Null die letzte Ziffer einer Nummer, an der das nächste Wort klebt
_NULL = re.compile(r"(?<=[^\W\d_])0+(?=[^\W\d_])|(?<![\w\-‐-―])0(?=[^\W\d_]{3})")
_EINS = re.compile(r"(?<=[a-zäöü])1(?=[a-zäöü])")
_ZAHL = re.compile(r"\d(?:[\d\s\-‐-―.:]*[\dXx])?")
_ANDERS = (  # eines davon sagt: eine andere Ausgabe
    r"(?:isbn|nummer|nr)(?:der|des|ofthe)(?:[a-zäöüß]+schen)?original(?:ausgabe|edition|es|s)?",
    r"originalisbn",
    r"eisbn", r"ebook", r"epub", r"pdf", r"mobi",
    r"gesamtwerk(?:es|s)?",  # die Nummer des ganzen Werks; „Gesamtausgabe“ kann das Buch selbst sein
)
_NEBENBEI = (  # das darf außerdem dastehen
    r"isbn", r"nummer", r"nr", r"ausgabe", r"edition", r"version", r"format", r"der", r"des",
    r"euro", r"eur", r"chf",
)
_ANDERS_WORT = re.compile("|".join(_ANDERS))
_NUR_DAS = re.compile(f"(?:{'|'.join(_ANDERS + _NEBENBEI)})*")
_NUMMERNWORT = ("isbn", "nummer", "nr")
_TRENNT = re.compile(r"[;|,/]")  # zwischen zwei Nummern in einer Zeile


def _woerter(text: str) -> str:
    """Nur die Buchstaben, ohne die Zahlen: Die Texterkennung verschluckt oft Leerzeichen."""
    text = _EINS.sub("l", _NULL.sub(lambda t: "o" * len(t[0]), text))
    buchstaben = "".join(z for z in _ZAHL.sub(" ", text).lower() if z.isalpha())
    return re.sub(r"[il]?sbn", "isbn", buchstaben)


def _andere(woerter: str) -> bool:
    return bool(_NUR_DAS.fullmatch(woerter) and _ANDERS_WORT.search(woerter))


def _neutral(woerter: str) -> bool:
    return bool(_NUR_DAS.fullmatch(woerter)) and not _ANDERS_WORT.search(woerter)


def _beschriftung(zeilen: Sequence[str], finde: Finde) -> bool:
    """Gehört die letzte dieser Zeilen zu dem, was unmittelbar folgt, und nennt eine andere Ausgabe?"""
    zeile = zeilen[-1].strip()
    woerter = _woerter(zeile)
    if zeile.startswith("(") or finde([zeile]) or not _andere(woerter):
        return False
    if not (zeile.endswith(":") or any(w in woerter for w in _NUMMERNWORT)):
        return False
    # Zwei Beschriftungen übereinander, etwa aus zwei Spalten: Welche wozu gehört, ist offen
    return not (len(zeilen) > 1 and zeilen[-2].strip().endswith(":") and not finde([zeilen[-2]]))


def isbns_dieser_ausgabe(zeilen: Sequence[str], finde: Finde) -> set[str]:
    """`finde(zeilen)` ohne die ISBN, bei denen steht, dass sie zu einer anderen Ausgabe gehören.

    Bleibt keine übrig oder ist es nur eine, gilt die Regel nicht. Wer dieselbe Nummer irgendwo ohne
    solche Beschriftung nennt, hebt sie auf.
    """
    alle = finde(zeilen)
    if len(alle) < 2:
        return alle
    fremd, eigen = set(), set()
    for n, zeile in enumerate(zeilen):
        stuecke = _TRENNT.split(zeile) if len(finde([zeile])) > 1 else [zeile]
        davor = list(zeilen[:n])
        for stueck in stuecke:
            if len(nummern := finde([stueck])) == 1:
                woerter = _woerter(stueck)
                anders = _andere(woerter) or bool(davor) and _neutral(woerter) and _beschriftung(davor, finde)
                (fremd if anders else eigen).update(nummern)
            else:
                eigen.update(nummern)
            davor.append(stueck)
    return alle - (fremd - eigen) or alle
