"""results und changes: Seiten nach Nummer, nur bis zu dem Stand, den die Pipeline freigibt."""
import json

from .dienste import Dienste
from .tabellen import lesen


def seite(dienste: Dienste, sammlung: str, tabelle: str, letzte: str, nach: int,
          hoechstens: int) -> dict:
    bis = dienste.ablage.stand(sammlung)[letzte]
    zeilen = []
    if nach < bis:
        zeilen = lesen.eintraege(dienste.tabellen, sammlung, tabelle, nach, bis, hoechstens + 1)
    eintraege = [
        {"nummer": z["nummer"], "zeitpunkt": z["zeitpunkt"], "art": z["art"],
         "kennung": z["kennung"], "geloescht": z["geloescht"],
         "daten": None if z["geloescht"] else json.loads(z["daten"])}
        for z in zeilen[:hoechstens]
    ]
    return {"eintraege": eintraege,
            "naechste": eintraege[-1]["nummer"] if eintraege else nach,
            "weitere": len(zeilen) > hoechstens}
