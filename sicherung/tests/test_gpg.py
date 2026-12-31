"""Nur eine Datei mit Passwort ist eine Sicherung, und gpg arbeitet in einem eigenen, leeren Ordner."""
import subprocess
import tempfile
from pathlib import Path

import pytest

from conftest import PASSWORT
from kolophon_sicherung import gpg
from kolophon_sicherung.fehler import Abgelehnt
from test_wiederherstellen import unberuehrt, zurueck

EMPFAENGER = "wegwerf@example.invalid"


def _gpg(*argumente, **lauf):
    return subprocess.run(["gpg", "--batch", "--no-tty", "--pinentry-mode", "loopback", *argumente],
                          check=True, capture_output=True, **lauf)


@pytest.fixture
def klartext(quelle) -> bytes:
    """Der Inhalt einer echten Sicherung."""
    with gpg.entschluesseln(quelle.sichere(), PASSWORT) as strom:
        return strom.read()


@pytest.mark.parametrize("auch_mit_passwort", [False, True], ids=["nur_schluessel", "beides"])
def test_eine_datei_fuer_den_eigenen_schluessel_ist_keine_sicherung(
        klartext, neu, tmp_path, auch_mit_passwort):
    """Wer den öffentlichen Schlüssel des Besitzers hat, könnte sonst einen Bestand unterschieben."""
    _gpg("--passphrase", "", "--quick-generate-key", f"Wegwerf <{EMPFAENGER}>")
    datei = tmp_path / "untergeschoben.sicherung.gpg"
    dazu = ["--symmetric", "--passphrase", PASSWORT] if auch_mit_passwort else []
    _gpg("--trust-model", "always", "--recipient", EMPFAENGER, "--output", str(datei), *dazu,
         "--encrypt", input=klartext)
    with pytest.raises(Abgelehnt, match="öffentlichen Schlüssel"):
        zurueck(neu, datei)
    assert unberuehrt(neu)


@pytest.fixture
def kurz(monkeypatch):
    with tempfile.TemporaryDirectory(prefix="kt-") as ordner:
        monkeypatch.setattr(tempfile, "tempdir", ordner)
        yield Path(ordner)


def _agenten(ordner: Path) -> list[str]:
    lauf = subprocess.run(["ps", "-eo", "args"], capture_output=True, text=True)
    return [z for z in lauf.stdout.splitlines() if z.startswith("gpg-agent") and str(ordner) in z]


def test_gpg_hinterlaesst_weder_ordner_noch_agent(kurz, tmp_path):
    datei = tmp_path / "a.gpg"
    with open(datei, "wb") as ausgabe, gpg.verschluesseln(ausgabe, PASSWORT) as strom:
        strom.write(b"erfunden")
    with gpg.entschluesseln(datei, PASSWORT) as strom:
        assert strom.read() == b"erfunden"
    assert list(kurz.iterdir()) == [] and _agenten(kurz) == []


def test_auch_ein_abbruch_hinterlaesst_nichts(kurz, tmp_path):
    with open(tmp_path / "a.gpg", "wb") as ausgabe:
        with pytest.raises(KeyboardInterrupt):
            with gpg.verschluesseln(ausgabe, PASSWORT) as strom:
                strom.write(b"erfunden")
                raise KeyboardInterrupt
    assert list(kurz.iterdir()) == [] and _agenten(kurz) == []


def test_gpg_nimmt_nicht_den_ordner_des_benutzers(kurz, tmp_path, monkeypatch):
    echt, befehle = subprocess.Popen, []
    monkeypatch.setattr(gpg.subprocess, "Popen", lambda b, **kw: befehle.append(b) or echt(b, **kw))
    with open(tmp_path / "a.gpg", "wb") as ausgabe, gpg.verschluesseln(ausgabe, PASSWORT) as strom:
        strom.write(b"x")
    heim = befehle[0][befehle[0].index("--homedir") + 1]
    assert Path(heim).parent == kurz
