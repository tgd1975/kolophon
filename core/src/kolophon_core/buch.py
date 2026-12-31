"""Was über ein Exemplar bekannt ist, soweit Regeln es brauchen. Unbekanntes bleibt leer."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Buch:
    exemplar: str
    titel: str | None = None
    autoren: tuple[str, ...] = ()
    illustratoren: tuple[str, ...] = ()
    verlag: str | None = None
    sprache: str | None = None  # "de", "fr", "ru" …
    jahr: int | None = None
    isbn: str | None = None
    ohne_isbn: bool = False  # nachgesehen: das Buch hat keine
    gattung: str | None = None  # "belletristik", "sachbuch", "fachbuch"
    merkmale: frozenset[str] = frozenset()  # Namen wie in config/
    themen: tuple[str, ...] = ()
    orte: tuple[str, ...] = ()
    reihe: str | None = None
    band: str | None = None
    reihe_baende: int | None = None  # Bände der Reihe insgesamt, laut Katalog
    katalogtreffer: int | None = None  # None: noch nicht abgefragt
