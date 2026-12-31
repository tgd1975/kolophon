"""Kyrillisch nach Latein: deutsche Form zum Anzeigen, ISO 9 für die Suche."""
import re
import unicodedata

_SELBSTLAUTE = frozenset("аеёиоуыэюяіѣєїѵ")

_DEUTSCH = dict(zip(
    "абвгдежзийклмнопрстуфхцчшщъыьэюяіѣѳѵєїґў",
    ["a", "b", "w", "g", "d", "e", "sch", "s", "i", "i", "k", "l", "m", "n", "o", "p", "r", "s",
     "t", "u", "f", "ch", "z", "tsch", "sch", "schtsch", "", "y", "", "e", "ju", "ja",
     "i", "e", "f", "i", "je", "ji", "g", "u"],
    strict=True,
))
_DEUTSCH["ё"] = "jo"

_ISO9 = dict(zip(
    "абвгдеёжзийклмнопрстуфхцчшщъыьэюяіѣѳѵєїґў",
    ["a", "b", "v", "g", "d", "e", "ë", "ž", "z", "i", "j", "k", "l", "m", "n", "o", "p", "r",
     "s", "t", "u", "f", "h", "c", "č", "š", "ŝ", "ʺ", "y", "ʹ", "è", "û", "â",
     "ì", "ě", "f̀", "ỳ", "ê", "ï", "g̀", "ǔ"],
    strict=True,
))

_KYRILLISCH = re.compile("[\u0400-\u052f]")


def enthaelt_kyrillisch(text: str) -> bool:
    return bool(_KYRILLISCH.search(text))


def umschrift_deutsch(text: str) -> str:
    """Wie im deutschen Sprachraum üblich (Достоевский wird Dostojewski)."""
    return _umschreiben(text, _deutsch)


def umschrift_iso9(text: str) -> str:
    """ISO 9: jedem Buchstaben genau eine Entsprechung."""
    return _umschreiben(text, lambda t, i: _ISO9.get(t[i]))


def _umschreiben(text: str, regel) -> str:
    """`regel` bekommt den kleingeschriebenen Text und eine Stelle. None: Zeichen behalten."""
    text = unicodedata.normalize("NFC", text)
    text = re.sub("(?<=[\u0400-\u052f])\u0301", "", text)  # Betonungszeichen
    klein = "".join(z.lower() if len(z.lower()) == 1 else z for z in text)
    teile = []
    for i, zeichen in enumerate(text):
        latein = regel(klein, i)
        if latein is None:
            teile.append(zeichen)
        elif not zeichen.isupper():
            teile.append(latein)
        else:
            teile.append(latein.upper() if _in_grossschrift(text, i) else
                         latein[:1].upper() + latein[1:])
    return "".join(teile)


def _in_grossschrift(text: str, i: int) -> bool:
    danach = text[i + 1 : i + 2]
    if danach.isalpha():
        return danach.isupper()
    davor = text[i - 1 : i] if i else ""
    return davor.isalpha() and davor.isupper()


def _deutsch(text: str, i: int) -> str | None:
    """Kontextregeln der deutschen Umschrift (Duden)."""
    zeichen = text[i]
    davor = text[i - 1] if i else ""
    danach = text[i + 1 : i + 2]
    am_anfang = not davor.isalpha()
    if zeichen in ("е", "ѣ"):
        return "je" if am_anfang or davor in _SELBSTLAUTE or davor in ("ъ", "ь") else "e"
    if zeichen == "ё" and davor and davor in "жчшщ":
        return "o"
    if zeichen == "й":
        if davor in ("и", "ы") and not danach.isalpha():
            return ""  # -ий wird -i, -ый wird -y
        return "j" if am_anfang and danach in _SELBSTLAUTE else "i"
    if zeichen == "с" and davor in _SELBSTLAUTE and danach in _SELBSTLAUTE:
        return "ss"
    if zeichen == "ь" and danach in ("о", "и"):
        return "j"
    return _DEUTSCH.get(zeichen)
