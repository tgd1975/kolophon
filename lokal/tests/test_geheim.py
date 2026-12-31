"""Geheimnisdateien: Rechte, Abbruch beim Schreiben, unbrauchbarer Inhalt."""
import os
import stat

import pytest

from kolophon_lokal import geheim


def _rechte(pfad):
    return stat.S_IMODE(pfad.stat().st_mode)


def test_entsteht_einmal_und_nur_fuer_den_aufrufer(tmp_path):
    datei = tmp_path / "neu" / "probe.token"
    erstes = geheim.stelle_bereit(datei)
    assert len(erstes) > geheim.MINDESTLAENGE and geheim.stelle_bereit(datei) == erstes
    assert _rechte(datei) == 0o600 and _rechte(datei.parent) == 0o700


def test_zu_offene_rechte_werden_eingeschraenkt(tmp_path):
    datei = tmp_path / "probe.token"
    datei.write_text("kuenstlicher-inhalt-fuer-den-test")
    datei.chmod(0o644)
    geheim.stelle_bereit(datei)
    assert _rechte(datei) == 0o600


@pytest.mark.parametrize("inhalt", ["", "\n", "kurz"])
def test_leeres_oder_zu_kurzes_wird_abgelehnt(tmp_path, inhalt):
    datei = tmp_path / "probe.token"
    datei.write_text(inhalt)
    with pytest.raises(ValueError, match="probe.token"):
        geheim.stelle_bereit(datei)


def test_abbruch_beim_schreiben_hinterlaesst_kein_geheimnis(tmp_path, monkeypatch):
    def bricht_ab(*_):
        raise OSError("Platte voll")

    monkeypatch.setattr(os, "fchmod", bricht_ab)
    datei = tmp_path / "probe.token"
    with pytest.raises(OSError, match="Platte voll"):
        geheim.stelle_bereit(datei)
    assert not datei.exists()
