"""Was der Server über die Bücher weiß, je Kasten. Gelesen aus `/v1/changes` und `/v1/results`."""
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from kolophon_core.serienscan import Kastenbuch, regalfolge


@dataclass(frozen=True)
class Boxbuch:
    """Ein Buch des Kastens: was die Zuordnung braucht und was die Seite zeigt."""

    buch: Kastenbuch
    titel: str | None = None
    autor: str | None = None
    bild: str | None = None  # Rückenbild
    vorschlaege: tuple[Mapping, ...] = ()  # mögliche Ausgaben
    gewaehlt: str | None = None  # am Schluss gewählte Ausgabe
    neu: bool = False  # als „neues Buch“ gescannt, der Server kennt es noch nicht


def _stand(eintraege: Iterable[Mapping]) -> dict[tuple[str, str], Mapping]:
    """Ein späterer Eintrag ersetzt den früheren, ein gelöschter entfernt ihn."""
    stand = {}
    for e in eintraege:
        if e["geloescht"]:
            stand.pop((e["art"], e["kennung"]), None)
        else:
            stand[(e["art"], e["kennung"])] = e["daten"]
    return stand


def _buch(e: Mapping, meldung: Mapping, ausgaben: Mapping[str, Mapping]) -> Boxbuch:
    gelesen = e["gelesen"]
    titel = meldung.get("titel") or gelesen["titel"]
    autor = meldung.get("autor") or gelesen["autor"]
    geltend = ausgaben.get(e["ausgabe"]) or meldung.get("ausgabe") or {}
    vorschlaege = tuple(meldung.get("vorschlaege") or ())
    return Boxbuch(
        Kastenbuch(
            e["exemplar"], e["standort"], isbn=geltend.get("isbn"), gescannt=e["isbn_gescannt"],
            ausgaben=frozenset(v["isbn"] for v in vorschlaege if v["isbn"]),
            titel=titel, autoren=tuple(a.strip() for a in (autor or "").split(";") if a.strip()),
            sprache=gelesen["sprache"], reihe=geltend.get("reihe"), band=geltend.get("band")),
        titel=titel or geltend.get("titel"), autor=autor,
        bild=e["ruecken_bild"] or meldung.get("ruecken_bild"), vorschlaege=vorschlaege)


class Bestand:
    def __init__(self, aenderungen: Iterable[Mapping], rueckmeldungen: Iterable[Mapping]):
        stand = _stand(aenderungen)
        ausgaben = {k: d for (art, k), d in stand.items() if art == "ausgabe"}
        meldungen = {k: d for (art, k), d in _stand(rueckmeldungen).items() if art == "buch"}
        self.exemplare = {k: d for (art, k), d in stand.items() if art == "exemplar"}
        self._ausgaben = dict(ausgaben)
        for m in meldungen.values():
            for a in (*(m.get("vorschlaege") or ()), m.get("ausgabe")):
                if a:
                    self._ausgaben.setdefault(a["ausgabe"], a)
        je_kasten: dict[tuple[str, str | None], list[Boxbuch]] = {}
        for kennung, e in self.exemplare.items():
            if e["status"] == "abgegeben":  # nicht mehr im Kasten
                continue
            ort = e["standort"]
            je_kasten.setdefault((ort["kasten"], ort.get("raum")), []).append(
                _buch(e, meldungen.get(kennung, {}), ausgaben))
        self._je_kasten = {
            k: tuple(sorted(v, key=lambda b: regalfolge(b.buch.standort, b.buch.exemplar)))
            for k, v in je_kasten.items()}

    def kaesten(self) -> list[tuple[str, str | None]]:
        return sorted(self._je_kasten, key=lambda k: (regalfolge({"boden": k[0]}, ""), k[1] or ""))

    def buecher(self, kasten: str, raum: str | None) -> tuple[Boxbuch, ...]:
        return self._je_kasten.get((kasten, raum), ())

    def isbn_der_ausgabe(self, ausgabe: str) -> str | None:
        return (self._ausgaben.get(ausgabe) or {}).get("isbn")
