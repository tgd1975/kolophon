"""Die Aufrufe des Vertrags."""
from . import aufnahmen, bilder, ereignisse, info, seiten, verkauf

ROUTER = tuple(m.router for m in (info, aufnahmen, bilder, ereignisse, seiten, verkauf))
