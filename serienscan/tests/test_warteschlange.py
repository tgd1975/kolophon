"""Was bestätigt ist, steht sofort auf der Platte und geht bei keinem Abbruch verloren."""
import stat

import pytest

from kolophon_serienscan import warteschlange
from kolophon_serienscan.warteschlange import Warteschlange


def eintrag(n, **mehr):
    return {"kennung": f"00000000-0000-4000-8000-{n:012}", "angelegt": f"2027-01-01T10:00:0{n}Z", **mehr}


def test_ein_neuer_lauf_findet_alles_wieder(tmp_path):
    erste = Warteschlange(tmp_path / "daten")
    erste.lege(eintrag(2))
    erste.lege(eintrag(1))
    erste.lege(eintrag(2, isbn="9783000000003"))
    zweite = Warteschlange(tmp_path / "daten")
    assert [e["kennung"][-1] for e in zweite.offen()] == ["1", "2"]
    assert zweite.offen()[1]["isbn"] == "9783000000003"


def test_gesendetes_und_abgelehntes_ist_nicht_mehr_offen(tmp_path):
    w = Warteschlange(tmp_path)
    w.lege(eintrag(1))
    w.lege(eintrag(2))
    w.erledigt(eintrag(1)["kennung"])
    w.erledigt(eintrag(2)["kennung"], abgelehnt=True)
    assert w.offen() == []
    assert [e["kennung"][-1] for e in w.gesendet()] == ["1"]
    assert [e["kennung"][-1] for e in w.abgelehnt()] == ["2"]
    w.vergiss(eintrag(1)["kennung"])
    assert w.gesendet() == []


def test_halb_geschriebenes_stoert_nicht_und_bleibt_liegen(tmp_path):
    w = Warteschlange(tmp_path)
    w.lege(eintrag(1))
    (tmp_path / "offen" / "kaputt.json").write_text('{"kennung": ')
    (tmp_path / "offen" / "halb.json.neu").write_text("{")
    assert len(w.offen()) == 1
    assert (tmp_path / "offen" / "kaputt.json").exists()


def test_nur_der_eigene_benutzer_liest(tmp_path):
    w = Warteschlange(tmp_path / "daten")
    w.lege(eintrag(1))
    for pfad in [tmp_path / "daten", *(tmp_path / "daten").rglob("*")]:
        assert stat.S_IMODE(pfad.stat().st_mode) & 0o077 == 0, pfad


def test_die_geraetekennung_bleibt(tmp_path):
    assert Warteschlange(tmp_path).geraet() == Warteschlange(tmp_path).geraet()
    assert len(Warteschlange(tmp_path).geraet()) == 36


def test_einstellungen(tmp_path):
    w = Warteschlange(tmp_path)
    assert w.gemerkt("schaerfe") is None
    w.merke("schaerfe", 60)
    w.merke("spiegeln", 1)
    assert (Warteschlange(tmp_path).gemerkt("schaerfe"), w.gemerkt("spiegeln")) == (60, 1)


def test_ein_abbruch_beim_schreiben_laesst_den_alten_eintrag(tmp_path, monkeypatch):
    schlange = Warteschlange(tmp_path)
    schlange.lege(eintrag(1, isbn="9783000000003"))

    def weg(*args):
        raise KeyboardInterrupt

    monkeypatch.setattr(warteschlange.os, "fsync", weg)
    with pytest.raises(KeyboardInterrupt):
        schlange.lege(eintrag(1, isbn="9783000000010", viel="x" * 99999))
    assert [e["isbn"] for e in Warteschlange(tmp_path).offen()] == ["9783000000003"]
