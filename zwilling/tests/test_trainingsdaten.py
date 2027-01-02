"""Die Beispiele aus einer ganzen Sammlung: vollständig, getrennt und wiederholbar."""
import json
import stat

import pytest

from kolophon_core.lebenslauf import GEBRAUCHT, Sammlung
from kolophon_pipeline import ids
from kolophon_zwilling import cli, trainingsdaten


def _lies(ziel, aufgabe):
    return [json.loads(z) for z in (ziel / f"{aufgabe}.jsonl").read_text().splitlines()]


@pytest.fixture(scope="module")
def ausgegeben(erlebt, tmp_path_factory):
    from types import SimpleNamespace

    from hilfen import CONFIG, WURZEL
    ziel = tmp_path_factory.mktemp("training") / "aus"
    zugang = SimpleNamespace(wurzel=erlebt.ablage.wurzel, config=CONFIG, prompts=WURZEL / "prompts",
                             speicher=lambda: erlebt.speicher)
    vorher = erlebt.abzug()
    assert cli.main(["trainingsdaten", "--sammlung", erlebt.sammlung, "--ziel", str(ziel)], anschluss=zugang) == 0
    assert erlebt.abzug() == vorher, "nur gelesen"
    return ziel


def test_beispiele_zum_lesen_mit_bild_und_herkunft(erlebt, ausgegeben):
    alle = _lies(ausgegeben, "ruecken_lesen")
    verschickt = {ids.sha256(a.bild) for a in erlebt.modell.aufrufe if a.aufgabe == "ruecken_lesen"}
    assert alle
    for b in alle:
        assert b["herkunft"] in ("mensch", "scan", "katalog") and b["teil"] in ("lernen", "pruefen")
        bild = (ausgegeben / b["bild"]).read_bytes()
        assert ids.sha256(bild) in verschickt, "genau das Bild, das die KI bekam"
        assert b["richtig"]["titel"]
    assert {b["eingabe"] for b in alle} <= {z["eingabe"] for z in erlebt.zeilen("ki_antworten")}


def test_nach_der_berichtigung_ist_die_alte_lesung_falsch(erlebt, ausgegeben):
    eigene = [b for b in _lies(ausgegeben, "ruecken_lesen") if b["exemplar"] == erlebt.buch]
    assert {b["herkunft"] for b in eigene} == {"mensch"} and not any(b["gelesen"] for b in eigene)
    (b,) = [b for b in eigene if b["eingabe"] == erlebt.gescheitert]
    assert b["richtig"]["titel"].startswith("Richtig")
    titel = [a["antwort"]["titel"] for a in b["falsch"] if a["gueltig"]]
    assert erlebt.alter_titel in titel
    assert any(a["antwort"] == "kein JSON" and not a["gueltig"] for a in b["falsch"])


def test_ohne_bestaetigung_gibt_es_keine_wahl_der_ausgabe(ausgegeben):
    """Der Katalogtreffer allein ist die Wahl der KI."""
    assert _lies(ausgegeben, "ausgabe_waehlen") == []


def test_finden_nennt_je_rahmen_die_herkunft(erlebt, ausgegeben):
    alle = _lies(ausgegeben, "buchruecken_finden")
    assert alle
    for b in alle:
        herkunft = [r["herkunft"] for r in b["richtig"]["buchruecken"]]
        assert any(herkunft) and set(herkunft) <= {"mensch", "scan", "katalog", None}


def test_zweimal_dasselbe_und_nur_fuer_den_besitzer(erlebt, ausgegeben, anschluss, tmp_path):
    ziel = tmp_path / "noch einmal"
    assert cli.main(["trainingsdaten", "--sammlung", erlebt.sammlung, "--ziel", str(ziel)], anschluss=anschluss) == 0
    dateien = lambda o: {str(p.relative_to(o)): p.read_bytes() for p in o.rglob("*") if p.is_file()}
    assert dateien(ziel) == dateien(ausgegeben)
    for p in ziel.rglob("*"):
        assert stat.S_IMODE(p.stat().st_mode) == (0o700 if p.is_dir() else 0o600)


def _teile(erlebt, anteil, zurueck=frozenset()):
    s = Sammlung({t: erlebt.zeilen(t) for t in GEBRAUCHT})
    return list(trainingsdaten.beispiele(s, lambda *a, **k: "bild", anteil, set(zurueck)))


def test_kein_werk_steht_auf_beiden_seiten(erlebt):
    for anteil in (0.2, 0.5, 0.8):
        teile = {}
        for b in _teile(erlebt, anteil):
            if "werk" in b:
                teile.setdefault(json.dumps(b["werk"]), set()).add(b["teil"])
        assert teile and all(len(t) == 1 for t in teile.values())


def test_zurueckgehaltene_boeden_sind_nie_im_lernteil(erlebt):
    boeden = {f"{z['kasten']}.{z['boden']}" for z in erlebt.zeilen("standorte") if z["kasten"] == "K01"}
    ohne = _teile(erlebt, 1e-9)
    assert {b["teil"] for b in ohne} == {"lernen"}
    assert {b["teil"] for b in _teile(erlebt, 1e-9, boeden)} == {"pruefen"}


def test_der_pilot_nennt_die_zurueckgehaltenen_boeden(tmp_path):
    ordner = tmp_path / "pilot" / "probe"
    ordner.mkdir(parents=True)
    (ordner / "zurueckgehalten.json").write_text('{"K01.B1": true, "K01.B2": false}')
    assert trainingsdaten._zurueckgehalten(tmp_path / "bilder", "probe") == {"K01.B1"}
    assert trainingsdaten._zurueckgehalten(tmp_path / "bilder", "andere") == set()
