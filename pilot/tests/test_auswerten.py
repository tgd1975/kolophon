"""Auswertung der ausgefüllten Vorlagen je Sprache, gegen die Schwellen aus config/."""
import csv
import json

import pytest

from kolophon_pilot import auswerten, csvdatei

SCHWELLEN = (20, 2, 0)  # je so viele Bücher, falsche, erfundene


def zeile(urteil: str, sprache="de", **felder) -> dict:
    z = {s: "" for s in csvdatei.SPALTEN} | {"sprache": sprache, "bestimmter_titel": "Titel"}
    if urteil:
        z[urteil] = "x"
    return z | felder


def schreibe(datei, zeilen, trenner=";", kodierung="utf-8-sig"):
    datei.parent.mkdir(parents=True, exist_ok=True)
    with datei.open("w", encoding=kodierung, newline="") as offen:
        schreiber = csv.DictWriter(offen, csvdatei.SPALTEN, delimiter=trenner)
        schreiber.writeheader()
        schreiber.writerows(zeilen)
    return datei


def test_je_sprache_richtig_falsch_erfunden_uebersehen_bestimmt(tmp_path):
    datei = schreibe(tmp_path / "K01.B1.csv", [
        zeile("richtig"), zeile("richtig", bestimmter_titel=""), zeile("falsch"),
        zeile("erfunden", "ru"), zeile("übersehen", "ru", bestimmter_titel=""),
        zeile("richtig", "ger"), zeile("nicht_werten"), zeile("nicht_werten", sprache=""),
    ])
    e = auswerten.zaehle(auswerten.lies(datei))
    assert not e.fehler and not e.offen
    assert e.je_sprache["de"] == auswerten.Zahlen(richtig=3, falsch=1, erfunden=0, uebersehen=0, bestimmt=3)
    assert e.je_sprache["ru"] == auswerten.Zahlen(richtig=0, falsch=0, erfunden=1, uebersehen=1, bestimmt=1)
    assert e.nicht_gewertet == 2


@pytest.mark.parametrize("zahlen,urteil", [
    (dict(richtig=18, falsch=2), "bestanden"),
    (dict(richtig=18, uebersehen=2), "bestanden"),
    (dict(richtig=17, falsch=2, uebersehen=1), "nicht bestanden"),
    (dict(richtig=19, erfunden=1), "nicht bestanden"),
    (dict(richtig=36, falsch=4), "bestanden"),
    (dict(richtig=19), "zu wenige Bücher"),
    (dict(richtig=5, falsch=5), "zu wenige Bücher"),
    # Ein erfundener Titel fällt auch bei wenigen Büchern durch
    (dict(richtig=5, erfunden=1), "nicht bestanden"),
    # Bei 25 Büchern wird abgerundet: 2, nicht 2,5
    (dict(richtig=23, falsch=2), "bestanden"),
    (dict(richtig=22, falsch=3), "nicht bestanden"),
])
def test_urteil_gegen_die_schwellen(zahlen, urteil):
    assert auswerten.urteil(auswerten.Zahlen(**zahlen), *SCHWELLEN) == urteil


@pytest.mark.parametrize("trenner,kodierung", [(";", "utf-8-sig"), (",", "utf-8"), ("\t", "cp1252")])
def test_gelesen_wird_auch_was_ein_tabellenprogramm_daraus_macht(tmp_path, trenner, kodierung):
    datei = schreibe(tmp_path / "a.csv", [zeile("übersehen", richtiger_titel="Die Brücke, ein Fluss")],
                     trenner, kodierung)
    (gelesen,) = auswerten.lies(datei)
    assert gelesen["übersehen"] == "x" and gelesen["richtiger_titel"] == "Die Brücke, ein Fluss"


def test_zwei_kreuze_und_fehlende_sprache_werden_genannt(tmp_path):
    datei = schreibe(tmp_path / "K01.B1.csv", [zeile("richtig", falsch="x"), zeile("übersehen", sprache="")])
    e = auswerten.zaehle(auswerten.lies(datei))
    assert len(e.fehler) == 2
    assert "K01.B1.csv, Zeile 2" in e.fehler[0] and "Zeile 3" in e.fehler[1] and "Sprache" in e.fehler[1]


