"""Einträge für den Abgleich: Ausgaben und Exemplare."""
from .. import bestand
from ..bestand import Bestand
from ..exemplar import Exemplar, standorte
from ..kontext import Kontext
from . import angaben, nummern

_AUSGABE_TEXTE = ("titel", "originaltitel", "reihe", "band", "verlag", "auflage",
                  "originalschreibweise", "umschrift", "katalognummer")


def _ausgabe(zeile: dict) -> dict:
    daten = {n: angaben.text(zeile[n]) for n in _AUSGABE_TEXTE}
    daten |= {n: angaben.texte(zeile[n]) for n in ("autoren", "uebersetzer", "illustratoren")}
    daten |= {n: angaben.sprache(zeile[n]) for n in ("sprache", "originalsprache")}
    daten |= {n: zeile[n] for n in ("ausgabe", "erscheinungsjahr", "druckjahr", "isbn", "quelle")}
    return daten


def _exemplar(e: Exemplar) -> dict:
    status = e.status
    # Ein Paket wirkt erst nach der Prüfung auf besondere Bücher; die Bibliothek verkauft nichts
    verkauf = e.bewertung is not None and e.bewertung.freigabe.darf
    return {
        "exemplar": e.kennung, "ausgabe": e.ausgabe, "aufnahme": e.aufnahme,
        "standort": angaben.standort(standorte(e)[-1]), "status": status, "erkennung": e.erkennung,
        "bestaetigt": e.bestaetigt,
        "gelesen": {
            "autor": angaben.text(e.gelesen.get("autor")),
            "titel": angaben.text(e.gelesen.get("titel")),
            "verlag": angaben.text(e.gelesen.get("verlag")),
            "sprache": angaben.sprache(e.gelesen.get("sprache")),
        },
        "zustand": angaben.text(e.menschlich("zustand")), "signiert": e.menschlich("signiert"),
        "widmung": angaben.text(e.menschlich("widmung"), 2000),
        "isbn_gescannt": e.isbn_gescannt, "vorgemerkt": e.vorgemerkt,
        "entscheidung": e.entscheidung,
        "paket": e.menschlich("paket") if verkauf else None,
        "angenommen": e.menschlich("angenommen"), "ruecken_bild": e.ruecken_sha256,
    }


def lauf(k: Kontext) -> None:
    b: Bestand = bestand.holen(k)
    wann = {}
    for e in b.exemplare.values():
        if e.ausgabe in b.ausgaben:
            wann[e.ausgabe] = max(filter(None, (wann.get(e.ausgabe), e.zeit)))
    # Einmal Gemeldetes bleibt, auch wenn gerade kein Exemplar darauf zeigt
    for z in k.tabellen.lesen("aenderungen"):
        if z["art"] == "ausgabe":
            wann.setdefault(z["kennung"], z["zeitpunkt"])
    soll = [("ausgabe", n, wann[n], _ausgabe(b.ausgaben[n])) for n in sorted(wann) if n in b.ausgaben]
    soll += [("exemplar", n, e.zeit, _exemplar(e)) for n, e in sorted(b.exemplare.items())]
    nummern.fortschreiben(k, "aenderungen", soll)
