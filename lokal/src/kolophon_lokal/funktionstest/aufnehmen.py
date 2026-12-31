"""Umgebung einrichten und aufnehmen, mit allem, was dabei schiefgehen kann."""
import json
import os
import signal
import time
import tomllib
import uuid

from . import daten, stand
from .ablauf import Test
from .app import App, Aufnahme
from .server import lebt
from .umgebung import REPOSITORY

_STANDORT = {"raum": "Arbeitszimmer", "kasten": "K01", "boden": None}


def einrichten(t: Test) -> None:
    t.melde("Testumgebung starten")
    t.umgebung.lokal("start")
    t.verbinde_spark()
    variablen = t.umgebung.variablen_des_servers()
    t.umgebung.uv("server", "kolophon-server", "migrieren", env=variablen)
    t.melde("Zwei Sammlungen anlegen, je mit einem ersten Lauf")
    for sammlung in (daten.SAMMLUNG, daten.ZWEITE):
        ausgabe = t.umgebung.uv("server", "kolophon-server", "sammlung-anlegen", sammlung, "--name",
                                "Funktionstest", "--zweck", "aufloesen", env=variablen)
        t.pruefung.ist("befehl", "nicht gelungen" not in ausgabe,
                       f"sammlung-anlegen {sammlung} läuft durch")
        t.pruefung.ist("befehl", (t.bilder(sammlung) / "stand.json").is_file(),
                       f"{sammlung}: stand.json ist da")
        ausgabe = t.umgebung.uv("server", "kolophon-server", "schluessel-erzeugen", sammlung,
                                "--name", "Funktionstest", env=variablen)
        schluessel = ausgabe.rsplit("(nur jetzt sichtbar): ", 1)[1].split()[0]
        t.apps[sammlung] = App(t.server.port, schluessel, sammlung)
        t.aufnahmen[sammlung] = []
    t.melde("Server starten: Er holt je Sammlung einen Lauf nach")
    t.laeufe_gut("befehl", t.nach_dem_anstoss(lambda: t.server.start(variablen)), "Serverstart")


def befehl_pruefen(t: Test) -> None:
    """Jeder Lauf begann mit genau dem Befehl aus config/server.toml."""
    konfig = tomllib.loads((REPOSITORY / "config" / "server.toml").read_text(encoding="utf-8"))
    laeufe = [z for z in t.server.laeufe() if z["art"] == "start"]
    for lauf in laeufe:
        werte = {"{sammlung}": lauf["sammlung"], "{schema}": lauf["sammlung"].replace("-", "_"),
                 "{zweck}": "aufloesen", "{wurzel}": str(t.umgebung.e.bilder.resolve())}
        soll = [werte.get(teil, teil) for teil in konfig["pipeline"]["befehl"]]
        # uv steht je nach Installation mit vollem Pfad in der Befehlszeile
        ist = [lauf["befehl"][0].rsplit("/", 1)[-1], *lauf["befehl"][1:]]
        if not t.pruefung.ist("befehl", ist == soll, f"Befehlszeile eines Laufs: {ist}"):
            break
    t.pruefung.ist("befehl", len(laeufe) > 4, f"Läufe mit diesem Befehl: {len(laeufe)}")
    t.pruefung.fertig("befehl")


