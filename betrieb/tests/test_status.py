import dataclasses

import pytest
from kolophon_lokal.dienste import Zustand

from kolophon_betrieb import orte, status, zustand


@pytest.fixture
def lage(inst, quelle, tmp_path):
    inst = dataclasses.replace(inst, aktuell=quelle.commit)
    programm = inst.programm(quelle.commit)
    (programm / "config").mkdir(parents=True)
    (programm / "config" / "ki.toml").write_text('schluessel_variable = "MISTRAL_API_KEY"\n')
    orte.speichere(inst)
    (tmp_path / "konfig").mkdir()
    return inst


def _bericht(inst, systemd, server_pid=None, spark_laeuft=True):
    def zustaende(e):
        return [Zustand("postgres", True, 1), Zustand("spark", spark_laeuft, 2)]

    return status.bericht(inst, systemd, zustaende=zustaende, beschreibung=lambda i, c: f"{c[:7]} vom Testtag",
                          lauscher_pid=lambda port: server_pid, journal=lambda unit: "letzte Zeile im Journal")


def _laufend(inst, systemctl):
    for dienst in ("umgebung", "server"):
        systemctl.aktiv.add(inst.unit(dienst))
    systemctl.werte[inst.unit("server")] = {"MainPID": "42"}
    zustand.melde_bereit(inst)


def test_alles_laeuft(lage, systemd, systemctl, quelle, tmp_path):
    _laufend(lage, systemctl)
    (tmp_path / "konfig" / "mistral.env").write_text("MISTRAL_API_KEY=wert-der-nie-erscheint\n")
    text, rc = _bericht(lage, systemd, server_pid=42)
    assert rc == 0
    assert quelle.commit[:7] in text and "kolophon-probe-server" in text and "18765" in text
    assert "wert-der-nie-erscheint" not in text


def test_ausgefallener_teil_der_umgebung(lage, systemd, systemctl):
    _laufend(lage, systemctl)
    text, rc = _bericht(lage, systemd, server_pid=42, spark_laeuft=False)
    assert rc == 1 and "spark" in text


def test_server_wartet(lage, systemd, systemctl):
    _laufend(lage, systemctl)
    zustand.setze_grund(lage, "server", "Port 18765 ist belegt von x (PID 7).")
    text, rc = _bericht(lage, systemd, server_pid=7)
    assert rc == 1 and "PID 7" in text


def test_gestoppt_ohne_eigenen_grund_zeigt_das_journal(lage, systemd):
    text, rc = _bericht(lage, systemd)
    assert rc == 1 and "letzte Zeile im Journal" in text


def test_fehlender_mistral_schluessel(lage, systemd, monkeypatch):
    monkeypatch.setenv("MISTRAL_API_KEY", "nur-in-dieser-shell")  # der Dienst sieht sie nicht
    text, _ = _bericht(lage, systemd)
    assert "mistral.env" in text and "fehlt" in text
