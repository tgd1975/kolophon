"""Eine Welt mit drei Sammlungen, ohne Dienste."""
import fcntl
import json
from datetime import UTC, datetime
from pathlib import Path

import kolophon_contracts as vertrag
import pytest
from kolophon_lokal import einstellungen as lokal
from kolophon_lokal.pytest_fixtures import umgebung_fuer_tests

import daten
from nachgestellt import PipelineAttrappe, SpeicherImSpeicher, TabellenInSqlite
from pruefer import Api

from kolophon_server import verwaltung
from kolophon_server.ablage import Ablage
from kolophon_server.app import create_app
from kolophon_server.dienste import Dienste
from kolophon_server.einstellungen import Einstellungen
from kolophon_server.grenzen import Grenzen

NUN = datetime(2030, 1, 1, 12, 0, tzinfo=UTC)
GRENZEN = Grenzen(bild_bytes=20_000, bild_pixel=1_000_000, bilder_je_aufnahme=5, json_bytes=20_000)
SAMMLUNGEN = {"probe-a": "aufloesen", "probe-b": "aufloesen", "regal": "bibliothek"}


@pytest.fixture(scope="session")
def dienste():
    """Die lokale Umgebung `test`. Zwei Testläufe des Servers warten aufeinander.

    Die Sperre umschließt Start und Stopp: Sonst beendet ein Lauf die Umgebung, die ein
    wartender schon für seine hält.
    """
    sperre = Path.home() / ".cache" / "kolophon" / "server-dienste-tests.lock"
    sperre.parent.mkdir(parents=True, exist_ok=True)
    with open(sperre, "w") as datei:
        fcntl.flock(datei, fcntl.LOCK_EX)
        with umgebung_fuer_tests(lokal.lade("test")) as umgebung:
            yield umgebung


class Welt:
    def __init__(self, ordner):
        self.speicher = SpeicherImSpeicher()
        self.ablage = Ablage(ordner / "bilder")
        self.tabellen = TabellenInSqlite()
        self.pipeline = PipelineAttrappe()
        self.nun = NUN
        self.dienste = Dienste(
            speicher=self.speicher, ablage=self.ablage, tabellen=self.tabellen,
            pipeline=self.pipeline, grenzen=GRENZEN, einstellungen=Einstellungen(),
            uhr=lambda: self.nun,
        )
        self.schluessel = {}
        for name, zweck in SAMMLUNGEN.items():
            verwaltung.lege_sammlung_an(self.speicher, self.ablage, name, f"Sammlung {name}", zweck)
            self.tabellen.lege_an(name)
            self.stand(name)
            self.schluessel[name] = verwaltung.erzeuge_schluessel(
                self.speicher, name, "Testgerät", self.nun).klartext
        self.app = create_app(self.dienste, anmeldung="geraeteschluessel")

    def api(self, sammlung="probe-a", schluessel=...):
        return Api(self.app, self.schluessel[sammlung] if schluessel is ... else schluessel)

    def ordner(self, sammlung="probe-a"):
        return self.ablage.wurzel / sammlung.replace("-", "_")

    def stand(self, sammlung="probe-a", **anders):
        """Schreibt stand.json, wie es die Pipeline täte."""
        wert = {
            "datenbestand": daten.kennung(sammlung), "stand": "2030-01-01T11:00:00Z",
            "letzte_aenderung": 0, "letzte_rueckmeldung": 0,
        } | anders
        vertrag.pruefe("ablage/stand", wert)
        (self.ordner(sammlung) / "stand.json").write_text(json.dumps(wert))


@pytest.fixture
def welt(tmp_path):
    return Welt(tmp_path)


@pytest.fixture
def api(welt):
    return welt.api()


def lege_bild_hoch(api, nummer=1, name=None, aufnahme="aufnahme", inhalt=None, summe=None):
    inhalt = daten.bild(nummer) if inhalt is None else inhalt
    pfad = f"/v1/captures/{daten.kennung(aufnahme)}/bilder/{daten.kennung(name or f'bild{nummer}')}"
    return api.put(pfad, content=inhalt, headers={
        "Content-Type": "image/jpeg",
        "X-Kolophon-SHA256": summe or daten.pruefsumme(inhalt),
    })


def schliesse_ab(api, *angaben, aufnahme="aufnahme", **anders):
    return api.post(f"/v1/captures/{daten.kennung(aufnahme)}/abschluss",
                    json=daten.abschluss(*angaben, **anders))


def sende(api, *ereignisse):
    antwort = api.post("/v1/events", json={"ereignisse": list(ereignisse)})
    assert antwort.status_code == 200, antwort.text
    return [(e["ergebnis"], e["grund"]) for e in antwort.json()["ergebnisse"]]
