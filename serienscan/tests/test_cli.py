"""Der Geräteschlüssel: aus der Umgebung oder einer Datei nur für einen selbst, nie als Argument."""
import pytest

from conftest import WURZEL
from kolophon_serienscan import einstellungen
from kolophon_serienscan.cli import parser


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
