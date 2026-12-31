"""Aufnahme anlegen, Bilder ablegen, abschließen. Jeder Schritt lässt sich wiederholen."""
import hashlib

from . import zeit
from .anmeldung import Zugang, geraet_passt
from .bild import Bildfehler, pruefe_bild
from .dienste import Dienste
from .fehler import Fehler
from .speicher import Aufnahme, Bild


def _zeitpunkt(text: str, feld: str):
    try:
        return zeit.lies(text)
    except ValueError:
        raise Fehler("anfrage_ungueltig", feld=feld) from None


def _nicht_in_der_zukunft(dienste: Dienste, zeitpunkt) -> None:
    if zeit.in_der_zukunft(zeitpunkt, dienste.uhr()):
        raise Fehler("zeit_falsch")


def _ohne_leeres(wert):
    """Fehlendes und null sind dasselbe, sonst gälte dieselbe Anfrage als anderer Inhalt."""
    if isinstance(wert, dict):
        return {name: _ohne_leeres(w) for name, w in wert.items() if w is not None}
    if isinstance(wert, list):
        return [_ohne_leeres(w) for w in wert]
    return wert


def finde(dienste: Dienste, wer: Zugang, aufnahme: str) -> Aufnahme:
    gefunden = dienste.speicher.aufnahme(wer.sammlung.kennung, aufnahme)
    if gefunden is None:
        raise Fehler("nicht_gefunden")
    return gefunden


def stand(dienste: Dienste, wer: Zugang, aufnahme: Aufnahme) -> dict:
    bilder = dienste.speicher.bilder(wer.sammlung.kennung, aufnahme.aufnahme)
    return {
        "aufnahme": aufnahme.aufnahme,
        "art": aufnahme.inhalt["art"],
        "stand": "abgeschlossen" if aufnahme.fertig else "offen",
        "bilder": [b.bild for b in bilder],
    }


def anlegen(dienste: Dienste, wer: Zugang, koerper: dict) -> tuple[int, dict]:
    begonnen = _zeitpunkt(koerper["begonnen"], "begonnen")
    if koerper["sammlung"] != wer.sammlung.kennung:
        raise Fehler("nicht_gefunden")
    if not geraet_passt(dienste.speicher, wer, koerper["geraet"]):
        raise Fehler("geraet_falsch")
    inhalt = _ohne_leeres(koerper)
    nummer = koerper["aufnahme"]
    vorhanden = dienste.speicher.aufnahme(wer.sammlung.kennung, nummer)
    status = 200
    if vorhanden is None:
        _nicht_in_der_zukunft(dienste, begonnen)
        vorhanden = dienste.speicher.aufnahme_anlegen(wer.sammlung.kennung, nummer, inhalt)
        status = 201
    if vorhanden.inhalt != inhalt:
        raise Fehler("konflikt")
    return status, stand(dienste, wer, vorhanden)


def speichere_bild(dienste: Dienste, wer: Zugang, aufnahme: str, bild: str, summe: str,
                   daten: bytes) -> int:
    sammlung = wer.sammlung.kennung
    offen = finde(dienste, wer, aufnahme)
    if hashlib.sha256(daten).hexdigest() != summe:
        raise Fehler("pruefsumme_falsch")
    vorhanden = dienste.speicher.bild(sammlung, bild)
    if vorhanden is not None:
        if (vorhanden.aufnahme, vorhanden.sha256) != (aufnahme, summe):
            raise Fehler("konflikt")
        dienste.ablage.schreibe_bild(sammlung, summe, vorhanden.endung, daten)
        return 200
    if offen.abschluss is not None:
        raise Fehler("konflikt")
    if len(dienste.speicher.bilder(sammlung, aufnahme)) >= dienste.grenzen.bilder_je_aufnahme:
        raise Fehler("zu_gross")
    try:
        art = pruefe_bild(daten, dienste.grenzen.bild_pixel)
    except Bildfehler as fehler:
        raise Fehler(fehler.code) from None
    # Erst die Datei: Ein Eintrag ohne Datei wäre ein Bild, das es nicht gibt
    dienste.ablage.schreibe_bild(sammlung, summe, art.endung, daten)
    neu = Bild(bild, aufnahme, summe, art.endung)
    if dienste.speicher.bild_anlegen(sammlung, neu) != neu:
        raise Fehler("konflikt")
    return 201


def abschliessen(dienste: Dienste, wer: Zugang, aufnahme: str, koerper: dict) -> dict:
    sammlung = wer.sammlung.kennung
    offen = finde(dienste, wer, aufnahme)
    koerper = _ohne_leeres(koerper)
    zeitpunkte = [_zeitpunkt(koerper["abgeschlossen"], "abgeschlossen")]
    liste = koerper["bilder"]
    for b in liste:
        if b.get("naechster_boden") is False:
            del b["naechster_boden"]  # die Vorgabe: Weglassen ist dasselbe
    zeitpunkte += [_zeitpunkt(b["aufgenommen"], "aufgenommen") for b in liste]
    nummern = [b["bild"] for b in liste]
    if koerper["anzahl"] != len(liste):
        raise Fehler("anfrage_ungueltig", feld="anzahl")
    if len(set(nummern)) != len(nummern):
        raise Fehler("anfrage_ungueltig", feld="bilder")
    if len(liste) > dienste.grenzen.bilder_je_aufnahme:
        raise Fehler("zu_gross")
    if offen.abschluss is None:
        _nicht_in_der_zukunft(dienste, max(zeitpunkte))
    elif offen.abschluss != koerper:
        raise Fehler("konflikt")

    vorhanden = {b.bild: b for b in dienste.speicher.bilder(sammlung, aufnahme)}
    fehlende = [n for n in nummern
                if n not in vorhanden
                or not dienste.ablage.bild_da(sammlung, vorhanden[n].sha256, vorhanden[n].endung)]
    if fehlende:
        raise Fehler("unvollstaendig", fehlende=fehlende)
    if any(vorhanden[b["bild"]].sha256 != b["sha256"] for b in liste):
        raise Fehler("konflikt")

    gemerkt = dienste.speicher.abschluss_vormerken(sammlung, aufnahme, koerper)
    if gemerkt.abschluss != koerper:
        raise Fehler("konflikt")
    dienste.ablage.schreibe_abschluss(sammlung, aufnahme, _abschlussdatei(gemerkt, vorhanden))
    dienste.speicher.abschluss_fertig(sammlung, aufnahme)
    dienste.pipeline.anstossen(wer.sammlung)
    return stand(dienste, wer, finde(dienste, wer, aufnahme))


def _abschlussdatei(aufnahme: Aufnahme, bilder: dict[str, Bild]) -> dict:
    """Die Datei, an der die Pipeline erkennt, dass sie verarbeiten darf."""
    inhalt = dict(aufnahme.inhalt)
    inhalt["abgeschlossen"] = aufnahme.abschluss["abgeschlossen"]
    inhalt["anzahl"] = aufnahme.abschluss["anzahl"]
    inhalt["bilder"] = [
        {**b, "datei": f"bilder/{b['sha256']}.{bilder[b['bild']].endung}"}
        for b in aufnahme.abschluss["bilder"]
    ]
    return inhalt
