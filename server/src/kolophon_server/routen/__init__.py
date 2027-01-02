"""Die Aufrufe des Vertrags."""
from . import aufnahmen, bilder, ereignisse, info, regale, seiten, verkauf

ROUTER = tuple(m.router for m in (info, aufnahmen, bilder, ereignisse, seiten, regale, verkauf))
