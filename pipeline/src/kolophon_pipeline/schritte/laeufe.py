"""Eine Zeile je Lauf, der etwas geändert hat: mit welchem Stand gerechnet wurde (`laeufe`)."""
from .. import ids, programm, zeit
from ..kontext import Kontext
from .nummern import letzte


def lauf(k: Kontext) -> None:
    """Vor `stand`: Bis dahin nennt `stand.json` die Nummern vor diesem Lauf, auch nach einem Abbruch."""
    nummern = letzte(k)
    vorher = k.ablage.stand_lesen(k.sammlung) or dict.fromkeys(nummern, 0)
    if not k.tabellen.geaendert and all(vorher[n] == w for n, w in nummern.items()):
        return
    beginn = k.beginn or k.uhr()
    k.tabellen.anhaengen("laeufe", [{
        "lauf": ids.kennung("lauf", zeit.schreiben(beginn)), "beginn": beginn,
        "programm": programm.stand(), "konfig_sha256": k.konfig.pruefsumme,
        "modell": k.konfig.ki["modell"],
        # Nach dem Löschen einer Datei `stand.json` oder aus einer Sicherung kann sie höher sein
        **{n.replace("letzte_", "vorige_"): min(vorher[n], w) for n, w in nummern.items()}, **nummern}])
