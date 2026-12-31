"""Ein fester Teil der Böden bleibt zurückgehalten."""
from kolophon_pilot import boeden


def test_der_anteil_wird_eingehalten_und_bleibt(tmp_path):
    datei = tmp_path / "zurueckgehalten.json"
    erste = boeden.aufteilung(datei, [f"K{i:02}.B1" for i in range(10)], 0.3)
    assert sum(erste.values()) == 3
    zweite = boeden.aufteilung(datei, [f"K{i:02}.B1" for i in range(20)], 0.3)
    assert sum(zweite.values()) == 6
    # Was einmal zugeteilt ist, bleibt so
    assert all(zweite[n] == war for n, war in erste.items())
    assert boeden.aufteilung(datei, list(erste), 0.3) == erste


def test_die_wahl_haengt_nicht_an_der_reihenfolge(tmp_path):
    namen = [f"K{i:02}.B1" for i in range(10)]
    a = boeden.aufteilung(tmp_path / "a.json", namen, 0.3)
    b = boeden.aufteilung(tmp_path / "b.json", namen[::-1], 0.3)
    assert a == b


def test_bei_zwei_boeden_bleibt_einer_zurueck(tmp_path):
    assert sum(boeden.aufteilung(tmp_path / "a.json", ["K01.B1", "K01.B2"], 0.3).values()) == 1


def test_gespeicherte_zuteilung_gilt_auch_wenn_neu_gerechnet_anderes_herauskaeme(tmp_path):
    erste = [f"K{i:02}.B1" for i in range(3, 13)]
    spaeter = erste + [f"A{i:02}.B1" for i in range(10)]
    boeden.aufteilung(tmp_path / "a.json", erste, 0.3)
    fortgesetzt = boeden.aufteilung(tmp_path / "a.json", spaeter, 0.3)
    frisch = boeden.aufteilung(tmp_path / "b.json", spaeter, 0.3)
    # Die Namen sind so gewählt, dass eine neue Rechnung die ersten anders zuteilte
    assert any(frisch[n] != fortgesetzt[n] for n in erste)
    alt = boeden.aufteilung(tmp_path / "c.json", erste, 0.3)
    assert all(fortgesetzt[n] == alt[n] for n in erste)


def test_die_zuteilung_bleibt_auch_nach_mehrmaligem_nachlegen(tmp_path):
    namen, bisher = [], {}
    for runde in range(6):
        namen += [f"R{runde}-{i}.B1" for i in range(5)]
        jetzt = boeden.aufteilung(tmp_path / "a.json", namen, 0.3)
        assert all(jetzt[n] == war for n, war in bisher.items())
        bisher = jetzt
