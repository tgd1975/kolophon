"""Der Geräteschlüssel: aus der Umgebung oder einer Datei nur für einen selbst, nie als Argument."""
import signal
import subprocess
import sys

import pytest

from conftest import WURZEL
from kolophon_serienscan import einstellungen
from kolophon_serienscan.cli import main, parser, schlussmeldung
from kolophon_serienscan.warteschlange import Belegt, sperre


def datei(tmp_path, inhalt="geheim-123\n", rechte=0o600):
    pfad = tmp_path / "schluessel"
    pfad.write_text(inhalt)
    pfad.chmod(rechte)
    return pfad


def test_aus_der_datei(tmp_path):
    assert einstellungen.schluessel(datei(tmp_path), {}) == "geheim-123"


def test_die_umgebung_geht_vor_und_wird_geleert(tmp_path):
    umgebung = {einstellungen.SCHLUESSEL_VARIABLE: "aus-der-umgebung"}
    assert einstellungen.schluessel(datei(tmp_path), umgebung) == "aus-der-umgebung"
    assert umgebung == {}  # der Browser, den das Programm startet, erbt ihn nicht


@pytest.mark.parametrize("rechte", [0o640, 0o604, 0o660])
def test_eine_datei_die_andere_lesen_koennen_wird_abgelehnt(tmp_path, rechte):
    with pytest.raises(einstellungen.Fehlt) as fehler:
        einstellungen.schluessel(datei(tmp_path, rechte=rechte), {})
    assert "chmod 600" in str(fehler.value) and "geheim" not in str(fehler.value)


@pytest.mark.parametrize("inhalt", ["", "\n", "zwei\nzeilen", "mit leerzeichen", "umlaut-ä"])
def test_kein_brauchbarer_schluessel(tmp_path, inhalt):
    with pytest.raises(einstellungen.Fehlt):
        einstellungen.schluessel(datei(tmp_path, inhalt), {})


def test_ohne_datei(tmp_path):
    with pytest.raises(einstellungen.Fehlt):
        einstellungen.schluessel(tmp_path / "fehlt", {})


def test_es_gibt_keine_option_fuer_den_schluessel_selbst():
    optionen = [o for a in parser()._actions for o in a.option_strings]
    assert "--schluesseldatei" in optionen
    assert not {"--schluessel", "--geraeteschluessel", "--token"} & set(optionen)


def test_die_daten_liegen_unter_data():
    assert parser().parse_args([]).daten == WURZEL / "data" / "serienscan"


def test_die_konfiguration_ist_vollstaendig():
    werte = einstellungen.konfiguration()
    assert werte["fenster"]["kern"] == [720, 400] and werte["kataloge"]["reihenfolge"]


@pytest.mark.parametrize("ordner", ["", "serienscan/warteschlange", "docs", "data/../core"])
def test_im_repository_liegen_die_daten_nur_unter_data(ordner, capsys):
    """Sonst stünde Bestand in Dateien, die Git nicht ausschließt."""
    assert main(["--daten", str(WURZEL / ordner)]) == 1
    assert "data/" in capsys.readouterr().err
    assert not (WURZEL / ordner / "sperre").exists()


@pytest.mark.parametrize("ordner", [WURZEL / "data", WURZEL / "data" / "anderswo"])
def test_unter_data_und_ausserhalb_ist_erlaubt(ordner, tmp_path):
    assert einstellungen.daten_erlaubt(ordner) and einstellungen.daten_erlaubt(tmp_path)


HALTEN = """
import sys, time
from pathlib import Path
from kolophon_serienscan.warteschlange import sperre
halter = sperre(Path(sys.argv[1]))
print("belegt", flush=True)
time.sleep(60)
"""


def test_zwei_laeufe_zugleich_gibt_es_nicht_ein_absturz_sperrt_nicht(tmp_path):
    anderer = subprocess.Popen([sys.executable, "-c", HALTEN, str(tmp_path)], stdout=subprocess.PIPE, text=True)
    try:
        assert anderer.stdout.readline() == "belegt\n"
        with pytest.raises(Belegt):
            sperre(tmp_path)
    finally:
        anderer.send_signal(signal.SIGKILL)  # wie ein Absturz: nichts wird aufgeräumt
        anderer.wait()
    with sperre(tmp_path):
        assert (tmp_path / "sperre").exists()


def test_die_schlussmeldung_nennt_alles_wartende():
    assert schlussmeldung({"wartend": 0, "zweifel": 0, "fremd": 0}) == []
    eins = " ".join(schlussmeldung({"wartend": 1, "zweifel": 1, "fremd": 1}))
    assert "1 Eingabe wartet" in eins and "1 Zweifel ist offen" in eins and "1 Eintrag" in eins
    zwei = " ".join(schlussmeldung({"wartend": 2, "zweifel": 3, "fremd": 4}))
    assert "2 Eingaben warten" in zwei and "3 Zweifel sind offen" in zwei and "4 Einträge" in zwei
