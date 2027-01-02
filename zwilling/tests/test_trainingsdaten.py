"""Die Beispiele aus einer ganzen Sammlung: vollständig, getrennt und wiederholbar."""
import json
import shutil
import stat
from datetime import timedelta
from types import SimpleNamespace

import jsonschema
import pytest

from kolophon_core.lebenslauf import GEBRAUCHT, Sammlung
from kolophon_pipeline import ids, vorbereiten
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
    assert {b["herkunft"] for b in eigene} == {"mensch"} and not any(b["lesung"] for b in eigene)
    (b,) = [b for b in eigene if b["eingabe"] == erlebt.gescheitert]
    assert list(b["richtig"]) == ["titel"], "den Autor hat niemand bestätigt"
    assert b["richtig"]["titel"].startswith("Richtig") and b["werk"]["autoren"] is None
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
        herkunft = b["herkunft"]
        assert any(herkunft) and set(herkunft) <= {"mensch", "scan", "katalog", None}
        assert len(herkunft) == len(b["richtig"]["buchruecken"])
        _passt_zum_vertrag("buchruecken_finden", b["richtig"])


def _passt_zum_vertrag(aufgabe, antwort):
    from hilfen import WURZEL
    jsonschema.validate(antwort, json.loads((WURZEL / "contracts" / "ki" / f"{aufgabe}.schema.json").read_text()))


def test_richtig_nennt_nur_geprueftes_und_die_lesung_ist_ganz(ausgegeben):
    gelesen = [b for b in _lies(ausgegeben, "ruecken_lesen") if b["lesung"]]
    assert gelesen
    for b in gelesen:
        assert b["richtig"] == {n: b["lesung"][n] for n in ("titel", "autor")}
        _passt_zum_vertrag("ruecken_lesen", b["lesung"])


def test_nach_einem_neuen_versuch_steht_jeder_ruecken_einmal_da(erlebt):
    zeilen = {t: erlebt.zeilen(t) for t in GEBRAUCHT}
    alt = next(z for z in zeilen["ki_antworten"] if z["aufgabe"] == "buchruecken_finden" and z["gueltig"])
    daten = json.loads(alt["rohantwort"])
    for r in daten["buchruecken"][1:]:
        r["rahmen"]["x"] -= 0.001
    neu = alt | {"ki_antwort": "neu", "versuch": 9, "rohantwort": json.dumps(daten),
                 "zeitpunkt": alt["zeitpunkt"] + timedelta(days=1)}
    foto = next(f for f in zeilen["fotos"] if f["sha256"] == alt["eingabe"])
    vorlage = next(z for z in zeilen["buchruecken"] if z["bild"] == foto["bild"])
    for r in daten["buchruecken"][1:]:
        zeilen["buchruecken"].append(vorlage | r["rahmen"] | {
            "buchruecken": vorbereiten.fund_kennung(foto["bild"], r["rahmen"])})
    zeilen["ki_antworten"].append(neu)
    (b,) = [b for b in _beispiele(zeilen, 0.5) if b["eingabe"] == alt["eingabe"]]
    assert b["richtig"] == daten
    assert b["herkunft"][0] and not any(b["herkunft"][1:]), "die neuen Funde gehören noch zu keinem Buch"


def test_zweimal_dasselbe_und_nur_fuer_den_besitzer(erlebt, ausgegeben, anschluss, tmp_path):
    ziel = tmp_path / "noch einmal"
    assert cli.main(["trainingsdaten", "--sammlung", erlebt.sammlung, "--ziel", str(ziel)], anschluss=anschluss) == 0
    dateien = lambda o: {str(p.relative_to(o)): p.read_bytes() for p in o.rglob("*") if p.is_file()}
    assert dateien(ziel) == dateien(ausgegeben)
    for p in ziel.rglob("*"):
        assert stat.S_IMODE(p.stat().st_mode) == (0o700 if p.is_dir() else 0o600)


def _beispiele(zeilen, anteil, zurueck=()):
    return list(trainingsdaten.beispiele(
        Sammlung(zeilen), lambda *a, **k: "bild", anteil, set(zurueck), {"titel": 150, "autoren": 60, "sonst": 20}))


def _teile(erlebt, anteil, zurueck=()):
    return _beispiele({t: erlebt.zeilen(t) for t in GEBRAUCHT}, anteil, zurueck)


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


