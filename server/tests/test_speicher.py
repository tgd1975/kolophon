"""Der Anschluss für die eigenen Daten: dieselben Erwartungen an den nachgestellten und
an PostgreSQL."""
import shutil
import uuid
from dataclasses import replace

import pytest

import daten
from conftest import GRENZEN, NUN, lege_bild_hoch
from nachgestellt import PipelineAttrappe, SpeicherImSpeicher
from pruefer import Api

from kolophon_server.speicher import (Aufnahme, Bild, DatenVorhanden, Ereignis, Sammlung,
                                      Schluessel)

A = Sammlung("probe-a", "Sammlung A", "aufloesen")
B = Sammlung("probe-b", "Sammlung B", "aufloesen")
K1, K2 = "00000000-0000-4000-8000-000000000001", "00000000-0000-4000-8000-000000000002"
SCHLUESSEL = Schluessel(K1, "probe-a", "Handy", "2030-01-01T12:00:00Z")


@pytest.fixture
def postgres_schema(dienste):
    """Ein eigenes Schema je Test, so stören sich Läufe und echte Testdaten nicht."""
    import psycopg

    name = f"t_{uuid.uuid4().hex[:10]}"
    with psycopg.connect(autocommit=True) as db:
        db.execute(f"CREATE SCHEMA {name}")
    yield f"options=-csearch_path={name}"
    with psycopg.connect(autocommit=True) as db:
        db.execute(f"DROP SCHEMA {name} CASCADE")


@pytest.fixture(params=["nachgestellt", pytest.param("postgres", marks=pytest.mark.dienste)])
def speicher(request):
    if request.param == "nachgestellt":
        neu = SpeicherImSpeicher()
    else:
        from kolophon_server.speicher.postgres import SpeicherInPostgres

        neu = SpeicherInPostgres(request.getfixturevalue("postgres_schema"))
        neu.migriere()
    assert neu.sammlung_anlegen(A) and neu.sammlung_anlegen(B)
    return neu


def test_migrationsstand_liest_nur(speicher):
    assert speicher.migrationsstand() == {
        "offen": [], "zu_neu": [], "sammlungen": ["probe-a", "probe-b"], "daten": False}


@pytest.mark.dienste
def test_migrationsstand_einer_leeren_und_einer_neueren_datenbank(postgres_schema):
    """So fragt der Dauerbetrieb vor einem Wechsel des Stands: nichts anlegen, nichts ändern."""
    import psycopg

    from kolophon_server.speicher.postgres import SpeicherInPostgres

    speicher = SpeicherInPostgres(postgres_schema)
    stand = speicher.migrationsstand()
    assert stand["offen"] and stand["offen"] == speicher.ausstehende()
    assert (stand["zu_neu"], stand["sammlungen"], stand["daten"]) == ([], [], False)
    with psycopg.connect(postgres_schema) as db:
        assert db.execute("SELECT to_regclass('migrationen')").fetchone()[0] is None

    speicher.migriere()
    with psycopg.connect(postgres_schema) as db:
        db.execute("INSERT INTO migrationen (name) VALUES ('9999_spaeter.sql')")
    stand = speicher.migrationsstand()
    assert (stand["offen"], stand["zu_neu"]) == ([], ["9999_spaeter.sql"])


def test_sammlungen(speicher):
    assert not speicher.sammlung_anlegen(replace(A, name="anders"))
    assert speicher.sammlung("probe-a") == A and speicher.sammlung("fehlt") is None
    assert speicher.sammlungen() == [A, B]


def test_schluessel(speicher):
    zweiter = Schluessel(K2, "probe-b", "Handy", "2030-01-01T11:00:00Z")
    speicher.schluessel_anlegen(SCHLUESSEL, "hash-1")
    speicher.schluessel_anlegen(zweiter, "hash-2")
    assert speicher.schluessel_nach_hash("hash-1") == SCHLUESSEL
    assert speicher.schluessel_nach_hash("hash-9") is None
    assert speicher.schluessel_liste() == [SCHLUESSEL, zweiter]
    assert speicher.schluessel_liste("probe-b") == [zweiter]
    assert speicher.schluessel_sperren(K1) and not speicher.schluessel_sperren("fehlt")
    assert speicher.schluessel_nach_hash("hash-1").gesperrt
    assert not speicher.schluessel_nach_hash("hash-2").gesperrt


