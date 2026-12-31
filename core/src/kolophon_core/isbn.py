"""ISBN prüfen und auf die 13-stellige Form vereinheitlichen. Geraten wird nie."""
import re

_EINGABE = re.compile(
    r"\s*(?:ISBN(?:-1[03])?\s*:?\s*)?([0-9X][0-9X \-\u2010-\u2015]*?)\s*", re.IGNORECASE
)


def isbn13(text: str | None) -> str | None:
    """13 Ziffern ohne Trennzeichen oder None, wenn `text` keine gültige ISBN ist."""
    treffer = _EINGABE.fullmatch(text) if text else None
    if not treffer:
        return None
    zeichen = re.sub(r"[^0-9X]", "", treffer[1].upper())
    if re.fullmatch(r"[0-9]{9}[0-9X]", zeichen):
        werte = [10 if z == "X" else int(z) for z in zeichen]
        if sum((10 - i) * wert for i, wert in enumerate(werte)) % 11:
            return None
        rumpf = "978" + zeichen[:9]
        return rumpf + _pruefziffer(rumpf)
    # 978 und 979 sind Bücher; 9790 sind Noten (ISMN)
    if re.fullmatch(r"97[89][0-9]{10}", zeichen) and not zeichen.startswith("9790"):
        return zeichen if zeichen[12] == _pruefziffer(zeichen[:12]) else None
    return None


def _pruefziffer(rumpf: str) -> str:
    summe = sum(int(z) * (3 if i % 2 else 1) for i, z in enumerate(rumpf))
    return str(-summe % 10)
