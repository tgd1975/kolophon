"""Erfundene Anfragen. Was gültig sein soll, wird hier schon gegen den Vertrag geprüft."""
import hashlib
import uuid

import kolophon_contracts as vertrag

from bildbau import jpeg

ZEIT = "2030-01-01T10:00:00Z"
GERAET = "00000000-0000-4000-8000-0000000000d1"
ANDERES_GERAET = "00000000-0000-4000-8000-0000000000d2"


def kennung(name) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_OID, str(name)))


def bild(nummer=1) -> bytes:
    """Jede Nummer ergibt ein anderes, gültiges JPEG."""
    return jpeg(100 + nummer, 100)


def pruefsumme(daten: bytes) -> str:
    return hashlib.sha256(daten).hexdigest()


def aufnahme(name="aufnahme", sammlung="probe-a", **anders):
    koerper = {
        "aufnahme": kennung(name), "sammlung": sammlung, "geraet": GERAET, "art": "kasten",
        "standort": {"raum": "Testraum", "kasten": "K01", "boden": None}, "begonnen": ZEIT,
    } | anders
    vertrag.pruefe("api/AufnahmeAnlegen", koerper)
    return koerper


def angabe(name="bild1", daten=None, **anders):
    daten = bild(1) if daten is None else daten
    return {"bild": kennung(name), "sha256": pruefsumme(daten), "aufgenommen": ZEIT} | anders


def abschluss(*angaben, **anders):
    angaben = list(angaben) or [angabe()]
    koerper = {"anzahl": len(angaben), "abgeschlossen": ZEIT, "bilder": angaben} | anders
    vertrag.pruefe("api/AufnahmeAbschluss", koerper)
    return koerper


def ereignis(art, name=None, sammlung="probe-a", zeitpunkt=ZEIT, geraet=GERAET, **daten):
    wert = {
        "kennung": kennung(name or f"{art}-{sorted(daten.items())}-{zeitpunkt}"), "geraet": geraet,
        "zeitpunkt": zeitpunkt, "sammlung": sammlung, "art": art, "daten": daten,
    }
    vertrag.pruefe("ereignisse/ereignis", wert)
    return wert


def regal_kasten(code="R1-A", buchstabe="A", spalte=1, boeden=("OBEN", "B1")):
    return {"kasten": code, "buchstabe": buchstabe, "spalte": spalte, "ebene": 1, "aufsatz": True,
            "faecher": [{"boden": b} for b in boeden]}


def regal_beschrieben(regal, *kaesten, sammlung="probe-a", zeitpunkt=ZEIT, **anders):
    """Eigene Funktion: Ein Regal hat selbst ein Feld `name`, das `ereignis` für sich braucht."""
    werte = {"regal": regal, "wohnung": "Nordwohnung", "zimmer": "Lesezimmer",
             "name": "Fensterregal", "kaesten": list(kaesten or [regal_kasten()])} | anders
    wert = {
        "kennung": kennung(f"{sammlung}-{sorted(werte.items())}-{zeitpunkt}"), "geraet": GERAET,
        "zeitpunkt": zeitpunkt, "sammlung": sammlung, "art": "regal_beschrieben", "daten": werte,
    }
    vertrag.pruefe("ereignisse/ereignis", wert)
    return wert