def test_geraet_bindet_nur_einmal(speicher):
    speicher.schluessel_anlegen(SCHLUESSEL, "hash-1")
    assert speicher.geraet_binden(K1, "eins") == "eins"
    assert speicher.geraet_binden(K1, "zwei") == "eins"
    assert speicher.schluessel_nach_hash("hash-1").geraet == "eins"


def test_aufnahme_und_bilder(speicher):
    inhalt = {"art": "kasten", "standort": {"kasten": "K01", "raum": "Üöß ☃"}}
    neu = speicher.aufnahme_anlegen("probe-a", K1, inhalt)
    assert neu == Aufnahme(K1, inhalt)
    assert speicher.aufnahme_anlegen("probe-a", K1, {"art": "buch"}) == neu
    assert speicher.aufnahme("probe-a", K1) == neu
    assert speicher.aufnahme("probe-b", K1) is None

    zwei, eins = Bild(K2, K1, "b" * 64, "png"), Bild(K1, K1, "a" * 64, "jpg")
    assert speicher.bild_anlegen("probe-a", zwei) == zwei
    assert speicher.bild_anlegen("probe-a", eins) == eins
    assert speicher.bild_anlegen("probe-a", replace(eins, sha256="c" * 64)) == eins
    assert speicher.bild("probe-a", K1) == eins and speicher.bild("probe-b", K1) is None
    assert speicher.bilder("probe-a", K1) == [eins, zwei]
    assert speicher.bilder("probe-b", K1) == []


def test_abschluss(speicher):
    speicher.aufnahme_anlegen("probe-a", K1, {})
    gemerkt = speicher.abschluss_vormerken("probe-a", K1, {"anzahl": 1})
    assert gemerkt.abschluss == {"anzahl": 1} and not gemerkt.fertig
    assert speicher.abschluss_vormerken("probe-a", K1, {"anzahl": 2}) == gemerkt
    speicher.abschluss_fertig("probe-a", K1)
    speicher.abschluss_fertig("probe-a", K1)
    assert speicher.aufnahme("probe-a", K1) == replace(gemerkt, fertig=True)


def test_nachfotos(speicher):
    """Abgeschlossene Aufnahmen zu einem erfassten Buch, je Sammlung."""
    nachscan = {"art": "buch", "exemplar": K1}
    for sammlung, aufnahme, inhalt, fertig in (
            ("probe-a", "n2", nachscan, True), ("probe-a", "n1", nachscan, True),
            ("probe-a", "offen", nachscan, False), ("probe-a", "kasten", {"art": "kasten"}, True),
            ("probe-b", "n3", nachscan, True)):
        speicher.aufnahme_anlegen(sammlung, aufnahme, inhalt)
        if fertig:
            speicher.abschluss_vormerken(sammlung, aufnahme, {"anzahl": 1})
            speicher.abschluss_fertig(sammlung, aufnahme)
    # Nur vorgemerkt: Die Abschlussdatei liegt nicht, die Pipeline sieht die Aufnahme nie
    speicher.aufnahme_anlegen("probe-a", "halb", nachscan)
    speicher.abschluss_vormerken("probe-a", "halb", {"anzahl": 1})
    assert speicher.nachfotos("probe-a") == [("n1", K1), ("n2", K1)]


