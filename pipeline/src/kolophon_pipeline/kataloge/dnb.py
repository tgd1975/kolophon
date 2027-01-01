"""Deutsche Nationalbibliothek über SRU, Antworten in MARC21-XML."""
from urllib.parse import urlencode

from kolophon_core.isbn import isbn13

from .basis import Suche, ausstattung, satz, suchtext, text, weitere_sru, xml

_SRW = "{http://www.loc.gov/zing/srw/}"
_MARC = "{http://www.loc.gov/MARC21/slim}"
# In 653: nur diese Einträge beschreiben die Form des Buchs, andere die Warengruppe oder den Inhalt
_PRODUKTFORM = ("(Produktform)", "(VLB-PF)")


class Dnb:
    name = "dnb"

    def url(self, suche: Suche, treffer: int) -> str:
        if suche.isbn:
            abfrage = f"num={suche.isbn}"
        else:
            abfrage = f'tit="{suchtext(suche.titel)}"'
            if suche.autor:
                abfrage += f' and per="{suchtext(suche.autor)}"'
            abfrage += " and mat=books"
        werte = {"version": "1.1", "operation": "searchRetrieve", "query": abfrage,
                 "recordSchema": "MARC21-xml", "maximumRecords": treffer}
        return f"https://services.dnb.de/sru/dnb?{urlencode(werte)}"

    def lies(self, antwort: str) -> list[dict]:
        wurzel = xml(antwort)
        if wurzel.tag != f"{_SRW}searchRetrieveResponse":
            raise ValueError("keine SRU-Antwort")
        return [self._satz(r) for r in wurzel.iter(f"{_MARC}record")]

    def weitere(self, antwort: str, hoechstens: int) -> bool:
        return weitere_sru(antwort, f"{_MARC}record", hoechstens)

    def _satz(self, marc) -> dict:
        felder: dict[str, list] = {}
        for feld in marc.findall(f"{_MARC}datafield"):
            unter: dict[str, list[str]] = {}
            for teil in feld.findall(f"{_MARC}subfield"):
                unter.setdefault(teil.get("code"), []).append(teil.text or "")
            felder.setdefault(feld.get("tag"), []).append((feld.get("ind2"), unter))
        fest = {f.get("tag"): f.text or "" for f in marc.findall(f"{_MARC}controlfield")}

        def werte(tag, code, ind2=None):
            return [w for i, u in felder.get(tag, []) if ind2 is None or i == ind2 for w in u.get(code, [])]

        def erster(tag, code, ind2=None):
            return next(iter(werte(tag, code, ind2)), None)

        def personen(*rollen):
            return [
                name
                for tag in ("100", "700")
                for _, u in felder.get(tag, [])
                if set(u.get("4", ["aut" if tag == "100" else ""])) & set(rollen)
                for name in u.get("a", [])[:1]
            ]

        ergebnis = satz(
            "dnb", fest.get("001"),
            autoren=personen("aut"), uebersetzer=personen("trl"), illustratoren=personen("ill"),
            titel=erster("245", "a"), originaltitel=erster("240", "a"),
            reihe=erster("490", "a"), band=erster("490", "v"),
            verlag=erster("264", "b", "1") or erster("260", "b"),
            auflage=erster("250", "a"),
            erscheinungsjahr=erster("264", "c", "1") or erster("260", "c"),
            isbns=werte("020", "a"),
            sprache=erster("041", "a") or fest.get("008", "")[35:38],
            originalsprache=erster("041", "h"),
            themen=werte("650", "a"), orte=werte("651", "a"),
        )
        for name, code in (("bandzaehlung", "n"), ("teiltitel", "p"), ("untertitel", "b")):
            if da := [t for w in werte("245", code)[:5] if (t := text(w))]:
                ergebnis[name] = da
        # Ein Satz kann mehrere ISBN nennen, je mit ihrem Einband: Es zählt ein Feld mit unserer ISBN
        # oder ganz ohne Nummer; eine unlesbare oder gestrichene ($z) ist nicht unsere
        einband, isbns = [], set()
        for _, u in felder.get("020", []):
            eigene = {n for w in u.get("a", []) if (n := isbn13(w))}
            isbns |= eigene
            if ergebnis["isbn"] in eigene or not any(u.get(code) for code in ("a", "z", "9")):
                # Vor dem Doppelpunkt der Einband, dahinter der Preis
                einband += [w.split(":")[0] for w in u.get("c", [])] + u.get("q", [])
        # Bei zwei ISBN ist offen, welche Form die Angaben zum ganzen Satz beschreiben
        if len(isbns) > 1:
            return ergebnis | ausstattung(einband=einband)
        einband += [w.partition(")")[2] for w in werte("653", "a") if w.startswith(_PRODUKTFORM)]
        return ergebnis | ausstattung(einband=einband, umfang=werte("300", "a"), masse=werte("300", "c"))
