"""Die Fixtures für Pipeline und Server: wann sie stoppen und was sie in die Umgebung schreiben."""
import os

import pytest

from kolophon_lokal import docker, prozess, pytest_fixtures


@pytest.fixture
def aufrufe(monkeypatch):
    liste = []
    monkeypatch.setattr(pytest_fixtures, "_befehl", lambda e, was: liste.append(was))
    monkeypatch.setattr(prozess, "laufend", lambda datei: None)
    return liste


@pytest.mark.parametrize("lief_schon, erwartet", [(False, ["start", "stop"]), (True, ["start"])])
def test_stoppt_nur_was_sie_selbst_gestartet_hat(e, aufrufe, monkeypatch, lief_schon, erwartet):
    monkeypatch.setattr(docker, "laeuft", lambda name: lief_schon)
    with pytest_fixtures.umgebung_fuer_tests(e):
        assert aufrufe == ["start"]
    assert aufrufe == erwartet


def test_setzt_die_variablen_samt_token_und_stellt_sie_wieder_her(e, aufrufe, monkeypatch):
    monkeypatch.setattr(docker, "laeuft", lambda name: False)
    monkeypatch.setenv("SPARK_REMOTE", "sc://vorher")
    monkeypatch.delenv("SPARK_CONNECT_AUTHENTICATE_TOKEN", raising=False)
    e.konfig.mkdir(parents=True)
    e.spark_tokendatei.write_text("geheimnis-fuer-den-test")
    with pytest_fixtures.umgebung_fuer_tests(e):
        assert os.environ["SPARK_REMOTE"] == e.spark_remote
        assert os.environ["SPARK_CONNECT_AUTHENTICATE_TOKEN"] == "geheimnis-fuer-den-test"
        assert os.environ["KOLOPHON_KATALOG"] == e.katalog
    assert os.environ["SPARK_REMOTE"] == "sc://vorher"
    assert "SPARK_CONNECT_AUTHENTICATE_TOKEN" not in os.environ