def test_ereignisse(speicher):
    zwei = Ereignis(K2, {"art": "vorgemerkt", "daten": {"x": 0.5}}, "2030-01-01T12:00:00Z")
    eins = Ereignis(K1, {"art": "status_geaendert"}, "2030-01-01T12:00:00Z")
    assert speicher.ereignis_anlegen("probe-a", zwei) == (zwei, True)
    assert speicher.ereignis_anlegen("probe-a", eins) == (eins, True)
    assert speicher.ereignis_anlegen("probe-a", eins) == (eins, False)
    anders = replace(eins, inhalt={"art": "freigegeben"})
    assert speicher.ereignis_anlegen("probe-a", anders) == (eins, False)
    assert speicher.ereignis("probe-a", K1) == eins
    assert speicher.ereignis("probe-b", K1) is None
    assert speicher.ereignisse("probe-a", ["status_geaendert", "vorgemerkt"]) == [eins, zwei]
    assert speicher.ereignisse("probe-a", ["vorgemerkt"]) == [zwei]
    assert speicher.ereignisse("probe-b", ["vorgemerkt"]) == []


@pytest.mark.dienste
def test_migration_ist_wiederholbar(postgres_schema):
    from kolophon_server.speicher.postgres import SpeicherInPostgres

    speicher = SpeicherInPostgres(postgres_schema)
    assert speicher.ausstehende()
    assert speicher.migriere()
    speicher.sammlung_anlegen(A)
    assert speicher.migriere() == [] and speicher.ausstehende() == []
    assert speicher.sammlungen() == [A]


@pytest.mark.dienste
def test_ein_buendel_ist_eine_verbindung_und_schreibt_sofort(postgres_schema, monkeypatch):
    import psycopg

    from kolophon_server.speicher.postgres import SpeicherInPostgres

    speicher, anderer = SpeicherInPostgres(postgres_schema), SpeicherInPostgres(postgres_schema)
    speicher.migriere()
    speicher.sammlung_anlegen(A)
    echt, verbindungen = psycopg.connect, []

    def zaehle(*argumente, **mehr):
        verbindungen.append(1)
        return echt(*argumente, **mehr)

    monkeypatch.setattr(psycopg, "connect", zaehle)
    ereignis = Ereignis(K1, {"art": "freigegeben"}, "2030-01-01T12:00:00Z")
    with speicher.buendel():
        assert speicher.ereignis_anlegen("probe-a", ereignis) == (ereignis, True)
        assert speicher.ereignis("probe-a", K1) == ereignis
        assert speicher.ereignisse("probe-a", ["freigegeben"]) == [ereignis]
        assert len(verbindungen) == 1
        # Schon für andere sichtbar: Ein Abbruch danach verliert nichts
        assert anderer.ereignis("probe-a", K1) == ereignis
    speicher.sammlungen()
    assert len(verbindungen) == 3


@pytest.mark.dienste
def test_gleichzeitige_anfragen_gegen_postgresql(postgres_schema, tmp_path):
    """Echte Gleichzeitigkeit: Jede Kennung zählt einmal, und nur einer gewinnt."""
    from concurrent.futures import ThreadPoolExecutor

    from kolophon_server import verwaltung
    from kolophon_server.ablage import Ablage
    from kolophon_server.app import create_app
    from kolophon_server.dienste import Dienste
    from kolophon_server.einstellungen import Einstellungen
    from kolophon_server.speicher.postgres import SpeicherInPostgres

    speicher = SpeicherInPostgres(postgres_schema)
    speicher.migriere()
    ablage = Ablage(tmp_path)
    verwaltung.lege_sammlung_an(speicher, ablage, "probe-a", "A", "bibliothek")
    schluessel = verwaltung.erzeuge_schluessel(speicher, "probe-a", "Test", NUN).klartext
    app = create_app(Dienste(speicher=speicher, ablage=ablage, tabellen=None,
                             pipeline=PipelineAttrappe(), grenzen=GRENZEN,
                             einstellungen=Einstellungen(), uhr=lambda: NUN),
                     anmeldung="geraeteschluessel")

    api = Api(app, schluessel)

    def zugleich(anfragen):
        # Ein Client, eine Ereignisschleife für alle, wie im Webserver
        with api.client, ThreadPoolExecutor(len(anfragen)) as faeden:
            return list(faeden.map(lambda a: a(api), anfragen))

    def anlegen(art):
        return lambda api: api.post("/v1/captures", json=daten.aufnahme(art=art))

    antworten = zugleich([anlegen("kasten")] * 4 + [anlegen("buch")] * 4)
    stati = sorted(a.status_code for a in antworten)
    assert set(stati) <= {200, 201, 409} and stati.count(409) == 4
    art = speicher.aufnahme("probe-a", daten.kennung("aufnahme")).inhalt["art"]

    def bild(nummer):
        return lambda api: lege_bild_hoch(api, nummer, name="bild1")

    antworten = zugleich([bild(1), bild(2)] * 4)
    assert sorted(a.status_code for a in antworten).count(409) == 4, art
    assert len(speicher.bilder("probe-a", daten.kennung("aufnahme"))) == 1

    def ereignis(wert):
        e = daten.ereignis("status_geaendert", name="eins", exemplar=daten.kennung("e1"),
                           status=wert)
        return lambda api: api.post("/v1/events", json={"ereignisse": [e]})

    antworten = zugleich([ereignis("vorhanden")] * 4 + [ereignis("abgegeben")] * 4)
    ergebnisse = sorted(a.json()["ergebnisse"][0]["ergebnis"] for a in antworten)
    assert ergebnisse == ["abgelehnt"] * 4 + ["angenommen"] + ["bekannt"] * 3


