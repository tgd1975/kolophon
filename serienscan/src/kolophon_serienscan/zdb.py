"""Zeitschriftendatenbank (ZDB) über SRU, Antworten in MARC21-XML: der Name der Reihe zu einer ISSN.

Die Pipeline braucht diesen Anschluss nicht, darum liegt er hier. Ohne Anmeldung
(dnb.de, „SRU-Schnittstelle“), die ZDB-Daten stehen zum allergrößten Teil unter CC0 1.0
(dnb.de/zdb); nachgesehen am 1. Jänner 2027.
"""
from urllib.parse import urlencode

from kolophon_pipeline.kataloge.basis import suchtext, text, xml

_SRW = "{http://www.loc.gov/zing/srw/}"
_MARC = "{http://www.loc.gov/MARC21/slim}"
_GEDRUCKT = "nc"  # RDA-Datenträgertyp „Band“; daneben gibt es Online-Ausgaben und Mikrofilme


def _werte(satz, tag: str, code: str) -> list[str]:
    return [teil.text or "" for feld in satz.findall(f"{_MARC}datafield") if feld.get("tag") == tag
            for teil in feld.findall(f"{_MARC}subfield") if teil.get("code") == code]


class Zdb:
    name = "zdb"

    def url(self, issn: str, treffer: int) -> str:
        werte = {"version": "1.1", "operation": "searchRetrieve", "query": f"iss={suchtext(issn)}",
                 "recordSchema": "MARC21-xml", "maximumRecords": treffer}
        return f"https://services.dnb.de/sru/zdb?{urlencode(werte)}"

    def lies(self, antwort: str, issn: str) -> str | None:
        """Titel des gedruckten Satzes mit genau dieser ISSN. Wirft ValueError bei Unbrauchbarem."""
        wurzel = xml(antwort)
        if wurzel.tag != f"{_SRW}searchRetrieveResponse":
            raise ValueError("keine SRU-Antwort")
        eigene = [s for s in wurzel.iter(f"{_MARC}record") if issn in _werte(s, "022", "a")]
        eigene.sort(key=lambda s: _GEDRUCKT not in _werte(s, "338", "b"))
        for satz in eigene:
            # Haupttitel, Teil und Zusatz; ein Jahrbuch heißt oft erst mit dem Zusatz
            teile = [t for code in "apb" for wert in _werte(satz, "245", code)[:1] if (t := text(wert))]
            if teile:
                return " – ".join(teile)[:500]
        return None