@pytest.mark.parametrize("anteil, teil", [(0.999999, "pruefen"), (0.000001, "lernen")])
def test_der_anteil_kommt_aus_der_konfiguration(erlebt, anschluss, tmp_path, anteil, teil):
    anschluss.config = shutil.copytree(anschluss.config, tmp_path / "config")
    (anschluss.config / "zwilling.toml").write_text(f"pruefteil_anteil = {anteil:f}\n")
    ziel = tmp_path / "aus"
    assert cli.main(["trainingsdaten", "--sammlung", erlebt.sammlung, "--ziel", str(ziel)], anschluss=anschluss) == 0
    assert {b["teil"] for a in trainingsdaten.AUFGABEN for b in _lies(ziel, a)} == {teil}


def test_der_pilot_nennt_die_zurueckgehaltenen_boeden(tmp_path):
    ordner = tmp_path / "pilot" / "probe"
    ordner.mkdir(parents=True)
    (ordner / "zurueckgehalten.json").write_text('{"K01.B1": true, "K01.B2": false}')
    assert trainingsdaten.zurueckgehalten(tmp_path / "bilder", "probe") == {"K01.B1"}
    assert trainingsdaten.zurueckgehalten(tmp_path / "bilder", "andere") is None


def test_die_aufteilung_des_pilots_kommt_an_und_ihr_fehlen_wird_gesagt(erlebt, anschluss, tmp_path, capsys):
    aufruf = ["trainingsdaten", "--sammlung", erlebt.sammlung, "--ziel", str(tmp_path / "aus")]
    assert cli.main(aufruf, anschluss=anschluss) == 0
    assert "Kein Boden ist für die Prüfung zurückgehalten" in capsys.readouterr().out
    boeden = sorted({f"{z['kasten']}.{z['boden']}" for z in erlebt.zeilen("standorte")})
    datei = erlebt.ablage.wurzel.parent / "pilot" / erlebt.ablage.ordner(erlebt.sammlung).name / "zurueckgehalten.json"
    datei.parent.mkdir(parents=True)
    try:
        datei.write_text(json.dumps(dict.fromkeys([*boeden, "K99.B1"], True)))
        assert cli.main(aufruf, anschluss=anschluss) == 0
    finally:
        datei.unlink()
    assert f"zurückhält: {len(boeden) + 1}, davon in den Standorten: {len(boeden)}" in capsys.readouterr().out
    assert {b["teil"] for a in trainingsdaten.AUFGABEN for b in _lies(tmp_path / "aus", a)} == {"pruefen"}


def test_ein_fremder_pfad_wird_nie_geoeffnet(erlebt, tmp_path):
    frage = {"aufgabe": "ruecken_lesen", "eingabe": "x", "bild_sha256": f"../../../../{tmp_path}/geheim"}
    zeilen = {t: erlebt.zeilen(t) for t in GEBRAUCHT} | {"ki_eingaben": [frage]}
    geheim = tmp_path / "geheim.jpg"
    geheim.write_bytes(b"geheim")
    lager = SimpleNamespace(lesen=lambda sammlung, datei: geheim.read_bytes())
    bilder = trainingsdaten._Bilder(Sammlung(zeilen), lager, erlebt.sammlung, None, tmp_path)
    assert bilder.hole("ruecken_lesen", "x", str(geheim)) is None


def test_ein_weggefallenes_buch_gibt_keine_beispiele(erlebt):
    zeilen = {t: erlebt.zeilen(t) for t in GEBRAUCHT}
    assert any(b.get("exemplar") == erlebt.buch for b in _beispiele(zeilen, 0.5))
    letzte = max((z for z in zeilen["rueckmeldungen"] if z["kennung"] == erlebt.buch), key=lambda z: z["nummer"])
    zeilen["rueckmeldungen"] = [*zeilen["rueckmeldungen"], letzte | {
        "nummer": 10**6, "geloescht": True, "daten": None}]
    assert not any(b.get("exemplar") == erlebt.buch for b in _beispiele(zeilen, 0.5))


def test_die_folge_der_zeilen_aus_der_datenbank_aendert_nichts(erlebt):
    zeilen = {t: erlebt.zeilen(t) for t in GEBRAUCHT}
    umgekehrt = {t: z[::-1] for t, z in zeilen.items()}
    sortiert = lambda alle: sorted(map(ids.kanonisch, alle))
    assert sortiert(_beispiele(umgekehrt, 0.5)) == sortiert(_beispiele(zeilen, 0.5))