# --- Migrieren mit Daten: erst sichern (docs/architektur.md) ---

def _neue_migration(speicher, monkeypatch, tmp_path):
    if isinstance(speicher, SpeicherImSpeicher):
        speicher.offen = ["0002_test.sql"]
        return
    from kolophon_server.speicher import postgres

    ordner = tmp_path / "migrationen"
    shutil.copytree(postgres.MIGRATIONEN, ordner)
    (ordner / "0002_test.sql").write_text("ALTER TABLE sammlungen ADD COLUMN notiz text;")
    monkeypatch.setattr(postgres, "MIGRATIONEN", ordner)


@pytest.mark.parametrize("daten", [
    lambda s: s.aufnahme_anlegen("probe-a", K1, {}),
    lambda s: s.ereignis_anlegen("probe-a", Ereignis(K1, {"art": "vorgemerkt"}, "2030-01-01T12:00:00Z")),
], ids=["aufnahme", "ereignis"])
def test_mit_daten_migriert_nur_wer_gesichert_hat(speicher, monkeypatch, tmp_path, daten):
    _neue_migration(speicher, monkeypatch, tmp_path)
    daten(speicher)
    with pytest.raises(DatenVorhanden):
        speicher.migriere(nur_ohne_daten=True)
    assert speicher.ausstehende() == ["0002_test.sql"]
    assert speicher.migriere() == ["0002_test.sql"]  # so ruft es, wer gesichert hat
    assert speicher.migriere(nur_ohne_daten=True) == []  # nichts steht an


def test_ohne_daten_migriert_auch_der_server(speicher, monkeypatch, tmp_path):
    _neue_migration(speicher, monkeypatch, tmp_path)
    assert speicher.migriere(nur_ohne_daten=True) == ["0002_test.sql"]


@pytest.mark.dienste
def test_zwischen_pruefung_und_migration_kommen_keine_daten_dazu(postgres_schema, monkeypatch, tmp_path):
    import psycopg

    from kolophon_server.speicher import postgres

    speicher = postgres.SpeicherInPostgres(postgres_schema)
    speicher.migriere()
    speicher.sammlung_anlegen(A)
    _neue_migration(speicher, monkeypatch, tmp_path)
    echt = postgres.wende_an

    def wende_an(db, namen):
        with psycopg.connect(postgres_schema, autocommit=True) as anderer:
            anderer.execute("SET lock_timeout = '1s'")
            with pytest.raises(psycopg.errors.LockNotAvailable):
                anderer.execute("INSERT INTO ereignisse (sammlung, kennung, art, inhalt, empfangen) "
                                "VALUES ('probe-a', 'k', 'x', '{}', 'x')")
        echt(db, namen)

    monkeypatch.setattr(postgres, "wende_an", wende_an)
    assert speicher.migriere(nur_ohne_daten=True) == ["0002_test.sql"]
