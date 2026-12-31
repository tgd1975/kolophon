"""Exemplare, Standorte, Ausgaben, Vorschläge, Korrekturen und Statuswechsel nach Silber."""
from kolophon_core.isbn import isbn13

from .. import bestand, ids
from ..bestand import Bestand, Exemplar
from ..kontext import Kontext


class Datenfehler(Exception):
    pass


def _exemplar(e: Exemplar) -> dict:
    signiert, widmung = e.menschlich("signiert"), e.menschlich("widmung")
    gelesen = e.gelesen
    return {
        "exemplar": e.kennung, "ausgabe": e.ausgabe, "aufnahme": e.aufnahme, "buchruecken": e.funde,
        "ruecken_sha256": e.ruecken_sha256, "erkennung": e.erkennung,
        "sicherheit": e.ruecken.sicherheit if e.ruecken else None, "bestaetigt": e.bestaetigt,
        "gelesen_autor": gelesen.get("autor"), "gelesen_titel": gelesen.get("titel"),
        "gelesen_verlag": gelesen.get("verlag"), "gelesen_sprache": gelesen.get("sprache"),
        "gelesen_schrift": gelesen.get("schrift"), "isbn_gescannt": e.isbn_gescannt,
        "zustand": e.menschlich("zustand"), "status": e.status,
        "breite_relativ": e.breite_relativ, "hoehe_relativ": e.hoehe_relativ,
        "signiert": signiert, "widmung": widmung,
        "gattung": None,  # buch_einordnen kommt mit Gold Verkauf
        "merkmale": ["widmung"] if e.widmung_gesehen else [],
        "katalogtreffer": e.wahl.treffer,
    }


def standorte(e: Exemplar) -> list[dict]:
    """Der Verlauf aus Aufnahmen, Scans und Änderungen von Hand; Gleiches nacheinander zählt einmal."""
    eintraege = list(e.orte) + [
        (x.zeitpunkt, x.kennung, dict(x.wert)) for x in e.ereignisse if x.feld == "standort"
    ]
    verlauf: list[tuple] = []
    for zeit, _, ort in sorted(eintraege, key=lambda o: (o[0], o[1])):
        werte = {n: ort.get(n) for n in ("raum", "kasten", "boden", "reihe", "position")}
        if verlauf and verlauf[-1][0] == zeit:
            verlauf.pop()
        if not verlauf or verlauf[-1][1] != werte:
            verlauf.append((zeit, werte))
    bis = [zeit for zeit, _ in verlauf[1:]] + [None]
    return [
        {"exemplar": e.kennung, **werte, "gueltig_von": zeit, "gueltig_bis": ende}
        for (zeit, werte), ende in zip(verlauf, bis)
    ]


def _statusverlauf(e: Exemplar) -> list[dict]:
    zeilen = [
        {"exemplar": e.kennung, "status": str(w.status), "zeitpunkt": w.zeitpunkt, "ereignis": w.kennung}
        for w in e.verlauf.wechsel
    ]
    # Zurückgehalten setzt die Pipeline selbst, ohne Ereignis
    if e.status != str(e.verlauf.status) and e.angaben.vorgemerkt_um is not None:
        zeilen.append({"exemplar": e.kennung, "status": e.status,
                       "zeitpunkt": e.angaben.vorgemerkt_um, "ereignis": None})
    return zeilen


def _korrekturen(b: Bestand, e: Exemplar, korrigiert: set[str]) -> list[dict]:
    zeilen = []
    for x in e.ereignisse:
        if x.kennung in korrigiert or x.feld == "ausgabe":
            wert = list(x.wert) if isinstance(x.wert, tuple) else x.wert
            zeilen.append({
                "ereignis": x.kennung, "exemplar": e.kennung, "feld": x.feld,
                "wert": None if wert is None else ids.kanonisch(wert), "geraet": x.geraet,
                "zeitpunkt": x.zeitpunkt,
            })
    return zeilen


def _vorschlaege(e: Exemplar) -> list[dict]:
    w = e.wahl
    return [
        {"exemplar": e.kennung, "ausgabe": z["ausgabe"], "rang": rang, "gewaehlt": rang - 1 == w.gewaehlt,
         "begruendung": w.begruendung if rang - 1 == w.gewaehlt else None,
         "katalogantwort": w.katalogantwort}
        for rang, z in enumerate(w.kandidaten, start=1)
    ]


def pruefen(b: Bestand) -> None:
    """Datenprüfung vor dem Schreiben: kein Exemplar ohne Standort, nur gültige ISBN.

    Pflichtfelder und Typen prüft `tabellen.zeile`. Die Meldung nennt Kennungen, keine Werte.
    """
    for e in b.exemplare.values():
        if not e.orte:
            raise Datenfehler(f"Exemplar {e.kennung} ohne Standort, Aufnahme {e.aufnahme}")
        if e.isbn_gescannt and isbn13(e.isbn_gescannt) != e.isbn_gescannt:
            raise Datenfehler(f"Exemplar {e.kennung} mit ungültiger ISBN, Aufnahme {e.aufnahme}")
    for kennung, ausgabe in b.ausgaben.items():
        if ausgabe["isbn"] and isbn13(ausgabe["isbn"]) != ausgabe["isbn"]:
            raise Datenfehler(f"Ausgabe {kennung} mit ungültiger ISBN")


def lauf(k: Kontext) -> None:
    b = bestand.zusammensetzen(k)
    pruefen(b)
    korrigiert = {x.kennung for x in bestand.app_ereignisse(k) if x.art == "angabe_korrigiert"}
    exemplare = [b.exemplare[n] for n in sorted(b.exemplare)]
    # Ausgaben und Exemplare verschwinden nie
    k.tabellen.abgleichen("ausgaben", b.ausgaben.values(), loeschen=False)
    k.tabellen.abgleichen("vorschlaege", [z for e in exemplare for z in _vorschlaege(e)])
    k.tabellen.abgleichen("korrekturen", [z for e in exemplare for z in _korrekturen(b, e, korrigiert)])
    k.tabellen.abgleichen("standorte", [z for e in exemplare for z in standorte(e)])
    k.tabellen.abgleichen("statusverlauf", [z for e in exemplare for z in _statusverlauf(e)])
    k.tabellen.abgleichen("exemplare", [_exemplar(e) for e in exemplare], loeschen=False)
