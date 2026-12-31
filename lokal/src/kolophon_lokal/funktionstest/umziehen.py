"""Sichern, ohne Spark antworten und in eine leere Umgebung einspielen."""
import secrets
import time

from .. import prozess
from . import daten, stand
from .ablauf import Test
from .app import fehlercode
from .umgebung import Umgebung
from .verkaufen import WERT


def sichern(t: Test) -> None:
    t.melde("Sammlung verschlüsselt sichern, während der Server läuft")
    ziel = t.ordner / "sicherung"
    ziel.mkdir()
    t.gemerkt["passwort"] = secrets.token_hex(16)
    t.umgebung.uv("sicherung", "kolophon-sicherung", "sichern", daten.SAMMLUNG, "--ziel", str(ziel),
                  eingabe=t.gemerkt["passwort"] + "\n")
    (t.gemerkt["datei"],) = ziel.glob("*.gpg")
    t.gemerkt["eigene_listen"] = (t.umgebung.e.wurzel / "besondere.toml").read_bytes()


def ohne_spark(t: Test) -> None:
    t.melde("Spark anhalten: Der Server muss rasch 503 sagen")
    app, p = t.apps[daten.SAMMLUNG], t.pruefung
    t.trenne_spark()
    p.ist("ohne_spark", prozess.beende(t.umgebung.e.spark_pidfile), "Spark angehalten")
    for pfad in ("/v1/verkauf/listen", "/v1/changes"):
        beginn = time.monotonic()
        status, antwort = app.anfrage("GET", pfad)
        dauer = time.monotonic() - beginn
        # changes braucht Spark nur, wenn es Neueres als `since` gibt; bei 0 ist das so
        p.ist("ohne_spark", (status, fehlercode(antwort)) == (503, "nicht_bereit") and dauer < 10,
              f"GET {pfad}: {status} {fehlercode(antwort)} nach {dauer:.1f} s")
    # Ein Ereignis, das keine Tabellen braucht (server/README.md). Die Sicherung ist schon geschrieben
    ergebnis = app.sende([app.ereignis(
        "vorgemerkt", {"exemplar": t.gemerkt["scan2"]["exemplar"], **WERT})])
    p.ist("ohne_spark", ergebnis == [("angenommen", None)],
          f"ein Ereignis nimmt er ohne Spark an: {ergebnis}")
    p.fertig("ohne_spark")


def einspielen(t: Test) -> None:
    t.melde("Erste Umgebung stoppen, leere zweite starten und einspielen")
    p, vorher = t.pruefung, t.gemerkt["abbild"]
    p.ist("export", t.server.beenden() == 0, "Server beendet")
    t.umgebung.lokal("stop")
    neu = Umgebung(t.ordner, "b")
    t.umgebung = neu
    neu.lokal("start")
    t.verbinde_spark()
    neu.uv("sicherung", "kolophon-sicherung", "wiederherstellen", str(t.gemerkt["datei"]),
           eingabe=t.gemerkt["passwort"] + "\n")
    p.ist("export", (neu.e.wurzel / "besondere.toml").read_bytes() == t.gemerkt["eigene_listen"],
          "die eigenen Listen sind da")
    # Schon vor dem ersten Lauf: Sonst könnte er ergänzt haben, was die Sicherung vergisst
    t.gleich("export", vorher, t.bestand(daten.SAMMLUNG), "nach dem Einspielen")

    t.melde("Neuer Geräteschlüssel, Server starten, Antworten vergleichen")
    variablen = neu.variablen_des_servers()
    t.neues_handy(daten.SAMMLUNG, "Funktionstest neu", variablen)
    laeufe = t.nach_dem_anstoss(lambda: t.server.start(variablen))
    t.laeufe_gut("export", laeufe, "Lauf nach dem Einspielen")
    p.ist("export", len(laeufe) == 1 and laeufe[0]["modell"] == 0 and laeufe[0]["kataloge"] == 0,
          "er fragt weder Modell noch Kataloge")
    t.gleich("export", vorher, t.abbild(daten.SAMMLUNG), "nach Einspielen und Lauf")
    p.ist("export", not any(stand.datenbank(neu.variablen(), daten.ZWEITE).values())
          and not t.bilder(daten.ZWEITE).exists(), "die zweite Sammlung ist nicht mitgekommen")
    p.fertig("export", "zweite")
