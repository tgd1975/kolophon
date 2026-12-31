"""Werte gehen als Daten an Spark, nie in den SQL-Text, und pyspark protokolliert sie nicht."""
import socket
import threading
import time

import pytest

from kolophon_server.fehler import Fehler
from kolophon_server.tabellen.spark import TabellenInSpark, binde


def test_parameter_werden_zu_einer_wertetabelle():
    text, werte, hoechstens = binde(
        "SELECT * FROM t WHERE nummer > :nach AND nummer <= :bis ORDER BY nummer LIMIT :viele",
        {"nach": 3, "bis": 9, "viele": 2})
    assert text == ("SELECT * FROM t WHERE nummer > (SELECT `nach` FROM {werte}) "
                    "AND nummer <= (SELECT `bis` FROM {werte}) ORDER BY nummer")
    assert werte == {"nach": 3, "bis": 9} and hoechstens == 2


def test_wert_steht_nie_im_text():
    boese = "x' OR '1'='1"
    text, werte, _ = binde("SELECT * FROM t WHERE exemplar = :e", {"e": boese})
    assert boese not in text and werte == {"e": boese}


def test_ohne_parameter_bleibt_der_text():
    assert binde("SELECT * FROM t", None) == ("SELECT * FROM t", {}, None)


@pytest.mark.parametrize("sql, parameter", [
    ("SELECT * FROM t WHERE a = :a", {}),
    ("SELECT * FROM t", {"a": 1}),
    ("SELECT * FROM t LIMIT :n", {"n": "1"}),
])
def test_fehlende_und_unpassende_parameter(sql, parameter):
    with pytest.raises(ValueError):
        binde(sql, parameter)


def test_jede_abfrage_des_servers_laesst_sich_binden():
    from kolophon_server.tabellen import lesen, mit_namen

    class Merke:
        def lies(self, sammlung, sql, parameter=None):
            text, werte, _ = binde(mit_namen(sql, lambda t: t)[0], parameter)
            assert ":" not in text
            return []

    t = Merke()
    for ruf in (lesen.verarbeitet, lesen.verkauf, lesen.isbn_listen, lesen.besondere,
                lesen.kennzahlen):
        ruf(t, "probe-a")
    lesen.eintraege(t, "probe-a", "aenderungen", 0, 1, 2)


# --- Spark fällt aus und kommt wieder ---

class Sitzung:
    """Antwortet, bis Spark neu startet; danach kennt der Server sie nicht mehr."""

    def __init__(self, spark):
        self.spark, self.neustart, self.beendet = spark, spark.neustarts, False

    def sql(self, text):
        return self

    def collect(self):
        if self.spark.aus:
            raise ConnectionError("nicht erreichbar")
        if self.neustart != self.spark.neustarts:
            raise RuntimeError(self.spark.meldung)
        return []

    def stop(self):
        self.beendet = True
        raise ConnectionError("die Sitzung gibt es dort nicht mehr")


@pytest.fixture
def spark(monkeypatch):
    class Spark:
        aus, neustarts, sitzungen = False, 0, []
        meldung = None  # was eine Sitzung von vor dem Neustart sagt

        def neu(self):
            self.sitzungen.append(Sitzung(self))
            return self.sitzungen[-1]

    monkeypatch.delenv("SPARK_REMOTE", raising=False)  # sonst prüfte der Anschluss den echten Port
    ersatz = Spark()
    ersatz.sitzungen = []
    monkeypatch.setattr(TabellenInSpark, "_neue_sitzung", lambda _: ersatz.neu())
    return ersatz


