"""Welches Umstellen die App an einem Buch zeigt (contracts/, „Umgestellt oder doppelt“, Regel 13)."""
from collections.abc import Iterable
from datetime import datetime

from .plaetze import Platz, gleiches_fach
from .sichtungen import Urteil, Zeile


def hinweis(
    zeilen: Iterable[Zeile], exemplar: str, platz: Platz, bestaetigt: Iterable[datetime]
) -> Zeile | None:
    """Das jüngste unbestätigte Umstellen mit `unklar`, sonst das jüngste.

    `zeilen`: die Tabelle `sichtungen`. `platz`: wo das Buch jetzt steht. `bestaetigt`: wann beim
    Server ein `standort_geaendert` oder `freigegeben` für das Buch ankam.
    """
    wege: list[Zeile] = []
    for z in sorted(zeilen, key=lambda z: (z.zeitpunkt, z.sichtung)):
        # Nach dem Trennen gehört die Zeile dem neuen Exemplar: dann für keine Hälfte
        if not (z.umstellung and z.exemplar == z.umgestelltes_exemplar == exemplar):
            continue
        # Zurück, woher es kam: Dieses und alles seither hebt sich auf
        zurueck = next((i for i, w in enumerate(wege) if gleiches_fach(w.von, z.nach)), None)
        if zurueck is None:
            wege.append(z)
        else:
            del wege[zurueck:]
    zuletzt = max(bestaetigt, default=None)
    offen = [
        z for z in wege
        if not gleiches_fach(z.von, platz)
        and (zuletzt is None or z.zugeordnet_um is not None and zuletzt <= z.zugeordnet_um)]
    unklar = [z for z in offen if z.vergleich == Urteil.UNKLAR]
    return (unklar or offen or [None])[-1]