def stand_anlegen(welt, zuteilung: dict[str, bool], wartet=()):
    """Wie nach `vorlage`."""
    welt.pilot.mkdir(parents=True, exist_ok=True)
    (welt.pilot / "zurueckgehalten.json").write_text(json.dumps(zuteilung))
    (welt.pilot / "vorlage.json").write_text(json.dumps({
        "lauf": None, "boeden": list(zuteilung), "wartet": list(wartet),
        "kosten_usd": 0.5, "buecher": 25}))


def vorlagen_anlegen(welt, offen=False):
    ordner = welt.pilot / "vorlage"
    schreibe(ordner / "K01.B1.csv", [zeile("richtig")] * 20 + [zeile("", "en")] * offen)
    schreibe(ordner / "zurueckgehalten" / "K01.B2.csv", [zeile("erfunden", "fr")] * 20)
    stand_anlegen(welt, {"K01.B1": False, "K01.B2": True})


def test_zurueckgehaltene_boeden_zaehlen_erst_mit_endgueltig(welt, capsys):
    vorlagen_anlegen(welt)
    assert welt.befehl("auswerten") == 0
    text = capsys.readouterr().out
    assert "| de | 20 | 20 | 0 | 0 | 0 | 20 | bestanden |" in text
    assert "| fr |" not in text and "1 Boden zurückgehalten" in text
    assert "Ergebnis: bestanden" in text
    assert "0,020 US-Dollar" in text  # 0,5 durch 25 Bücher
    assert (welt.pilot / "auswertung.md").read_text() in text
    assert not (welt.pilot / "auswertung-endgueltig.md").exists()

    assert welt.befehl("auswerten", "--endgueltig") == 0
    text = capsys.readouterr().out
    assert "| fr | 20 | 0 | 0 | 20 | 0 | 20 | nicht bestanden |" in text
    assert "Ergebnis: nicht bestanden" in text
    abschnitt = text.split("## Nur die zurückgehaltenen Böden (1 Boden)")[1]
    assert "| fr | 20 | 0 | 0 | 20 | 0 | 20 | nicht bestanden |" in abschnitt
    assert "| de |" not in abschnitt and "| gesamt | 20 | 0 | 0 | 20 | 0 | 20 |  |" in abschnitt
    assert (welt.pilot / "auswertung-endgueltig.md").exists()


def test_ohne_endgueltig_wird_die_zurueckgehaltene_datei_nicht_einmal_gelesen(welt):
    vorlagen_anlegen(welt)
    (welt.pilot / "vorlage" / "zurueckgehalten" / "K01.B2.csv").write_bytes(b"\x00 kein CSV")
    assert welt.befehl("auswerten") == 0


def test_offene_zeilen_ergeben_noch_kein_urteil(welt, capsys):
    vorlagen_anlegen(welt, offen=True)
    assert welt.befehl("auswerten") == 1
    text = capsys.readouterr().out
    assert "kein Urteil" in text and "1 Zeile noch ohne Kreuz" in text


def test_falsche_kreuze_brechen_ab(welt, capsys):
    schreibe(welt.pilot / "vorlage" / "K01.B1.csv", [zeile("richtig", erfunden="x")])
    stand_anlegen(welt, {"K01.B1": False})
    assert welt.befehl("auswerten") == 2
    assert "Zeile 2" in capsys.readouterr().err


def test_ohne_vorlage_keine_auswertung(welt, capsys):
    assert welt.befehl("auswerten") == 2
    assert "vorlage" in capsys.readouterr().err


def pruefe_von_hand(welt, testkasten):
    """Wie der Besitzer: je Zeile ein Kreuz nach der Wahrheit des Testkastens."""
    wahre = {r["titel"]: r["sprache"] for b in testkasten[1] for r in b["ruecken"] if r["titel"]}
    for datei in (welt.pilot / "vorlage").rglob("*.csv"):
        eintraege = auswerten.lies(datei)
        for z in eintraege:
            if not z["gelesener_titel"]:
                z["übersehen"], z["sprache"] = "x", "de"
            elif wahre.get(z["bestimmter_titel"] or z["gelesener_titel"]) == z["sprache"]:
                z["richtig"] = "x"
            else:
                z["falsch"] = "x"
        schreibe(datei, eintraege)