@pytest.mark.parametrize("meldung", [
    "[INVALID_HANDLE.SESSION_CHANGED] The existing Spark server driver instance has restarted.",
    # So meldet es pyspark-client 4.1.0 nach einem Neustart des lokalen Spark
    "[NO_ACTIVE_SESSION] No active Spark session found.",
], ids=["gewechselt", "keine"])
def test_nach_einem_neustart_von_spark_geht_es_weiter(spark, meldung):
    spark.meldung = meldung
    tabellen = TabellenInSpark("k")
    assert tabellen.lies("probe-a", "SELECT * FROM {verkauf}") == []
    spark.aus = True
    with pytest.raises(Fehler, match="nicht_bereit"):
        tabellen.lies("probe-a", "SELECT * FROM {verkauf}")
    assert len(spark.sitzungen) == 1, "solange Spark fehlt, bleibt die Sitzung"
    spark.aus, spark.neustarts = False, 1
    assert tabellen.lies("probe-a", "SELECT * FROM {verkauf}") == []
    assert len(spark.sitzungen) == 2 and spark.sitzungen[0].beendet


def test_andere_fehler_verwerfen_die_sitzung_nicht(spark, monkeypatch):
    def falsch(_):
        raise ValueError("Tabelle fehlt")

    monkeypatch.setattr(Sitzung, "collect", falsch)
    with pytest.raises(Fehler, match="nicht_bereit"):
        TabellenInSpark("k").lies("probe-a", "SELECT * FROM {verkauf}")
    assert len(spark.sitzungen) == 1


def test_bleibt_die_neue_sitzung_auch_fremd_ist_nach_einem_versuch_schluss(spark, monkeypatch):
    def verloren(_):
        raise RuntimeError("[INVALID_HANDLE.SESSION_CHANGED]")

    monkeypatch.setattr(Sitzung, "collect", verloren)
    with pytest.raises(Fehler, match="nicht_bereit"):
        TabellenInSpark("k").lies("probe-a", "SELECT * FROM {verkauf}")
    assert len(spark.sitzungen) == 2


# --- Spark ist nicht erreichbar ---

def _lies_in_frist(tabellen, sekunden):
    """Der Fehler eines Lesens, das in `sekunden` fertig sein muss."""
    ergebnis = []

    def lies():
        try:
            tabellen.lies("probe-a", "SELECT * FROM {verkauf}")
        except Exception as fehler:
            ergebnis.append(fehler)

    faden = threading.Thread(target=lies, daemon=True)
    faden.start()
    faden.join(sekunden)
    assert not faden.is_alive(), f"hängt nach {sekunden} s noch"
    return ergebnis[0]


def test_ohne_spark_kommt_503_binnen_sekunden(monkeypatch):
    """Mit dem echten Client: Er versuchte es sonst minutenlang."""
    with socket.socket() as zu:
        zu.bind(("127.0.0.1", 0))
        port = zu.getsockname()[1]
    monkeypatch.setenv("SPARK_REMOTE", f"sc://localhost:{port}")
    fehler = _lies_in_frist(TabellenInSpark("k"), 10)
    assert isinstance(fehler, Fehler) and fehler.code == "nicht_bereit"


def test_stummer_spark_kommt_503_nach_der_zeitgrenze(monkeypatch):
    """Der Port nimmt an, aber es antwortet niemand."""
    with socket.socket() as stumm:
        stumm.bind(("127.0.0.1", 0))
        stumm.listen()
        monkeypatch.setenv("SPARK_REMOTE", f"sc://localhost:{stumm.getsockname()[1]}")
        tabellen = TabellenInSpark("k", zeitgrenze=1)
        for _ in range(2):  # auch der zweite Aufruf wartet nicht auf den ersten
            fehler = _lies_in_frist(tabellen, 10)
            assert isinstance(fehler, Fehler) and fehler.code == "nicht_bereit"


# --- Eine Frist je Anfrage, eine Obergrenze für offene Lesevorgänge ---

class Traege:
    """Antwortet, aber jedes Lesen braucht seine Zeit."""

    def __init__(self, warten):
        self.warten, self.gelesen = warten, 0

    def sql(self, text, **_):
        return self

    def createDataFrame(self, zeilen, namen):
        return None

    def limit(self, hoechstens):
        return self

    def collect(self):
        self.gelesen += 1
        self.warten()
        return []


