"""Was der Server über die Bücher weiß, je Kasten. Gelesen aus `/v1/changes` und `/v1/results`."""
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from kolophon_core.scans import im_kasten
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
            sprache=gelesen["sprache"], reihe=geltend.get("reihe"), band=geltend.get("band"),
            bestaetigt=bool(e["bestaetigt"] and e["ausgabe"])),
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
        alle = (_buch(e, meldungen.get(kennung, {}), ausgaben) for kennung, e in self.exemplare.items()
                if e["status"] != "abgegeben")  # nicht mehr im Kasten
        # Je Kasten, weil die Seite mehrmals je Sekunde fragt
        self._je_kasten: dict[str, list[Boxbuch]] = {}
        for b in sorted(alle, key=lambda b: regalfolge(b.buch.standort, b.buch.exemplar)):
            self._je_kasten.setdefault(b.buch.standort["kasten"], []).append(b)

    def im_regal(self) -> list[Mapping]:
        """Die Standorte der Bücher, die nicht abgegeben sind."""
        return [b.buch.standort for buecher in self._je_kasten.values() for b in buecher]

    def fotografiert(self, kasten: str, raum: str | None) -> bool:
        """Ob im Kasten ein Buch aus einem Foto steht. Sonst entsteht er allein durch Scans."""
        return any(self.exemplare[b.buch.exemplar]["aufnahme"] for b in self.buecher(kasten, raum))

    def alle(self) -> list[Boxbuch]:
        """Die Bücher aller Kästen."""
        return [b for buecher in self._je_kasten.values() for b in buecher]

    def standorte(self) -> list[Mapping]:
        """Wo Bücher stehen oder zuletzt standen, auch abgegebene."""
        return [e["standort"] for e in self.exemplare.values()]

    def orte(self) -> list[tuple[str, str | None]]:
        """Kasten und Raum je Buch."""
        return [(kasten, b.buch.standort.get("raum"))
                for kasten, buecher in self._je_kasten.items() for b in buecher]

    def buecher(self, kasten: str, raum: str | None) -> list[Boxbuch]:
        genannt = {"kasten": kasten, "raum": raum}
        return [b for b in self._je_kasten.get(kasten, ()) if im_kasten(b.buch.standort, genannt)]

    def gescannte(self, isbn: str, standort: Mapping) -> set[str]:
        """Alle Exemplare dort mit diesem Scan, auch abgegebene: Gezählt wird, was angelegt wurde."""
        return {k for k, e in self.exemplare.items()
                if e["isbn_gescannt"] == isbn and im_kasten(e["standort"], standort)}

    def isbn_der_ausgabe(self, ausgabe: str) -> str | None:
        return (self._ausgaben.get(ausgabe) or {}).get("isbn")
