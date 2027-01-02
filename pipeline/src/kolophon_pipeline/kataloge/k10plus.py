"""K10plus, der Verbundkatalog von GBV und SWB, über SRU, Antworten in MARC21-XML."""
from urllib.parse import urlencode

from .basis import Suche, suchtext
from .marc import MarcSru

# Nur Druckausgaben (erste Stelle „A“), also weder elektronische Fassungen noch Mikroformen oder
# Tonträger; darunter keine Zeitschriften („Ab“) und keine Aufsätze („As“)
_NUR_BUECHER = ' and pica.bbg="A*" not pica.bbg="Ab*" not pica.bbg="As*"'


class K10plus(MarcSru):
    name = "k10plus"

    def url(self, suche: Suche, treffer: int) -> str:
        if suche.isbn:
            abfrage = f"pica.isb={suche.isbn}"
        else:
            abfrage = f'pica.tit="{suchtext(suche.titel)}"'
            if suche.autor:
                abfrage += f' and pica.per="{suchtext(suche.autor)}"'
            if suche.jahr:
                abfrage += f" and pica.jah={int(suche.jahr)}"
            elif suche.verlag:
                # Alle Felder, wie bei der DNB: auch Reihe und Marke
                abfrage += f' and pica.all="{suchtext(suche.verlag)}"'
        werte = {"version": "1.1", "operation": "searchRetrieve", "query": abfrage + _NUR_BUECHER,
                 "recordSchema": "marcxml", "maximumRecords": treffer}
        return f"https://sru.k10plus.de/opac-de-627?{urlencode(werte)}"
