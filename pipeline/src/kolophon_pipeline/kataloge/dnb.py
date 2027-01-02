"""Deutsche Nationalbibliothek über SRU, Antworten in MARC21-XML."""
from urllib.parse import urlencode

from .basis import Suche, suchtext
from .marc import MarcSru


class Dnb(MarcSru):
    name = "dnb"

    def url(self, suche: Suche, treffer: int) -> str:
        if suche.isbn:
            abfrage = f"num={suche.isbn}"
        else:
            abfrage = f'tit="{suchtext(suche.titel)}"'
            if suche.autor:
                abfrage += f' and per="{suchtext(suche.autor)}"'
            abfrage += " and mat=books"
            if suche.jahr:
                abfrage += f" and jhr={int(suche.jahr)}"
            elif suche.verlag:
                # Alle Felder: Am Rücken steht oft die Reihe oder Marke, und `vlg=` findet die nicht
                abfrage += f' and woe="{suchtext(suche.verlag)}"'
        werte = {"version": "1.1", "operation": "searchRetrieve", "query": abfrage,
                 "recordSchema": "MARC21-xml", "maximumRecords": treffer}
        return f"https://services.dnb.de/sru/dnb?{urlencode(werte)}"
