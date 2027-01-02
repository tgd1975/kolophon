"""FantLab, russischer Katalog: Die Suche nimmt Titel, Autor und ISBN in einem Feld und liest Kyrillisch."""
import json
import re
import unicodedata
from urllib.parse import urlencode

from .basis import Suche, ausstattung, satz, suchtext

# „[autor=1]Name[/autor]“ und einzelne HTML-Tags; kyrillischer Text in eckigen Klammern bleibt
_TAG = re.compile(r"\[/?[a-z]+(?:=[^\[\]]*)?\]|<[^<>]*>")
_KEIN_WORT = re.compile(r"[\W_]+")  # manche Zeichen sind in der Suche Befehle
# Der ganze Wert sagt nur, dass nichts angegeben ist: „не указан“ oder „[… не указано]“
_UNBEKANNT = re.compile(r"не указан\w*|\[[^\[\]]*\bне указан\w*\]", re.IGNORECASE)
_AKZENTE = re.compile("[\u0300-\u036f]")  # was nach dem Zusammensetzen übrig ist, etwa Betonungsstriche
# Steht hinter dem Namen der Reihe: „(в переплёте)“ ist gebunden, „(в обложке)“ broschiert
_EINBAND = re.compile(r"\((?:в переплёте|в переплете|в обложке)\)", re.IGNORECASE)
_TRENNER = re.compile(r"[,;]")
_HOECHSTENS_AUSGABEN = 500  # eine Seite der Suche hat 25


def _ohne_tags(wert: object) -> str:
    """Leer auch, wenn dort nur steht, dass nichts angegeben ist."""
    klar = _TAG.sub("", wert).strip() if isinstance(wert, str) else ""
    return "" if _UNBEKANNT.fullmatch(klar) else klar


class FantLab:
    name = "fantlab"

    def url(self, suche: Suche, treffer: int) -> str:
        """Wie viele Treffer kommen, lässt sich nicht vorgeben."""
        # Der Verlag geht als weiteres Wort mit; ein Jahr findet die Suche dort nicht
        worte = unicodedata.normalize(
            "NFC", f"{suchtext(suche.titel)} {suchtext(suche.autor)} {suchtext(suche.verlag)}")
        frage = suche.isbn or _KEIN_WORT.sub(" ", _AKZENTE.sub("", worte)).strip()
        return f"https://api.fantlab.ru/search-editions?{urlencode({'q': frage})}"

    def lies(self, antwort: str) -> list[dict]:
        try:
            saetze = [self._satz(a) for a in json.loads(antwort)["matches"][:_HOECHSTENS_AUSGABEN]]
        except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
            raise ValueError("keine Antwort von FantLab") from None
        # Hörbücher haben keine ISBN: Sie sollen Büchern nicht den Platz nehmen
        return sorted(saetze, key=lambda s: s["isbn"] is None)

    def weitere(self, antwort: str, hoechstens: int) -> bool:
        try:
            daten = json.loads(antwort)
            genommen = min(len(daten["matches"]), hoechstens)
            return max(int(daten.get("total_found") or 0), len(daten["matches"])) > genommen
        except (ValueError, KeyError, TypeError, AttributeError, RecursionError, OverflowError):
            return False

    def _satz(self, ausgabe: dict) -> dict:
        reihe = _ohne_tags(ausgabe.get("series"))
        ergebnis = satz(
            "fantlab", ausgabe.get("edition_id"),
            titel=_ohne_tags(ausgabe.get("name")),
            autoren=_TRENNER.split(_ohne_tags(ausgabe.get("autors"))),
            verlag=_ohne_tags(ausgabe.get("publisher")),
            erscheinungsjahr=ausgabe.get("year"),
            isbns=[i.strip() for i in _TRENNER.split(_ohne_tags(ausgabe.get("isbn")))],
            reihe=_EINBAND.sub("", reihe),
        )
        return ergebnis | ausstattung(einband=_EINBAND.findall(reihe))
