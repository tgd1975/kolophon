"""Die Abfragen des Servers. Er liest nur die Schichten technik und gold_verkauf."""
from . import Tabellen


def verarbeitet(tabellen: Tabellen, sammlung: str) -> set[str]:
    return {z["ereignis"] for z in tabellen.lies(sammlung, "SELECT ereignis FROM {verarbeitet}")}


def verkauf(tabellen: Tabellen, sammlung: str) -> list[dict]:
    return tabellen.lies(sammlung, "SELECT * FROM {verkauf}")


def verkauf_bilder(tabellen: Tabellen, sammlung: str, exemplar: str) -> list[str]:
    zeilen = tabellen.lies(sammlung, "SELECT bilder FROM {verkauf} WHERE exemplar = :exemplar",
                           {"exemplar": exemplar})
    return [bild for z in zeilen for bild in z["bilder"]]


def isbn_listen(tabellen: Tabellen, sammlung: str) -> list[dict]:
    return tabellen.lies(sammlung, "SELECT * FROM {isbn_listen} ORDER BY liste, platz, exemplar")


def besondere(tabellen: Tabellen, sammlung: str) -> list[dict]:
    return tabellen.lies(sammlung, "SELECT * FROM {besondere}")


def besondere_zu(tabellen: Tabellen, sammlung: str, exemplar: str) -> list[dict]:
    return tabellen.lies(sammlung, "SELECT * FROM {besondere} WHERE exemplar = :exemplar",
                         {"exemplar": exemplar})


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
