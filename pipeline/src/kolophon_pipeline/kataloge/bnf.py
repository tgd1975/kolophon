"""Bibliothèque nationale de France über SRU, Antworten in Dublin Core."""
import re
from urllib.parse import urlencode

from .basis import Suche, satz, suchtext, xml

_SRW = "{http://www.loc.gov/zing/srw/}"
_DC = "{http://purl.org/dc/elements/1.1/}"
# Nur am Anfang einer Folge von Leerzeichen ansetzen, sonst wächst die Zeit mit ihrem Quadrat
_KLAMMER = re.compile(r"(?<!\s)\s*+\([^()]*\)")
_ROLLEN = {"auteur du texte": "autoren", "traducteur": "uebersetzer", "illustrateur": "illustratoren"}


class Bnf:
    name = "bnf"

    def url(self, suche: Suche, treffer: int) -> str:
        if suche.isbn:
            abfrage = f'bib.isbn all "{suche.isbn}"'
        else:
            abfrage = f'bib.title all "{suchtext(suche.titel)}"'
            if suche.autor:
                abfrage += f' and bib.author all "{suchtext(suche.autor)}"'
        werte = {"version": "1.2", "operation": "searchRetrieve", "query": abfrage,
                 "recordSchema": "dublincore", "maximumRecords": treffer}
        return f"https://catalogue.bnf.fr/api/SRU?{urlencode(werte)}"

    def lies(self, antwort: str) -> list[dict]:
        wurzel = xml(antwort)
        if wurzel.tag != f"{_SRW}searchRetrieveResponse":
            raise ValueError("keine SRU-Antwort")
        return [self._satz(d) for d in wurzel.iter(f"{_SRW}recordData")]

    def _satz(self, daten) -> dict:
        def werte(name):
            return [e.text.strip() for e in daten.iter(f"{_DC}{name}") if e.text and e.text.strip()]

        personen: dict[str, list[str]] = {name: [] for name in _ROLLEN.values()}
        for eintrag in werte("creator") + werte("contributor"):
            name, _, rolle = eintrag.partition(". ")
            # „Nachname, Vorname (1900-1980). Rolle“; ohne Rolle gilt es als Autor
            if "(" in eintrag:
                name, _, rolle = eintrag.rpartition(")")
                name = _KLAMMER.sub("", name + ")")
            ziel = _ROLLEN.get(rolle.strip(" .").lower(), "autoren" if not rolle.strip(" .") else None)
            if ziel:
                personen[ziel].append(name)
        kennungen = werte("identifier")
        nummer = next((k.partition("ark:/")[2] for k in kennungen if "ark:/" in k), None)
        titel = next(iter(werte("title")), "")
        verlag = next(iter(werte("publisher")), "")
        return satz(
            "bnf", nummer, **personen,
            titel=titel.split(" / ")[0],
            verlag=_KLAMMER.sub("", verlag),
            erscheinungsjahr=next(iter(werte("date")), None),
            isbns=[k.removeprefix("ISBN").strip(" :") for k in kennungen if k.startswith("ISBN")],
            sprache=next(iter(werte("language")), None),
            themen=werte("subject"),
        )
