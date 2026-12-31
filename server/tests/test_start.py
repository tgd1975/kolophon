"""Ohne ausdrückliche Art der Anmeldung startet nichts; nach außen nur mit TLS."""
import logging

import pytest

from kolophon_server import cli
from kolophon_server.app import create_app


@pytest.mark.parametrize("anmeldung", [None, "", "keine", "ohne", "Geraeteschluessel"])
def test_app_ohne_gueltige_anmeldung_entsteht_nicht(welt, anmeldung):
    with pytest.raises(ValueError):
        create_app(welt.dienste, anmeldung=anmeldung)


def test_app_verlangt_die_angabe(welt):
    with pytest.raises(TypeError):
        create_app(welt.dienste)


@pytest.fixture
def start(monkeypatch, welt, tmp_path):
    """Ruft `kolophon-server start` auf und merkt, womit uvicorn gestartet worden wäre."""
    gestartet = []
    monkeypatch.delenv("KOLOPHON_ANMELDUNG", raising=False)
    monkeypatch.setattr(cli, "baue_dienste", lambda args: welt.dienste)
    monkeypatch.setattr(cli, "bereite_start_vor", lambda dienste: None)
    monkeypatch.setattr(cli.uvicorn, "run", lambda app, **k: gestartet.append(k))
    for name in ("z.pem", "s.pem"):
        (tmp_path / name).write_text("x")

    def rufe(*argumente):
        try:
            return cli.main(["start", *argumente]), gestartet
        except SystemExit as ende:
            return ende.code, gestartet

    rufe.tls = ["--tls-zertifikat", str(tmp_path / "z.pem"),
                "--tls-schluessel", str(tmp_path / "s.pem")]
    return rufe


def test_ohne_angabe_startet_nichts(start, monkeypatch):
    code, gestartet = start()
    assert code and not gestartet
    monkeypatch.setenv("KOLOPHON_ANMELDUNG", "")
    code, gestartet = start()
    assert code and not gestartet
    code, gestartet = start("--anmeldung", "keine")
    assert code and not gestartet


def test_vorgabe_ist_nur_der_eigene_rechner(start, caplog):
    caplog.set_level(logging.INFO, logger="kolophon_server")
    code, gestartet = start("--anmeldung", "geraeteschluessel")
    assert not code
    assert gestartet[0]["host"] == "127.0.0.1"
    assert gestartet[0]["access_log"] is False  # Zugriffsprotokoll mit Pfaden und Werten: nein
    assert gestartet[0]["server_header"] is False
    assert gestartet[0]["proxy_headers"] is False
    assert not gestartet[0].get("ssl_certfile")
    assert "auf 127.0.0.1, Port 8000, ohne TLS" in caplog.text


def test_mit_dem_server_endet_auch_der_lauf(start, monkeypatch, welt):
    """Der Lauf hat eine eigene Prozessgruppe: Strg+C am Server erreicht ihn nicht von selbst."""
    abgebrochen = []
    monkeypatch.setattr(welt.dienste.pipeline, "abbrechen", lambda: abgebrochen.append(1))

    def strg_c(app, **k):
        raise KeyboardInterrupt

    monkeypatch.setattr(cli.uvicorn, "run", strg_c)
    with pytest.raises(KeyboardInterrupt):
        start("--anmeldung", "geraeteschluessel")
    assert abgebrochen


def test_angabe_auch_aus_der_umgebung(start, monkeypatch):
    monkeypatch.setenv("KOLOPHON_ANMELDUNG", "geraeteschluessel")
    code, gestartet = start()
    assert not code and len(gestartet) == 1


@pytest.mark.parametrize("adresse", ["0.0.0.0", "::", "192.0.2.1", "rechner.invalid"])
def test_andere_adresse_nur_mit_tls(start, adresse):
    code, gestartet = start("--anmeldung", "geraeteschluessel", "--adresse", adresse)
    assert code and not gestartet
    code, gestartet = start("--anmeldung", "geraeteschluessel", "--adresse", adresse, *start.tls[:2])
    assert code and not gestartet
    code, gestartet = start("--anmeldung", "geraeteschluessel", "--adresse", adresse, *start.tls)
    assert not code and gestartet[0]["host"] == adresse
    assert gestartet[0]["ssl_certfile"] == start.tls[1]
    assert gestartet[0]["ssl_keyfile"] == start.tls[3]


def test_fehlende_zertifikatsdatei(start, tmp_path):
    code, gestartet = start("--anmeldung", "geraeteschluessel", "--adresse", "0.0.0.0",
                            "--tls-zertifikat", str(tmp_path / "fehlt"),
                            "--tls-schluessel", start.tls[3])
    assert code and not gestartet


@pytest.mark.parametrize("adresse", ["127.0.0.1", "::1", "localhost"])
def test_eigener_rechner_ohne_tls(start, adresse):
    code, gestartet = start("--anmeldung", "geraeteschluessel", "--adresse", adresse)
    assert not code and gestartet