def test_eine_anfrage_hat_eine_frist_fuer_alle_ihre_lesevorgaenge(welt, monkeypatch):
    """Die Listen lesen drei Tabellen. Einzeln bliebe jede unter der Grenze."""
    sitzung = Traege(lambda: time.sleep(0.7))
    monkeypatch.delenv("SPARK_REMOTE", raising=False)
    monkeypatch.setattr(TabellenInSpark, "_neue_sitzung", lambda _: sitzung)
    welt.dienste.tabellen = TabellenInSpark("k", zeitgrenze=1.5)
    beginn = time.monotonic()
    antwort = welt.api().get("/v1/verkauf/listen")
    assert antwort.status_code == 503 and antwort.json()["fehler"]["code"] == "nicht_bereit"
    assert time.monotonic() - beginn < 2
    # Die nächste Anfrage hat wieder die ganze Frist
    assert welt.api().get("/v1/results").status_code == 200


def test_zu_viele_offene_lesevorgaenge_enden_sofort_mit_503(monkeypatch):
    """Verlassene Lesevorgänge laufen weiter. Es sammeln sich nie mehr als die Obergrenze."""
    frei = threading.Event()
    sitzung = Traege(lambda: frei.wait(20))
    monkeypatch.delenv("SPARK_REMOTE", raising=False)
    monkeypatch.setattr(TabellenInSpark, "_neue_sitzung", lambda _: sitzung)
    tabellen = TabellenInSpark("k", zeitgrenze=0.3, offen_hoechstens=2)
    for _ in range(2):
        assert _lies_in_frist(tabellen, 10).code == "nicht_bereit"
    tabellen.zeitgrenze = 30  # wartete das dritte, hinge es so lange
    assert _lies_in_frist(tabellen, 1).code == "nicht_bereit"
    assert sitzung.gelesen == 2, "das dritte fragt Spark gar nicht erst"
    frei.set()
    ende = time.monotonic() + 10
    while True:  # die verlassenen geben ihre Plätze zurück
        try:
            assert tabellen.lies("probe-a", "SELECT * FROM {verkauf}") == []
            break
        except Fehler:
            assert time.monotonic() < ende
            time.sleep(0.02)


def test_scheitert_der_start_des_fadens_bleibt_kein_platz_belegt(monkeypatch):
    monkeypatch.delenv("SPARK_REMOTE", raising=False)
    monkeypatch.setattr(TabellenInSpark, "_neue_sitzung", lambda _: Traege(lambda: None))
    tabellen = TabellenInSpark("k", offen_hoechstens=1)

    def kein_faden(_):
        raise RuntimeError("can't start new thread")

    with monkeypatch.context() as m:
        m.setattr(threading.Thread, "start", kein_faden)
        with pytest.raises(Fehler, match="nicht_bereit"):
            tabellen.lies("probe-a", "SELECT * FROM {verkauf}")
    assert tabellen.lies("probe-a", "SELECT * FROM {verkauf}") == []


@pytest.mark.parametrize("erstes_scheitert", [False, True], ids=["gelingt", "scheitert"])
def test_der_platz_ist_frei_bevor_das_ergebnis_da_ist(monkeypatch, erstes_scheitert):
    """Sonst bekäme das nächste Lesen derselben Anfrage keinen und endete mit 503."""
    class LangsamFrei(threading.BoundedSemaphore):
        def release(self, n=1):
            time.sleep(0.2)
            super().release(n)

    def erstmals():
        if erstes_scheitert and sitzung.gelesen == 1:
            raise ValueError("Tabelle fehlt")

    sitzung = Traege(erstmals)
    monkeypatch.delenv("SPARK_REMOTE", raising=False)
    monkeypatch.setattr(TabellenInSpark, "_neue_sitzung", lambda _: sitzung)
    tabellen = TabellenInSpark("k", offen_hoechstens=1)
    tabellen._plaetze = LangsamFrei(1)
    if erstes_scheitert:
        with pytest.raises(Fehler):
            tabellen.lies("probe-a", "SELECT * FROM {verkauf}")
    else:
        assert tabellen.lies("probe-a", "SELECT * FROM {verkauf}") == []
    assert tabellen.lies("probe-a", "SELECT * FROM {verkauf}") == []
