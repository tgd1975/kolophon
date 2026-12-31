"""Der Anschluss für die eigenen Daten: dieselben Erwartungen an den nachgestellten und
an PostgreSQL."""
import uuid
from dataclasses import replace

import pytest

from nachgestellt import SpeicherImSpeicher

from kolophon_server.speicher import Aufnahme, Bild, Ereignis, Sammlung, Schluessel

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


def test_ereignisse(speicher):
    zwei = Ereignis(K2, {"art": "vorgemerkt", "daten": {"x": 0.5}}, "2030-01-01T12:00:00Z")
    eins = Ereignis(K1, {"art": "status_geaendert"}, "2030-01-01T12:00:00Z")
    assert speicher.ereignis_anlegen("probe-a", zwei) == zwei
    assert speicher.ereignis_anlegen("probe-a", eins) == eins
    anders = replace(eins, inhalt={"art": "freigegeben"})
    assert speicher.ereignis_anlegen("probe-a", anders) == eins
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
