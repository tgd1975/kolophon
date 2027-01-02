"""Der geltende Regalplan aus den eigenen angenommenen Ereignissen.

Ohne die Pipeline: So ist er sofort sichtbar und auch in einer Sammlung ohne jedes Buch da.
"""
from . import fachlogik
from .dienste import Dienste


def antwort(dienste: Dienste, sammlung: str) -> dict:
    angenommene = dienste.speicher.ereignisse(sammlung, fachlogik.REGAL_ARTEN)
    return fachlogik.regalplan([e.inhalt for e in angenommene])
