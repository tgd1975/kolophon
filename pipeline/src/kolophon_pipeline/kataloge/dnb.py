"""Deutsche Nationalbibliothek über SRU, Antworten in MARC21-XML."""
from urllib.parse import urlencode

from .basis import Suche, satz, suchtext, text, xml

_SRW = "{http://www.loc.gov/zing/srw/}"
_MARC = "{http://www.loc.gov/MARC21/slim}"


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
        return ergebnis