def netzausfall(t: Test) -> None:
    """Der künstliche Kasten: Netz weg, Server weg, Pipeline weg, Server beendet sich."""
    app, p, server = t.apps[daten.SAMMLUNG], t.pruefung, t.server
    kasten = daten.kasten(t.ordner, "kasten-a")
    aufnahme = Aufnahme(daten.SAMMLUNG, app.geraet, "kasten", _STANDORT, [
        (b["inhalt"], {"bewegung": daten.bewegung(kasten, i)}) for i, b in enumerate(kasten)])
    t.aufnahmen[daten.SAMMLUNG].append(aufnahme)
    bilder = aufnahme.bilder
    p.ist("netz", app.anlegen(aufnahme) == 201, "Aufnahme angelegt")
    p.ist("netz", app.bild(aufnahme, bilder[0]) == 201, "erstes Foto gespeichert")

    t.melde("Netzausfall mitten im Upload, danach dieselbe Kennung noch einmal")
    app.halber_upload(aufnahme, bilder[1], aufnahme.inhalte[bilder[1]]).close()
    p.ist("netz", app.stand(aufnahme)["bilder"] == bilder[:1], "das halbe Foto zählt nicht")
    p.ist("netz", app.bild(aufnahme, bilder[1]) == 201, "Wiederholung nach dem Abbruch: 201")
    p.ist("netz", app.bild(aufnahme, bilder[1]) == 200, "noch einmal wiederholt: 200, nichts neu")

    t.melde("Server mitten in der Aufnahme abschießen und neu starten")
    verbindung = app.halber_upload(aufnahme, bilder[2], aufnahme.inhalte[bilder[2]])
    time.sleep(1)  # bis der Anfang beim Server liegt
    server.toeten()
    verbindung.close()
    variablen = t.umgebung.variablen_des_servers()
    t.nach_dem_anstoss(lambda: server.start(variablen))
    p.ist("netz", app.anlegen(aufnahme) == 200, "Anlegen nach dem Neustart wiederholt: 200")
    # Der Server nennt die Bilder in der Reihenfolge ihrer Kennungen, nicht der Aufnahme
    p.ist("netz", sorted(app.stand(aufnahme)["bilder"]) == sorted(bilder[:2]),
          "die fertigen Fotos sind noch da")
    for bild in bilder[2:]:
        p.ist("netz", app.bild(aufnahme, bild) == 201, "Foto nach dem Neustart gespeichert")

    t.melde("Lauf der Pipeline mit SIGKILL beenden")
    halt = t.ordner / "halt"
    halt.touch()
    seit = server.anzahl_laeufe()
    p.ist("netz", app.abschliessen(aufnahme) == 200, "Aufnahme abgeschlossen")
    pid = server.warte_auf_halt()
    gruppe = os.getpgid(pid)
    assert gruppe != os.getpgrp(), "nie die eigene Prozessgruppe"
    os.killpg(gruppe, signal.SIGKILL)
    abgeschossen = server.warte_auf_ruhe(seit)
    p.ist("netz", [x["code"] for x in abgeschossen] == [None], "der Lauf starb ohne Ende")

    t.melde("Server während eines Laufs beenden (SIGTERM) und neu starten")
    seit = server.anzahl_laeufe()
    p.ist("netz", app.abschliessen(aufnahme) == 200, "Abschluss wiederholt: 200")
    pid = server.warte_auf_halt()
    p.ist("netz", server.beenden() == 0, "der Server endet ordentlich")
    p.ist("netz", not lebt(pid), "mit dem Server endet auch der Lauf")
    p.ist("netz", [x["code"] for x in server.ergebnisse(seit)] == [130], "der Lauf endet mit 130")
    halt.unlink()
    t.laeufe_gut("netz", t.nach_dem_anstoss(lambda: server.start(variablen)), "nach dem Neustart")

    am_ende = app.stand(aufnahme)
    p.ist("netz", am_ende["stand"] == "abgeschlossen"
          and sorted(am_ende["bilder"]) == sorted(bilder), "am Ende: alle Fotos, keines doppelt")
    datei = t.bilder(daten.SAMMLUNG) / "eingang" / f"{aufnahme.nummer}.json"
    eingang = json.loads(datei.read_text(encoding="utf-8"))
    p.ist("netz", [b["bild"] for b in eingang["bilder"]] == bilder,
          "die Pipeline bekommt sie in der Reihenfolge der Aufnahme")


