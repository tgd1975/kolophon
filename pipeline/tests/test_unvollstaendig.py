"""Eine angefangene Wiederherstellung (sicherung/): Auf ihr läuft nichts."""
import threading

import pytest

from kolophon_pipeline import cli
from kolophon_pipeline.ablage import UNVOLLSTAENDIG, Unvollstaendig


def test_mit_der_marke_laeuft_nichts_und_es_entsteht_nichts(welt):
    marke = welt.ablage.ordner(welt.sammlung) / UNVOLLSTAENDIG
    welt.lege_ab()
    marke.write_text("")
    with pytest.raises(Unvollstaendig):
        welt.lauf()
    assert welt.speicher.daten == {} and welt.ablage.stand_lesen(welt.sammlung) is None
    marke.unlink()
    welt.lauf()
    assert welt.ablage.stand_lesen(welt.sammlung)


def test_die_marke_zaehlt_auch_wenn_sie_erst_waehrend_des_wartens_kommt(welt):
    """Die Wiederherstellung setzt sie unter der Sperre: Wer darauf wartet, darf nicht laufen."""
    ergebnis = []

    def warte():
        try:
            with welt.ablage.lauf_sperre(welt.sammlung):
                ergebnis.append("lief")
        except Unvollstaendig:
            ergebnis.append("verweigert")

    with welt.ablage.lauf_sperre(welt.sammlung):
        faden = threading.Thread(target=warte, daemon=True)
        faden.start()
        faden.join(0.5)
        assert faden.is_alive()
        (welt.ablage.ordner(welt.sammlung) / UNVOLLSTAENDIG).write_text("")
    faden.join(30)
    assert ergebnis == ["verweigert"]


def test_die_befehlszeile_sagt_warum(welt, monkeypatch, caplog):
    def kein_spark(katalog):  # sonst wartete der Test ohne die Marke zehn Minuten auf die Sitzung
        raise AssertionError("bis zu Spark gekommen")

    monkeypatch.setattr(cli, "_speicher", kein_spark)
    (welt.ablage.ordner(welt.sammlung) / UNVOLLSTAENDIG).write_text("")
    for name, wert in {"SPARK_REMOTE": "sc://localhost:1", "KOLOPHON_KATALOG": "k",
                       "KOLOPHON_BILDER": str(welt.ablage.wurzel)}.items():
        monkeypatch.setenv(name, wert)
    monkeypatch.delenv("KOLOPHON_BESONDERE", raising=False)
    assert cli.main(["anpassen", "--sammlung", welt.sammlung]) == 1
    assert f"Die Sammlung {welt.sammlung} trägt noch die Marke einer Wiederherstellung" in caplog.text
