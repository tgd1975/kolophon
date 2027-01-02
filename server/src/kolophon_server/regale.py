"""Der geltende Regalplan aus den eigenen angenommenen Ereignissen.

Ohne die Pipeline: So ist er sofort sichtbar und auch in einer Sammlung ohne jedes Buch da.
"""
from . import fachlogik
from .dienste import Dienste


def angenommene(dienste: Dienste, sammlung: str) -> list[dict]:
    """Alle Ereignisse, aus denen der Plan folgt."""
    return [e.inhalt for e in dienste.speicher.ereignisse(sammlung, fachlogik.REGAL_ARTEN)]


def antwort(dienste: Dienste, sammlung: str) -> dict:
    return {"regale": fachlogik.regalplan(angenommene(dienste, sammlung))}
