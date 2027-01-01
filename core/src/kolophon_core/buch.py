"""Was über ein Exemplar bekannt ist, soweit Regeln es brauchen. Unbekanntes bleibt leer."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Buch:
    exemplar: str
    titel: str | None = None
    autoren: tuple[str, ...] = ()
    sprache: str | None = None  # "de", "fr", "ru" …
    jahr: int | None = None
    isbn: str | None = None
    ohne_isbn: bool = False  # nachgesehen: das Buch hat keine
    gattung: str | None = None  # `verkaufsregeln.GATTUNGEN`
    merkmale: frozenset[str] = frozenset()  # Namen wie in config/
    reihe: str | None = None
    band: str | None = None