def test_durchlauf_vom_einlesen_bis_zur_auswertung(welt, testkasten, capsys):
    assert welt.befehl("einlesen", testkasten[0]) == 0
    assert welt.befehl("vorlage") == 0
    pruefe_von_hand(welt, testkasten)
    capsys.readouterr()

    assert welt.befehl("auswerten") == 0
    offen = capsys.readouterr().out
    assert welt.befehl("auswerten", "--endgueltig") == 0
    text = capsys.readouterr().out

    exemplare = welt.zeilen("exemplare")
    gesamt = text.split("| gesamt | ")[1].split("\n")[0].split(" | ")
    buecher, richtig, falsch, erfunden, uebersehen, bestimmt = map(int, gesamt[:6])
    assert (buecher, falsch, erfunden, uebersehen) == (len(exemplare), 0, 0, 1)
    assert richtig == len(exemplare) - 1
    assert bestimmt == sum(e["ausgabe"] is not None for e in exemplare)
    # Ohne den zurückgehaltenen Boden sind es weniger
    assert int(offen.split("| gesamt | ")[1].split(" | ")[0]) < buecher
    kosten = sum(z["kosten_usd"] for z in welt.zeilen("ki_antworten")) / len(exemplare)
    assert f"{kosten:.3f}".replace(".", ",") + " US-Dollar" in text


def test_nur_die_vorlage_je_boden_zaehlt(welt, capsys):
    vorlagen_anlegen(welt)
    ordner = welt.pilot / "vorlage"
    (ordner / "K01.B1 alt.csv").write_bytes((ordner / "K01.B1.csv").read_bytes())
    assert welt.befehl("auswerten") == 0
    text = capsys.readouterr().out
    assert "| de | 20 | 20 |" in text and "| gesamt | 20 |" in text
    assert "K01.B1 alt.csv" in text and "nicht gezählt" in text


@pytest.mark.parametrize("fehlt,endgueltig", [("K01.B1", []), ("K01.B2", ["--endgueltig"])])
def test_fehlt_ein_boden_gibt_es_kein_urteil(welt, capsys, fehlt, endgueltig):
    vorlagen_anlegen(welt)
    (datei,) = (welt.pilot / "vorlage").rglob(f"{fehlt}.csv")
    datei.rename(welt.pilot / f"{fehlt}.csv")
    assert welt.befehl("auswerten", *endgueltig) == 1
    text = capsys.readouterr().out
    assert "kein Urteil" in text and f"{fehlt}.csv fehlt" in text and "Ergebnis: bestanden" not in text
    assert "Gewertet sind alle Böden" not in text


def test_ein_wartender_kasten_verhindert_das_urteil(welt, capsys):
    vorlagen_anlegen(welt)
    stand_anlegen(welt, {"K01.B1": False, "K01.B2": True}, wartet=["K07"])
    assert welt.befehl("auswerten") == 1
    text = capsys.readouterr().out
    assert "kein Urteil" in text and "K07" in text


def test_ohne_eine_sprache_mit_genug_buechern_kein_bestanden(welt, capsys):
    schreibe(welt.pilot / "vorlage" / "K01.B1.csv", [zeile("richtig")] * 19 + [zeile("richtig", "en")] * 5)
    stand_anlegen(welt, {"K01.B1": False})
    assert welt.befehl("auswerten") == 0
    text = capsys.readouterr().out
    assert "Ergebnis: kein Urteil" in text and "| bestanden |" not in text


def test_die_schwellen_kommen_aus_config(welt, capsys, regeln):
    regeln("schwellen.toml", "titel_je_sprache = 20", "titel_je_sprache = 5")
    regeln("schwellen.toml", "erfundene_titel_hoechstens = 0", "erfundene_titel_hoechstens = 1")
    schreibe(welt.pilot / "vorlage" / "K01.B1.csv",
             [zeile("richtig")] * 3 + [zeile("falsch")] * 2
             + [zeile("richtig", "fr")] * 3 + [zeile("erfunden", "fr")] * 2)
    stand_anlegen(welt, {"K01.B1": False})
    assert welt.befehl("auswerten") == 0
    text = capsys.readouterr().out
    # Zwei falsche sind erlaubt, zwei erfundene nicht
    assert "| de | 5 | 3 | 2 | 0 | 0 | 5 | bestanden |" in text
    assert "| fr | 5 | 3 | 0 | 2 | 0 | 5 | nicht bestanden |" in text
    assert "je 5 Bücher" in text and "höchstens 1 erfunden" in text
