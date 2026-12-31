"""Eine angefangene Wiederherstellung (sicherung/): Auf ihr läuft nichts."""
import pytest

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
