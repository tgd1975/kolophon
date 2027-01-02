"""Eine Zeile je Lauf, der etwas geändert hat: mit welchem Stand gerechnet wurde (`laeufe`)."""
from .. import ids, zeit
from ..kontext import Kontext
from .nummern import letzte


def lauf(k: Kontext) -> None:
    """Vor `stand`: Bis dahin nennt `stand.json` die Nummern vor diesem Lauf, auch nach einem Abbruch."""
    nummern = letzte(k)
    stand = k.ablage.stand_lesen(k.sammlung) or dict.fromkeys(nummern, 0)
    # Bricht ein Lauf zwischen hier und `stand` ab, steht seine Zeile schon da: Keine Nummer zählt doppelt
    bisher = k.tabellen.lesen("laeufe")
    vorher = {n: max([stand[n], *(z[n] for z in bisher)]) for n in nummern}
    if not k.tabellen.geaendert and all(vorher[n] == w for n, w in nummern.items()):
        return
    beginn = k.beginn or k.uhr()
    k.tabellen.anhaengen("laeufe", [{
        "lauf": ids.kennung("lauf", zeit.schreiben(beginn)), "beginn": beginn,
        "programm": k.programm, "konfig_sha256": k.konfig.pruefsumme,
        "modell": k.konfig.ki["modell"],
        # Aus einer älteren Sicherung der Tabellen kann `stand.json` weiter sein
        **{n.replace("letzte_", "vorige_"): min(vorher[n], w) for n, w in nummern.items()}, **nummern}])