def fotos_pruefen(t: Test) -> None:
    """Nach allen Abbrüchen: in Ablage, Datenbank und Tabellen jedes Foto genau einmal."""
    app, p = t.apps[daten.SAMMLUNG], t.pruefung
    (aufnahme,) = [a for a in t.aufnahmen[daten.SAMMLUNG] if a.anlage["art"] == "kasten"]
    for bild, summe in zip(aufnahme.bilder, aufnahme.summen):
        status, inhalt = app.roh("GET", f"/v1/images/{summe}?groesse=original")
        p.ist("netz", (status, inhalt) == (200, aufnahme.inhalte[bild]), "Original unverändert")
    zeilen = stand.datenbank(t.umgebung.variablen(), daten.SAMMLUNG)["bilder"]
    p.ist("netz", sum(aufnahme.nummer in z for z in zeilen) == len(aufnahme.bilder),
          "Datenbank: je Foto eine Zeile")
    fotos = stand.tabellen(t.spark, t.umgebung.e.katalog, daten.SAMMLUNG)["fotos"]
    p.ist("netz", sum(aufnahme.nummer in z for z in fotos) == len(aufnahme.bilder),
          "Tabelle fotos: je Foto eine Zeile")
    soll = daten.buecher(daten.kasten(t.ordner, "kasten-a")) + 1  # dazu das einzelne Buch
    ist = len(app.vorschlaege())
    p.ist("netz", ist == soll, f"kein Buch fehlt oder ist doppelt: {ist} von {soll}")
    p.fertig("netz")


def zweite_sammlung(t: Test) -> None:
    """Die zweite Sammlung nimmt auf, während vier Uploads hängen."""
    app, p = t.apps[daten.ZWEITE], t.pruefung
    kasten = daten.kasten(t.ordner, "kasten-b")
    aufnahme = Aufnahme(daten.ZWEITE, app.geraet, "kasten", {**_STANDORT, "kasten": "Z01"},
                        [(b["inhalt"], {}) for b in kasten])
    t.aufnahmen[daten.ZWEITE].append(aufnahme)
    (bild,) = aufnahme.bilder
    p.ist("uploads", app.anlegen(aufnahme) == 201, "Aufnahme angelegt")
    t.melde("Vier Uploads hängen lassen, der fünfte muss durchkommen")
    haengend = [app.halber_upload(aufnahme, str(uuid.uuid4()), aufnahme.inhalte[bild])
                for _ in range(4)]
    time.sleep(1)
    beginn = time.monotonic()
    status = app.bild(aufnahme, bild)
    dauer = time.monotonic() - beginn
    p.ist("uploads", status == 201 and dauer < 60, f"fünfter Upload: {status} nach {dauer:.0f} s")
    p.ist("uploads", dauer > 5, f"die Plätze waren wirklich belegt: {dauer:.0f} s gewartet")
    for verbindung in haengend:
        p.ist("uploads", verbindung.getresponse().status == 503, "hängender Upload endet mit 503")
        verbindung.close()
    p.fertig("uploads")
    p.ist("zweite", app.abschliessen(aufnahme) == 200, "zweite Sammlung abgeschlossen")


def einzelnes_buch(t: Test) -> None:
    app, p = t.apps[daten.SAMMLUNG], t.pruefung
    aufnahme = Aufnahme(daten.SAMMLUNG, app.geraet, "buch", _STANDORT, [
        ((t.ordner / "buch" / f"{seite}.jpg").read_bytes(),
         {"seite": seite, "barcode": daten.ISBN if seite == "rueckseite" else None})
        for seite in daten.SEITEN])
    t.aufnahmen[daten.SAMMLUNG].append(aufnahme)
    p.ist("isbn", app.anlegen(aufnahme) == 201, "einzelnes Buch angelegt")
    for bild in aufnahme.bilder:
        p.ist("isbn", app.bild(aufnahme, bild) == 201, "Seite gespeichert")
    p.ist("isbn", app.abschliessen(aufnahme) == 200, "einzelnes Buch mit Barcode abgeschlossen")
