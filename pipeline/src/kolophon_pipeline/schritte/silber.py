"""Exemplare, Standorte, Ausgaben, Vorschläge, Korrekturen und Statuswechsel nach Silber."""
from kolophon_core.isbn import isbn13
from kolophon_core.korrekturen import einmalig

from .. import bestand, ids, zeilen
from ..bestand import Bestand
from ..exemplar import Exemplar, standorte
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
        "gattung": e.buch.gattung, "merkmale": sorted(e.buch.merkmale),
        "katalogtreffer": None,  # wird nicht mehr gezählt; die Spalte bleibt für ältere Sicherungen
    }


def _statusverlauf(e: Exemplar) -> list[dict]:
    """Je Zeitpunkt und Status eine Zeile; von mehreren Wechseln gilt der letzte."""
    zeilen = {
        (w.zeitpunkt, str(w.status)): {
            "exemplar": e.kennung, "status": str(w.status), "zeitpunkt": w.zeitpunkt,
            "ereignis": w.kennung}
        for w in e.verlauf.wechsel
    }
    # Zurückgehalten setzt die Pipeline selbst, ohne Ereignis
    if (e.status == "zurueckgehalten" and e.status != str(e.verlauf.status)
            and e.angaben.vorgemerkt_um is not None):
        zeilen.setdefault((e.angaben.vorgemerkt_um, e.status), {
            "exemplar": e.kennung, "status": e.status, "zeitpunkt": e.angaben.vorgemerkt_um,
            "ereignis": None})
    return list(zeilen.values())


def _korrekturen(b: Bestand, e: Exemplar, korrigiert: set[str]) -> list[dict]:
    zeilen = []
    # Je Ereignis und Feld eine Zeile: dieselbe, die auch für den Stand zählt
    for x in einmalig(e.ereignisse, lambda x: (x.kennung, x.feld)):
        scan = x.feld == "isbn_gescannt" and b.ortsscans.get(x.kennung) == e.kennung
        if x.kennung in korrigiert or x.feld == "ausgabe" or scan:
            wert = list(x.wert) if isinstance(x.wert, tuple) else x.wert
            zeilen.append({
                "ereignis": x.kennung, "exemplar": e.kennung, "feld": x.feld,
                "wert": None if wert is None else ids.kanonisch(wert), "geraet": x.geraet,
                "zeitpunkt": x.zeitpunkt,
            })
    return zeilen


def _getroffene_scans(k: Kontext, b: Bestand) -> list[dict]:
    """Eine Zuordnung bleibt, auch wenn sie in diesem Lauf nicht wirkt."""
    return [z for z in k.tabellen.lesen("korrekturen")
            if z["feld"] == "isbn_gescannt" and z["ereignis"] not in b.ortsscans]


def _vorschlaege(e: Exemplar) -> list[dict]:
    w = e.wahl
    return [
        {"exemplar": e.kennung, "ausgabe": z["ausgabe"], "rang": rang, "gewaehlt": rang - 1 == w.gewaehlt,
         "begruendung": w.begruendung if rang - 1 == w.gewaehlt else None,
         "katalogantwort": antwort}
        for rang, (z, antwort) in enumerate(zip(w.kandidaten, w.katalogantworten, strict=True), start=1)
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
    b = bestand.holen(k)
    pruefen(b)
    korrigiert = {x.kennung for x in bestand.app_ereignisse(k) if x.art == "angabe_korrigiert"}
    exemplare = [b.exemplare[n] for n in sorted(b.exemplare)]
    # Zuerst: Sie führt. Bricht der Lauf danach ab, folgen ihr die anderen beim nächsten
    k.tabellen.abgleichen(
        "sichtungen", [zeilen.schreibbar(z) for z in b.umstellung.zeilen.values()], loeschen=False)
    # Ausgaben und Exemplare verschwinden nie
    k.tabellen.abgleichen("ausgaben", b.ausgaben.values(), loeschen=False)
    k.tabellen.abgleichen("vorschlaege", [z for e in exemplare for z in _vorschlaege(e)])
    k.tabellen.abgleichen("korrekturen", _getroffene_scans(k, b) + [
        z for e in exemplare for z in _korrekturen(b, e, korrigiert)])
    k.tabellen.abgleichen("standorte", [z for e in exemplare for z in standorte(e)])
    k.tabellen.abgleichen("statusverlauf", [z for e in exemplare for z in _statusverlauf(e)])
    k.tabellen.abgleichen("exemplare", [_exemplar(e) for e in exemplare], loeschen=False)
