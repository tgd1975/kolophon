"""Die Abfragen des Servers. Er liest nur die Schichten technik und gold_verkauf."""
from . import Tabellen


def verarbeitet(tabellen: Tabellen, sammlung: str) -> set[str]:
    return {z["ereignis"] for z in tabellen.lies(sammlung, "SELECT ereignis FROM {verarbeitet}")}


def verkauf(tabellen: Tabellen, sammlung: str) -> list[dict]:
    return tabellen.lies(sammlung, "SELECT * FROM {verkauf}")


def isbn_listen(tabellen: Tabellen, sammlung: str) -> list[dict]:
    return tabellen.lies(sammlung, "SELECT * FROM {isbn_listen} ORDER BY liste, platz, exemplar")


def besondere(tabellen: Tabellen, sammlung: str) -> list[dict]:
    return tabellen.lies(sammlung, "SELECT * FROM {besondere}")


def kennzahlen(tabellen: Tabellen, sammlung: str) -> list[dict]:
    return tabellen.lies(sammlung, "SELECT * FROM {kennzahlen} ORDER BY kennzahl, gruppe")


def eintraege(tabellen: Tabellen, sammlung: str, tabelle: str, nach: int, bis: int,
              hoechstens: int) -> list[dict]:
    """Aus rueckmeldungen oder aenderungen."""
    assert tabelle in ("rueckmeldungen", "aenderungen")
    return tabellen.lies(
        sammlung,
        "SELECT nummer, zeitpunkt, art, kennung, geloescht, daten FROM {" + tabelle + "} "
        "WHERE nummer > :nach AND nummer <= :bis ORDER BY nummer LIMIT :hoechstens",
        {"nach": nach, "bis": bis, "hoechstens": hoechstens})
