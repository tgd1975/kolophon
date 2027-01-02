"""Gattung und Merkmale für den Verkaufsweg: je Buch eine Frage an das Modell.

Die Antwort steht in Bronze (`ki_antworten`). Tageslimit, Wiederholung und Warten gelten wie
bei den anderen Aufgaben. Die Bibliothek verkauft nichts und fragt nicht.
"""
import logging
from collections import deque

from .. import bestand
from ..bewerten import AUFGABE, anfrage, bewerten, nichts_zu_fragen
from ..exemplar import Exemplar
from ..ki import Frage, Offen
from ..kontext import Kontext
from ..vorbereiten import bilddatei, foto_fuer_modell

protokoll = logging.getLogger("kolophon_pipeline")


def _faellig(k: Kontext, b) -> list[tuple[str, str, Exemplar]]:
    """`(eingabe, text, exemplar)`; was zuletzt ohne Antwort blieb, kommt zuletzt."""
    # Erst fragen, wenn feststeht, was über das Buch bekannt ist
    offen = b.katalog_offen() | b.nachfotos_offen
    faellig = []
    for kennung, e in b.exemplare.items():
        eingabe, text = anfrage(e, k.konfig.ki["aufgaben"][AUFGABE])
        if kennung in offen or nichts_zu_fragen(text, e):
            continue
        if k.ki.gespeichert(AUFGABE, eingabe) is None or k.ki.neu:
            faellig.append((eingabe, text, e))
    return sorted(faellig, key=lambda f: (
        k.ki.blieb_ohne_antwort(AUFGABE, f[0]), f[2].aufnahme or "", f[2].kennung))


def lauf(k: Kontext) -> None:
    if k.zweck == "bibliothek":
        return
    b = bestand.holen(k)
    fotos = {f["sha256"]: f["datei"] for f in k.tabellen.lesen("fotos")}

    def frage_zu(faellig: tuple[str, str, Exemplar]) -> Frage | None:
        eingabe, text, e = faellig
        bild = None
        if sha := e.ruecken_sha256:
            datei = fotos.get(sha) or bilddatei(sha)
            bild = foto_fuer_modell(k, datei)
            if bild is None:
                # Eine fehlende Datei kann noch kommen, eine kaputte bleibt kaputt
                if k.lies(datei) is not None:
                    k.ruecken_unlesbar.add(sha)
                # Nur mit dem Text gefragt, gälte es als geprüft, ohne dass der Rücken zu sehen war
                protokoll.warning("Exemplar %s: Bild des Rückens fehlt oder ist unlesbar", e.kennung)
                return None
        return Frage(AUFGABE, eingabe, e.aufnahme, bild=bild, text=text, exemplar=e.kennung)

    zuletzt = None
    for (_, _, e), ergebnis in k.ki.der_reihe_nach(deque(_faellig(k, b)), frage_zu):
        if e.aufnahme != zuletzt:
            k.ki.spuelen()
            zuletzt = e.aufnahme
        if isinstance(ergebnis, Offen):
            protokoll.info("Exemplar %s nicht eingeordnet: %s", e.kennung, ergebnis.grund)
    k.ki.spuelen()
    bewerten(k, b)
