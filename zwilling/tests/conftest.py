import json
import socket
from types import SimpleNamespace

import pytest

from hilfen import CONFIG, WURZEL, Welt, baue_kasten
from kolophon_pipeline.modell import Antwort

BOESE = '"><script>alert(1)</script><img src=x onerror=alert(2)>'


@pytest.fixture(scope="session")
def kasten(tmp_path_factory):
    return baue_kasten(tmp_path_factory.mktemp("klein"), 3, boeden=1, bilder_je_boden=2)


@pytest.fixture(scope="session")
def erlebt(tmp_path_factory, kasten):
    """Erst ein unbrauchbarer Versuch, dann gelesen, berichtigt, umgestellt und gespendet.

    Einmal je Testlauf: Die Tests lesen nur.
    """
    welt = Welt(tmp_path_factory.mktemp("sammlung") / "bilder", kasten)
    fragen, offen = welt.modell.frage, {"ruecken_lesen"}

    def frage(anfrage):
        if anfrage.aufgabe in offen:
            offen.remove(anfrage.aufgabe)
            return Antwort("kein JSON", 10, 10, gedanken=f"verwirrt {BOESE}")
        return fragen(anfrage)

    welt.modell.frage = frage
    welt.lege_ab()
    welt.lauf()
    gescheitert = next(z["eingabe"] for z in welt.zeilen("ki_antworten")
                       if z["aufgabe"] == "ruecken_lesen" and not z["gueltig"])
    fund = next(z["buchruecken"] for z in welt.zeilen("buchruecken") if z["sha256"] == gescheitert)
    buch = next(e for e in welt.zeilen("exemplare") if fund in e["buchruecken"])
    welt.alter_titel = json.loads(next(
        z["daten"] for z in welt.zeilen("rueckmeldungen") if z["kennung"] == buch["exemplar"]))["titel"]
    for stunde, (art, daten) in enumerate((
            ("angabe_korrigiert", {"feld": "titel", "wert": f"Richtig {BOESE}"}),
            ("standort_geaendert", {"standort": {"raum": "Keller", "kasten": "K07", "boden": "B2"}}),
            ("status_geaendert", {"status": "spenden"})), start=13):
        welt.uhr.weiter(hours=1)
        welt.ereignis(art, {"exemplar": buch["exemplar"], **daten}, zeit=f"2026-11-03T{stunde}:00:00Z")
        welt.uhr.weiter(minutes=5)
        welt.lauf()
    welt.buch, welt.gescheitert = buch["exemplar"], gescheitert
    return welt


@pytest.fixture
def anschluss(erlebt):
    """Ersetzt `zugang.Zugang`: dieselben Tabellen und Bilder, ohne Dienste."""
    return SimpleNamespace(wurzel=erlebt.ablage.wurzel, config=CONFIG, prompts=WURZEL / "prompts",
                           speicher=lambda: erlebt.speicher)


@pytest.fixture(autouse=True)
def kein_netz(request, monkeypatch):
    if request.node.get_closest_marker("dienste"):
        return

    def zu(*args, **kwargs):
        raise AssertionError("Dieser Test greift aufs Netz zu")

    monkeypatch.setattr(socket.socket, "connect", zu)
    monkeypatch.setattr(socket.socket, "connect_ex", zu)
    monkeypatch.setattr(socket, "getaddrinfo", zu)
