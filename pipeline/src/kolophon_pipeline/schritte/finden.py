"""Buchrücken auf den Regalfotos finden und freistellen."""
from collections import deque

from .. import bilder, ids
from ..ki import Frage, Offen
from ..kontext import Kontext
from ..vorbereiten import bilddatei, foto_fuer_modell, fund_kennung
from .dateien import protokoll


def regalfotos(k: Kontext) -> list[dict]:
    """In der Reihenfolge der Aufnahmen und der Bilder darin."""
    aufnahmen = {a["aufnahme"]: a for a in k.tabellen.lesen("aufnahmen") if a["art"] != "buch"}
    return sorted(
        (f for f in k.tabellen.lesen("fotos") if f["aufnahme"] in aufnahmen),
        key=lambda f: (aufnahmen[f["aufnahme"]]["abgeschlossen"], f["aufnahme"], f["reihenfolge"]),
    )


def pruefung(funde_hoechstens: int, ueberstand: float):
    """Was das Schema nicht sagt: Rahmen im Bild und nicht zu viele, sonst gilt nichts davon.

    Das Modell misst nicht genau: Um `ueberstand` darf ein Rahmen hinausragen, er wird gestutzt."""

    def innen(anfang: float, laenge: float) -> bool:
        ende = anfang + laenge
        # Am Rand selbst bliebe nach dem Stutzen nichts übrig
        return ende <= 1 + 1e-9 or (anfang < 1 and ende <= 1 + ueberstand + 1e-9)

    def passt(daten: dict) -> bool:
        return len(daten["buchruecken"]) <= funde_hoechstens and all(
            innen(r["x"], r["breite"]) and innen(r["y"], r["hoehe"])
            for r in (f["rahmen"] for f in daten["buchruecken"])
        )

    return passt


def lauf(k: Kontext) -> None:
    da = {z["buchruecken"] for z in k.tabellen.lesen("buchruecken")}
    passt = pruefung(k.konfig.grenzen.funde_je_foto, k.konfig.pipeline["rahmen_ueberstand_hoechstens"])

    def frage_zu(foto: dict) -> Frage | None:
        sha = foto["sha256"]
        if k.ki.gespeichert("buchruecken_finden", sha) is not None and not k.ki.neu:
            return None
        eingabe = foto_fuer_modell(k, foto["datei"])
        if eingabe is None:
            k.unlesbar.add(foto["bild"])
            return None
        return Frage("buchruecken_finden", sha, foto["aufnahme"], bild=eingabe, pruefung=passt)

    reihe = deque(sorted(  # Früher Abgelehntes hinten
        regalfotos(k), key=lambda f: k.ki.blieb_ohne_antwort("buchruecken_finden", f["sha256"])))
    for foto, ergebnis in k.ki.der_reihe_nach(reihe, frage_zu):
        bild = foto["bild"]
        if bild in k.unlesbar:
            continue
        k.ki.spuelen()
        if isinstance(ergebnis, Offen):
            k.gruende[bild] = ergebnis.grund
            protokoll.info("Aufnahme %s, Bild %s: %s", foto["aufnahme"], bild, ergebnis.grund)
        _ausschneiden(k, foto, da)


def _ausschneiden(k: Kontext, foto: dict, da: set[str]) -> None:
    """Zu jeder gültigen Antwort die Ausschnitte; nach einem Abbruch wird Fehlendes nachgeholt."""
    original, neu = None, {}
    for antwort in k.ki.alle("buchruecken_finden", foto["sha256"]):
        for fund in antwort.daten["buchruecken"]:
            kennung = fund_kennung(foto["bild"], fund["rahmen"])
            if kennung in da or kennung in neu:
                continue
            if original is None:
                try:
                    original = bilder.oeffnen(k.lies(foto["datei"]) or b"", k.konfig.grenzen.bild_pixel)
                except bilder.BildUnlesbar:
                    k.unlesbar.add(foto["bild"])
                    return
            rahmen = {n: float(v) for n, v in fund["rahmen"].items()}
            ausschnitt = bilder.jpeg(bilder.ausschnitt(original, **rahmen, winkel=float(fund["winkel"])))
            sha = ids.sha256(ausschnitt)
            k.ablage.speichern(k.sammlung, bilddatei(sha), ausschnitt)
            neu[kennung] = {
                "buchruecken": kennung, "bild": foto["bild"], "aufnahme": foto["aufnahme"],
                "ki_antwort_finden": antwort.zeile["ki_antwort"], **rahmen,
                "winkel": float(fund["winkel"]), "boden_im_bild": int(fund["boden"]), "sha256": sha,
                "gefunden": antwort.zeile["zeitpunkt"],
            }
    k.tabellen.anhaengen("buchruecken", neu.values())
    da.update(neu)
