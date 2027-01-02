"""Bibliothèque nationale de France über SRU, Antworten in Dublin Core."""
import re
from urllib.parse import urlencode

from kolophon_core.isbn import isbn13

from .basis import Suche, ausstattung, satz, suchtext, weitere_sru, xml

_SRW = "{http://www.loc.gov/zing/srw/}"
_DC = "{http://purl.org/dc/elements/1.1/}"
# Nur am Anfang einer Folge von Leerzeichen ansetzen, sonst wächst die Zeit mit ihrem Quadrat
_KLAMMER = re.compile(r"(?<!\s)\s*+\([^()]*\)")
_ZUSATZ = re.compile(r"\(([^()]*)\)")  # hinter einer ISBN etwa der Einband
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
            # Alle Felder: Am Rücken steht oft die Reihe oder Marke statt des Verlags
            if suche.verlag:
                abfrage += f' and bib.anywhere all "{suchtext(suche.verlag)}"'
        werte = {"version": "1.2", "operation": "searchRetrieve", "query": abfrage,
                 "recordSchema": "dublincore", "maximumRecords": treffer}
        return f"https://catalogue.bnf.fr/api/SRU?{urlencode(werte)}"

    def lies(self, antwort: str) -> list[dict]:
        wurzel = xml(antwort)
        if wurzel.tag != f"{_SRW}searchRetrieveResponse":
            raise ValueError("keine SRU-Antwort")
        return [self._satz(d) for d in wurzel.iter(f"{_SRW}recordData")]

    def weitere(self, antwort: str, hoechstens: int) -> bool:
        return weitere_sru(antwort, f"{_SRW}recordData", hoechstens)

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
        ergebnis = satz(
            "bnf", nummer, **personen,
            titel=titel.split(" / ")[0],
            verlag=_KLAMMER.sub("", verlag),
            erscheinungsjahr=next(iter(werte("date")), None),
            isbns=[k.removeprefix("ISBN").strip(" :") for k in kennungen if k.startswith("ISBN")],
            sprache=next(iter(werte("language")), None),
            themen=werte("subject"),
        )
        # Je ISBN-Angabe die Nummer und ihre Zusätze
        angegeben = [(_ZUSATZ.sub("", k.removeprefix("ISBN")).strip(" :"), _ZUSATZ.findall(k))
                     for k in kennungen if k.startswith("ISBN")]
        isbns = {n for nummer, _ in angegeben if (n := isbn13(nummer))}
        # Steht die einzige ISBN nur mit Zusatz da, hat der Satz selbst keine: Sie ist trotzdem seine
        unsere = ergebnis["isbn"] or (min(isbns) if len(isbns) == 1 else None)
        einband = [
            zusatz for nummer, zusaetze in angegeben
            if not any(z.isdigit() for z in nummer) or unsere and isbn13(nummer) == unsere
            for zusatz in zusaetze
        ]
        # Bei zwei ISBN ist offen, welche Form die Angaben zum ganzen Satz beschreiben
        if len(isbns) > 1:
            return ergebnis | ausstattung(einband=einband)
        # Etwa „1 vol. (320 p.) : ill. ; 21 cm“: vorne der Umfang, hinter dem letzten Strichpunkt die Höhe
        formate = werte("format")
        masse = [f.rpartition(";")[2] for f in formate if ";" in f]
        return ergebnis | ausstattung(einband=einband, umfang=formate, masse=masse)
