import json
import os
import stat

import pytest

from kolophon_lokal import docker, postgres, unity_catalog


def _paare(befehl, schalter):
    return [befehl[i + 1] for i, a in enumerate(befehl) if a == schalter]


@pytest.fixture
def befehle(e):
    unity_catalog.bereite_vor(e)
    postgres.bereite_vor(e)
    return unity_catalog.beschreibung(e, e.cache / "jars"), postgres.beschreibung(e)


def test_ports_nur_an_127_0_0_1(e, befehle):
    uc, pg = befehle
    assert _paare(uc.befehl(), "-p") == [f"127.0.0.1:{e.uc_port}:{e.uc_port}"]
    assert _paare(pg.befehl(), "-p") == [f"127.0.0.1:{e.pg_port}:5432"]
    for dienst in befehle:
        assert "--publish-all" not in dienst.befehl() and "-P" not in dienst.befehl()
        assert "host" not in _paare(dienst.befehl(), "--network")


def test_namen_netz_benutzer_und_kennzeichen(e, befehle):
    for dienst, name in zip(befehle, ["unitycatalog", "postgres"]):
        b = dienst.befehl()
        assert _paare(b, "--name") == [f"kolophon-test-{name}"]
        assert _paare(b, "--network") == ["kolophon-test-netz"]
        assert _paare(b, "--user") == [f"{os.getuid()}:{os.getgid()}"]
        assert f"kolophon.wurzel={e.wurzel}" in _paare(b, "--label")
        assert _paare(b, "--pull") == ["never"]


def test_unity_catalog_jars_nur_lesend_daten_unter_gleichem_pfad(e, befehle):
    einbindungen = _paare(befehle[0].befehl(), "-v")
    assert f"{e.cache / 'jars'}:/jars:ro" in einbindungen
    assert f"{e.uc_ordner}:{e.uc_ordner}" in einbindungen
    assert f"{e.tabellen}:{e.tabellen}" in einbindungen
    conf = (e.uc_ordner / "etc/conf/server.properties").read_text()
    assert "server.managed-table.enabled=true" in conf
    assert f"storage-root.tables={e.tabellen.as_uri()}" in conf


def test_postgres_passwort_zufaellig_geschuetzt_und_nicht_im_befehl(e, befehle):
    passwort = e.pg_passwortdatei.read_text()
    assert len(passwort) >= 32
    for datei in (e.pg_passwortdatei, e.pgpassdatei):
        assert stat.S_IMODE(datei.stat().st_mode) == 0o600
    assert passwort not in " ".join(befehle[1].befehl())
    assert e.pgpassdatei.read_text() == f"127.0.0.1:{e.pg_port}:{e.pg_datenbank}:{e.pg_benutzer}:{passwort}\n"
    postgres.bereite_vor(e)
    assert e.pg_passwortdatei.read_text() == passwort, "zweiter Start ändert das Passwort nicht"


def test_fehlendes_passwort_zu_vorhandener_datenbank_wird_nicht_ersetzt(e):
    e.pg_ordner.mkdir(parents=True)
    (e.pg_ordner / "PG_VERSION").write_text("17")
    with pytest.raises(postgres.PostgresFehler, match="Passwort"):
        postgres.bereite_vor(e)
    assert not e.pg_passwortdatei.exists()


def _inspect(wurzel, laeuft=True, umgebung="test", image="x", bindungen=None):
    labels = {"kolophon.wurzel": str(wurzel), "kolophon.umgebung": umgebung}
    return json.dumps([{"Config": {"Labels": labels, "Image": image}, "State": {"Running": laeuft},
                        "HostConfig": {"PortBindings": bindungen or {}}}])


@pytest.mark.parametrize("fremd, grund", [
    ({"wurzel": "/woanders"}, "/woanders"),
    ({"umgebung": "echt"}, "echt"),
])
def test_fremder_container_wird_nie_angefasst(e, falscher_docker, fremd, grund):
    name = "kolophon-test-postgres"
    d = falscher_docker({name: _inspect(**{"wurzel": e.wurzel, **fremd})})
    with pytest.raises(docker.FremderContainer, match=grund):
        docker.entferne(name, e.wurzel, "test", d)
    assert [b[:2] for b in d.befehle] == [["container", "inspect"]]


def test_eigener_container_wird_erst_angehalten_dann_entfernt(e, falscher_docker):
    name = "kolophon-test-postgres"
    d = falscher_docker({name: _inspect(e.wurzel)})
    assert docker.entferne(name, e.wurzel, "test", d) is True
    assert [b for b in d.befehle if b[0] in ("stop", "rm")] == [["stop", "-t", "30", name], ["rm", name]]
    assert docker.entferne("kolophon-test-unitycatalog", e.wurzel, "test", d) is False


@pytest.mark.parametrize("abweichung, passt", [
    ({}, True),
    ({"host": "0.0.0.0"}, False),
    ({"host": ""}, False),
    ({"image": "postgres:16-alpine"}, False),
    ({"port": "1"}, False),
])
def test_passend_nur_mit_eigenem_image_und_port_an_127_0_0_1(e, falscher_docker, abweichung, passt):
    dienst = postgres.beschreibung(e)
    stand = {"host": "127.0.0.1", "port": str(e.pg_port), "image": dienst.image, **abweichung}
    bindungen = {"5432/tcp": [{"HostIp": stand["host"], "HostPort": stand["port"]}]}
    d = falscher_docker({dienst.name: _inspect(e.wurzel, image=stand["image"], bindungen=bindungen)})
    assert docker.laeuft_passend(dienst, d) is passt


def test_netz_traegt_datenordner_und_umgebung(e, falscher_docker):
    d = falscher_docker()
    docker.stelle_netz_bereit(e.netz, e.wurzel, "test", d)
    assert d.netze[e.netz] == {"kolophon.wurzel": str(e.wurzel), "kolophon.umgebung": "test"}
    docker.stelle_netz_bereit(e.netz, e.wurzel, "test", d)
    docker.entferne_netz(e.netz, e.wurzel, "test", d)
    assert d.netze == {}
    docker.entferne_netz(e.netz, e.wurzel, "test", d)


@pytest.mark.parametrize("kennzeichen", [
    {},
    {"kolophon.umgebung": "test"},
    {"kolophon.wurzel": "/woanders", "kolophon.umgebung": "test"},
])
def test_fremdes_netz_wird_weder_benutzt_noch_geloescht(e, falscher_docker, kennzeichen):
    d = falscher_docker(netze={e.netz: kennzeichen})
    with pytest.raises(docker.FremdesNetz, match=e.netz):
        docker.stelle_netz_bereit(e.netz, e.wurzel, "test", d)
    docker.entferne_netz(e.netz, e.wurzel, "test", d)
    assert d.netze == {e.netz: kennzeichen}
