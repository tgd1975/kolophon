"""Nur über den Vertrag, und der Geräteschlüssel bleibt, wo er hingehört."""
import http.server
import threading

import pytest

import nachgestellt
from kolophon_serienscan.server import NichtErreichbar, Server, ServerFehler, adresse, transport


def klient(fern, schluessel=nachgestellt.SCHLUESSEL):
    return Server("http://127.0.0.1:8000", schluessel, fern.sende)


def test_liest_alle_seiten():
    fern = nachgestellt.Server([nachgestellt.exemplar(n) for n in range(5)])
    assert [e["kennung"] for e in klient(fern).aenderungen()] == [
        nachgestellt.kennung(n) for n in range(5)]
    assert klient(fern).info()["sammlung"]["kennung"] == "probe"


def test_ein_falscher_schluessel_ist_ein_fehler_ohne_den_schluessel():
    with pytest.raises(ServerFehler) as fehler:
        klient(nachgestellt.Server(), "ganz-falsch-und-geheim").info()
    assert fehler.value.status == 401
    assert "geheim" not in str(fehler.value) + repr(klient(nachgestellt.Server(), "ganz-falsch-und-geheim"))


@pytest.mark.parametrize("wert", [
    "http://127.0.0.1:8000", "http://localhost:8000/api/", "https://beispiel.invalid/api"])
def test_erlaubte_adressen(wert):
    assert adresse(wert) == wert.rstrip("/")


@pytest.mark.parametrize("wert", [
    "http://beispiel.invalid", "ftp://127.0.0.1", "127.0.0.1:8000", "https://nutzer:wort@beispiel.invalid",
    "https://beispiel.invalid/?a=1", "https://beispiel.invalid/#x"])
def test_ohne_verschluesselung_nur_am_eigenen_rechner(wert):
    with pytest.raises(ValueError):
        adresse(wert)


class _Weiter(http.server.BaseHTTPRequestHandler):
    gesehen: list = []

    def do_GET(self):
        type(self).gesehen.append(self.path)
        self.send_response(302)
        self.send_header("Location", "/woanders")
        self.end_headers()

    def log_message(self, *args):
        pass


def test_einer_weiterleitung_folgt_der_klient_nicht(monkeypatch):
    """Sonst trüge er den Geräteschlüssel dorthin."""
    monkeypatch.undo()  # dieser eine Test braucht den eigenen Rechner
    dienst = http.server.HTTPServer(("127.0.0.1", 0), _Weiter)
    threading.Thread(target=dienst.serve_forever, daemon=True).start()
    try:
        status = transport(5)("GET", f"http://127.0.0.1:{dienst.server_port}/v1/info", {})[0]
    finally:
        dienst.shutdown()
    assert (status, _Weiter.gesehen) == (302, ["/v1/info"])


def test_nicht_erreichbar(monkeypatch):
    def zu(*args, **kwargs):
        raise ConnectionRefusedError

    monkeypatch.setattr("socket.socket.connect", zu)
    monkeypatch.setattr("socket.create_connection", zu)
    with pytest.raises(NichtErreichbar):
        transport(1)("GET", "http://127.0.0.1:9/v1/info", {})
