"""ISBN-Listen. Gezeigt wird nur, was `verkauf` als frei führt."""
from ..dienste import Dienste
from ..tabellen import lesen
from . import ausstehend, standort


def antwort(dienste: Dienste, sammlung: str) -> dict:
    stand = dienste.ablage.stand(sammlung)["stand"]
    if stand is None:
        return {"stand": None, "listen": []}
    offen = ausstehend.lies(dienste, sammlung)
    eintraege = lesen.isbn_listen(dienste.tabellen, sammlung)
    # Zuletzt: Die Pipeline schreibt `verkauf` zuerst, so gilt auch nach Abbruch die Sperre
    frei = {z["exemplar"] for z in lesen.verkauf(dienste.tabellen, sammlung)
            if z["zurueckgehalten"] is False and not offen.betrifft(z)
            and z["exemplar"] not in offen.isbn_offen}
    listen: dict[tuple, list] = {}
    for z in eintraege:
        if z["exemplar"] not in frei:
            continue
        listen.setdefault((z["liste"], z["weg"]), []).append({
            "isbn": z["isbn"], "exemplar": z["exemplar"], "titel": z["titel"],
            "standort": standort(z), "paket": z["paket"]})
    return {"stand": stand, "listen": [
        {"liste": liste, "weg": weg, "eintraege": eintraege}
        for (liste, weg), eintraege in listen.items()]}
