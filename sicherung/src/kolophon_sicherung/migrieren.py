"""Die Datenbank des Servers migrieren, vorher sichern (docs/architektur.md)."""
import contextlib
from collections.abc import Callable
from pathlib import Path

from kolophon_pipeline.ablage import OrdnerAblage

from . import orte as wo
from . import gpg, sichern
from .fehler import Abgelehnt


def migrieren(orte: wo.Orte, tabellen, datenbank, ziel: Path | None, passwort: Callable[[], str],
              melde=lambda text: None) -> list[str]:
    """Sind Daten da, entsteht zuerst je Sammlung eine geprüfte Sicherung in `ziel`."""
    if not datenbank.ausstehende():
        return []
    geheim = None
    if datenbank.hat_daten():  # Ziel und Passwort vor den Sperren: Sonst hielte die Frage alles auf
        if ziel is None:
            raise Abgelehnt("Es sind Daten da: mit --ziel <Ordner> wird vor der Migration gesichert.")
        ziel = Path(ziel).resolve()
        sichern.pruefe_ziel(ziel)
        geheim = passwort()
        gpg.pruefe_neues_passwort(geheim)
    ablage = OrdnerAblage(orte.bilder)
    with contextlib.ExitStack() as sperren:
        gesperrt = datenbank.sammlungen()
        for sammlung in gesperrt:
            sperren.enter_context(ablage.lauf_sperre(sammlung))
        with datenbank.gesperrt() as stand:
            if set(stand.sammlungen()) - set(gesperrt):  # für sie läuft die Pipeline vielleicht
                raise Abgelehnt("Gerade ist eine Sammlung dazugekommen: den Befehl noch einmal "
                                "aufrufen.")
            if stand.hat_daten():
                if geheim is None:
                    raise Abgelehnt("Gerade sind Daten dazugekommen: den Befehl noch einmal aufrufen.")
                for sammlung in stand.sammlungen():
                    melde(f"Sichere vorher die Sammlung {sammlung} ...")
                    teil = sichern.schreibe(sammlung, orte, tabellen, stand, ziel, geheim, melde)
                    melde(f"Gesichert: {sichern.vollende(teil, geheim, melde)}")
            return stand.migriere()
