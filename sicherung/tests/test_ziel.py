"""Was am Ziel oder zwischen mehreren Sicherungen nicht passt."""
import pytest

from conftest import PASSWORT, fuelle, leer, schreibe
from kolophon_sicherung import wiederherstellen
from kolophon_sicherung.fehler import Abgelehnt
from test_wiederherstellen import unberuehrt, zurueck

NEU = ["0001_anfang.sql", "0002_neu.sql"]


@pytest.mark.parametrize("zuerst", ["probe-a", "regal"])
def test_bei_mehreren_gelten_die_juengsten_eigenen_listen(quelle, neu, zuerst, monkeypatch):
    """Unabhängig von der Reihenfolge der Dateien im Aufruf."""
    from kolophon_sicherung import sichern

    fuelle(quelle, "regal")
    zeiten = iter(["2026-11-01T00:00:00+00:00", "2026-11-02T00:00:00+00:00"])

    class Uhr:
        @staticmethod
        def now(zone):
            from datetime import datetime

            return datetime.fromisoformat(next(zeiten))

    monkeypatch.setattr(sichern, "datetime", Uhr)
    schreibe(quelle.orte.besondere, "# alt\n")
    alt = quelle.sichere("probe-a")
    schreibe(quelle.orte.besondere, "# jung\n")
    jung = quelle.sichere("regal")
    zurueck(neu, *((alt, jung) if zuerst == "probe-a" else (jung, alt)))
    assert neu.orte.besondere.read_text() == "# jung\n"


def test_neuere_datenbank_am_ziel(quelle, neu):
    datei = quelle.sichere()
    neu.datenbank.programm = list(NEU)
    neu.datenbank.angewendet = list(NEU)
    with pytest.raises(Abgelehnt, match="ist neuer als die der Sicherung"):
        zurueck(neu, datei)
    assert unberuehrt(neu)


def test_sicherungen_von_verschiedenen_staenden_der_datenbank(quelle, neu):
    fuelle(quelle, "regal")
    alt = quelle.sichere("probe-a")
    quelle.datenbank.angewendet = list(NEU)
    jung = quelle.sichere("regal")
    neu.datenbank.programm = list(NEU)
    with pytest.raises(Abgelehnt, match="verschiedenen Ständen"):
        zurueck(neu, alt, jung)
    assert unberuehrt(neu)
