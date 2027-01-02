"""Die Vorlage zum Prüfen von Hand: je Boden eine CSV und eine Seite mit den Rückenbildern."""
import base64
import csv
import json
import re
from dataclasses import replace

import pytest

from conftest import SAMMLUNG, WURZEL, jpeg, lege
from kolophon_pilot.tabellendatei import entschaerft
from kolophon_pipeline.modell import Antwort, ModellNichtErreichbar


@pytest.fixture
def gelaufen(welt, testkasten):
    assert welt.befehl("einlesen", testkasten[0]) == 0
    return welt


def vorlagen(welt, endung="csv") -> dict:
    return {p.stem: p for p in (welt.pilot / "vorlage").rglob(f"*.{endung}")}


def zeilen(datei) -> list[dict]:
    with datei.open(encoding="utf-8-sig", newline="") as offen:
        return list(csv.DictReader(offen, delimiter=";"))


def test_je_boden_eine_csv_mit_gelesen_bestimmt_sprache_und_leeren_spalten(gelaufen):
    assert gelaufen.befehl("vorlage") == 0
    dateien = vorlagen(gelaufen)
    assert set(dateien) == {"K01.B1", "K01.B2"} == set(vorlagen(gelaufen, "html"))
    alle = [z for d in dateien.values() for z in zeilen(d)]
    assert len(alle) == len(gelaufen.zeilen("exemplare"))
    assert set(alle[0]) == {
        "nr", "gelesener_autor", "gelesener_titel", "bestimmter_autor", "bestimmter_titel", "sprache",
        "richtig", "falsch", "erfunden", "übersehen", "nicht_werten", "richtiger_titel", "exemplar"}
    assert all(not z[s] for z in alle for s in (
        "richtig", "falsch", "erfunden", "übersehen", "nicht_werten", "richtiger_titel"))
    bestimmt = [z for z in alle if z["bestimmter_titel"]]
    assert bestimmt and all(z["gelesener_titel"] and z["sprache"] for z in bestimmt)
    assert sum(not z["gelesener_titel"] for z in alle) == 1  # das Unlesbare bleibt leer
    assert [z["nr"] for z in zeilen(dateien["K01.B1"])] == [
        str(n) for n in range(1, len(zeilen(dateien["K01.B1"])) + 1)]


def test_ein_boden_ist_zurueckgehalten_und_bleibt_es(gelaufen, capsys):
    gelaufen.befehl("vorlage")
    zurueck = list((gelaufen.pilot / "vorlage" / "zurueckgehalten").glob("*.csv"))
    assert len(zurueck) == 1 and "zurückgehalten" in capsys.readouterr().out
    gelaufen.befehl("vorlage")
    assert list((gelaufen.pilot / "vorlage" / "zurueckgehalten").glob("*.csv")) == zurueck
    assert len(vorlagen(gelaufen)) == 2


def test_die_seite_braucht_kein_netz_und_ist_hell_und_dunkel_lesbar(gelaufen):
    gelaufen.befehl("vorlage")
    for name, datei in vorlagen(gelaufen, "html").items():
        text = datei.read_text(encoding="utf-8")
        assert not re.search(r"https?:|//[a-z]|<script|<link|@import|url\(", text.split("base64,")[0])
        assert not re.search(r"(src|href)=\"(?!data:)", text)
        assert "color-scheme: light dark" in text and "prefers-color-scheme: dark" in text
        buecher = len(zeilen(vorlagen(gelaufen)[name]))
        # je Buch ein Rückenbild, dazu die drei Fotos des Bodens mit den Nummern darauf
        assert text.count('src="data:image/jpeg;base64,') == buecher + 3
        assert 'class="fund"' in text


def test_werte_aus_der_ki_sind_in_seite_und_tabelle_entschaerft(gelaufen):
    exemplar = next(e for e in gelaufen.zeilen("exemplare") if e["gelesen_titel"])
    boese = '=HYPERLINK("x")<script>alert(1)</script>'
    stand = gelaufen.speicher.daten[(SAMMLUNG, "exemplare")]
    stand[(exemplar["exemplar"],)]["gelesen_titel"] = boese
    gelaufen.befehl("vorlage")
    alle = [z for d in vorlagen(gelaufen).values() for z in zeilen(d)]
    (zeile,) = [z for z in alle if z["exemplar"] == exemplar["exemplar"]]
    assert zeile["gelesener_titel"] == "'" + boese
    assert not any("<script>" in d.read_text() for d in vorlagen(gelaufen, "html").values())


def test_eine_ausgefuellte_vorlage_wird_nie_ueberschrieben(gelaufen, capsys):
    gelaufen.befehl("vorlage")
    datei = vorlagen(gelaufen)["K01.B1"]
    eintraege = zeilen(datei)
    eintraege[0]["richtig"] = "x"
    schreibe_zeilen(datei, eintraege)
    ausgefuellt = datei.read_bytes()
    capsys.readouterr()
    assert gelaufen.befehl("vorlage") == 0
    assert datei.read_bytes() == ausgefuellt
    assert "bleibt" in capsys.readouterr().out


def test_wartende_boeden_bekommen_noch_keine_vorlage(welt, testkasten, capsys):
    welt.konfig.ki["tageslimit_usd"] = 0.0
    welt.befehl("einlesen", testkasten[0])
    capsys.readouterr()
    assert welt.befehl("vorlage") == 0
    assert not vorlagen(welt)
    assert "warten" in capsys.readouterr().out


def test_ohne_einlesen_keine_vorlage(welt, capsys):
    assert welt.befehl("vorlage") == 2
    assert "einlesen" in capsys.readouterr().err


def test_die_kosten_werden_fuer_die_auswertung_festgehalten(gelaufen):
    gelaufen.befehl("vorlage")
    kosten = json.loads((gelaufen.pilot / "vorlage.json").read_text())
    assert kosten["buecher"] == len(gelaufen.zeilen("exemplare"))
    assert kosten["kosten_usd"] == pytest.approx(
        sum(z["kosten_usd"] for z in gelaufen.zeilen("ki_antworten")))


def test_ergebnisse_nie_dort_wo_git_sie_saehe(welt, testkasten, capsys):
    welt.wurzel = WURZEL / "pilot" / "nicht-ausgeschlossen" / "bilder"
    assert welt.befehl("einlesen", testkasten[0]) == 2
    assert "nicht ausgeschlossen" in capsys.readouterr().err
    assert not welt.wurzel.parent.exists() and not welt.aufrufe


@pytest.mark.parametrize("eingriff", ["sprache", "neue Zeile"])
def test_auch_ohne_kreuz_bleibt_was_von_hand_geaendert_ist(gelaufen, eingriff):
    gelaufen.befehl("vorlage")
    datei = vorlagen(gelaufen)["K01.B1"]
    eintraege = zeilen(datei)
    if eingriff == "sprache":
        eintraege[0]["sprache"] = "nl"
    else:
        eintraege.append({s: "nl" if s == "sprache" else "" for s in eintraege[0]})
    schreibe_zeilen(datei, eintraege)
    seite = datei.with_suffix(".html")
    seite.write_text("alt", encoding="utf-8")
    ausgefuellt = datei.read_bytes()
    assert gelaufen.befehl("vorlage") == 0
    # Die Seite mit ihren Nummern gehört zur Tabelle und bleibt mit ihr
    assert datei.read_bytes() == ausgefuellt and seite.read_text() == "alt"


HAND = ("richtig", "falsch", "erfunden", "übersehen", "nicht_werten", "richtiger_titel")


def schreibe_zeilen(datei, eintraege):
    with datei.open("w", encoding="utf-8-sig", newline="") as offen:
        schreiber = csv.DictWriter(offen, list(eintraege[0]), delimiter=";")
        schreiber.writeheader()
        schreiber.writerows(eintraege)


def alles_ankreuzen(welt):
    for datei in vorlagen(welt).values():
        eintraege = zeilen(datei)
        for z in eintraege:
            z["richtig"], z["sprache"] = "x", z["sprache"] or "de"
        schreibe_zeilen(datei, eintraege)


def seite(welt, name) -> str:
    return vorlagen(welt, "html")[name].read_text(encoding="utf-8")


def test_jedes_feld_steht_in_anfuehrungszeichen_und_formeln_sind_entschaerft(gelaufen):
    boese = {"a": "  =1+1", "b": "\n@SUM(A1)", "c": "Titel, =cmd|' /C calc'!A0", "d": "x; -2+3"}
    ids_ = [e["exemplar"] for e in gelaufen.zeilen("exemplare") if e["gelesen_titel"]][: len(boese)]
    for kennung, wert in zip(ids_, boese.values(), strict=True):
        gelaufen.speicher.daten[(SAMMLUNG, "exemplare")][(kennung,)]["gelesen_titel"] = wert
    gelaufen.befehl("vorlage")
    roh = "".join(d.read_text(encoding="utf-8-sig") for d in vorlagen(gelaufen).values())
    assert roh.startswith('"nr";"gelesener_autor"')
    for trenner in (";", ","):
        # Auch mit dem falschen Trennzeichen geöffnet beginnt keine Zelle mit einer Formel
        for datei in vorlagen(gelaufen).values():
            with datei.open(encoding="utf-8-sig", newline="") as offen:
                for zelle in (z for reihe in csv.reader(offen, delimiter=trenner) for z in reihe):
                    assert not zelle.lstrip().startswith(("=", "+", "-", "@")), zelle
    werte = [z["gelesener_titel"] for d in vorlagen(gelaufen).values() for z in zeilen(d)]
    # Auch nach dem Umbruch: Mit falschem Trennzeichen beginnt dort eine neue Zeile
    assert "'  =1+1" in werte and "'\n'@SUM(A1)" in werte


def test_das_rueckenbild_laesst_sich_ohne_skript_umdrehen(gelaufen):
    gelaufen.befehl("vorlage")
    for name, datei in vorlagen(gelaufen).items():
        text = seite(gelaufen, name)
        assert text.count('<input type="checkbox">') == len(zeilen(datei))
        assert ":checked" in text and "rotate(180deg)" in text
        assert "<script" not in text and "script-src" not in text and "default-src 'none'" in text


def waehlt_nicht(anfrage):
    if anfrage.aufgabe == "ausgabe_waehlen":
        raise ModellNichtErreichbar("aus")


def test_was_sich_seit_dem_ausfuellen_geaendert_hat_wird_nicht_still_gewertet(welt, testkasten, capsys):
    # Erster Lauf: Bei einem Teil der Bücher wartet die Wahl der Ausgabe noch
    gewaehlt = []

    def nur_ein_paar(anfrage):
        if anfrage.aufgabe == "ausgabe_waehlen":
            gewaehlt.append(1)
            if len(gewaehlt) > 20:
                raise ModellNichtErreichbar("aus")

    welt.stoerung = nur_ein_paar
    welt.befehl("einlesen", testkasten[0])
    assert "wartet das Bestimmen noch" in capsys.readouterr().out
    welt.befehl("vorlage")
    assert "wartet das Bestimmen noch" in capsys.readouterr().out
    alles_ankreuzen(welt)
    vorher = {n: (d, d.read_bytes(), zeilen(d)) for n, d in vorlagen(welt).items()}
    assert welt.befehl("auswerten", "--endgueltig") == 0

    welt.stoerung = None
    welt.befehl("einlesen", testkasten[0])
    capsys.readouterr()
    assert welt.befehl("auswerten", "--endgueltig") == 1
    assert "zuerst `kolophon-pilot vorlage`" in capsys.readouterr().out

    assert welt.befehl("vorlage") == 0
    text = capsys.readouterr().out
    assert "aus dem Ordner vorlage/" in text and "wartet das Bestimmen" not in text
    for name, (datei, roh, alte) in vorher.items():
        # Die ausgefüllte Datei bleibt, wie sie war, nur an anderer Stelle
        verschoben = list((welt.pilot / "veraltet").rglob(f"{name}-*.csv"))
        assert [p.read_bytes() for p in verschoben] == [roh]
        neue = zeilen(datei)
        assert {z["exemplar"] for z in neue} == {z["exemplar"] for z in alte}
        je = {z["exemplar"]: z for z in alte}
        geaendert = [z for z in neue if z["bestimmter_titel"] != je[z["exemplar"]]["bestimmter_titel"]]
        assert geaendert and len(geaendert) < len(neue)
        assert all(not z["richtig"] for z in geaendert)
        assert all(z["richtig"] == "x" for z in neue if z not in geaendert)
    assert welt.befehl("auswerten", "--endgueltig") == 1
    assert "ohne Kreuz" in capsys.readouterr().out


def test_eine_unausgefuellte_vorlage_folgt_dem_lauf(welt, testkasten):
    welt.stoerung = waehlt_nicht
    welt.befehl("einlesen", testkasten[0])
    welt.befehl("vorlage")
    welt.stoerung = None
    welt.befehl("einlesen", testkasten[0])
    welt.befehl("vorlage")
    assert any(z["bestimmter_titel"] for d in vorlagen(welt).values() for z in zeilen(d))
    assert not (welt.pilot / "veraltet").exists()


def test_ein_boden_den_es_nicht_mehr_gibt_kommt_aus_dem_ordner(gelaufen, capsys):
    gelaufen.befehl("vorlage")
    alles_ankreuzen(gelaufen)
    roh = vorlagen(gelaufen)["K01.B2"].read_bytes()
    for ort in gelaufen.speicher.daten[(SAMMLUNG, "standorte")].values():
        if ort["boden"] == "B2":
            ort["boden"] = "B3"
    for a in gelaufen.speicher.daten[(SAMMLUNG, "aufnahmen")].values():
        assert a["kasten"] == "K01"
    capsys.readouterr()
    gelaufen.befehl("vorlage")
    assert "K01.B2" in capsys.readouterr().out
    assert set(vorlagen(gelaufen)) == {"K01.B1", "K01.B3"}
    assert [p.read_bytes() for p in (gelaufen.pilot / "veraltet").rglob("K01.B2-*.csv")] == [roh]


def test_bodennummern_kommen_aus_der_pipeline(gelaufen):
    # Als stünde über dem ersten Ordner noch ein angeschnittener Boden
    for ort in gelaufen.speicher.daten[(SAMMLUNG, "standorte")].values():
        ort["boden"] = {"B1": "B2", "B2": "B3"}[ort["boden"]]
    gelaufen.befehl("vorlage")
    assert set(vorlagen(gelaufen)) == {"K01.B2", "K01.B3"}
    assert all(zeilen(d) for d in vorlagen(gelaufen).values())


def test_buecher_eines_anderen_bodens_stehen_blass_mit_auf_dem_foto(gelaufen):
    fremd = next(o for o in gelaufen.speicher.daten[(SAMMLUNG, "standorte")].values()
                 if o["boden"] == "B1")
    fremd["boden"] = "B2"
    gelaufen.befehl("vorlage")
    assert re.search(r'class="fund fremd"[^>]*><b>K01\.B2</b>', seite(gelaufen, "K01.B1"))
    assert "Blass" in seite(gelaufen, "K01.B1")
    # Dort, wo das Buch hingehört, hat es seine Nummer
    nr = next(z["nr"] for z in zeilen(vorlagen(gelaufen)["K01.B2"]) if z["exemplar"] == fremd["exemplar"])
    assert f"><b>{nr}</b>" in seite(gelaufen, "K01.B2")


def test_ein_wartendes_foto_haelt_den_ganzen_kasten_zurueck(welt, testkasten, capsys):
    import nachgestellt
    bekannt = {}

    def letztes_foto_wartet(anfrage):
        if anfrage.aufgabe != "ruecken_lesen":
            return
        if not bekannt:
            fotos = [welt.ablage.lesen(SAMMLUNG, f["datei"]) for f in
                     sorted(welt.zeilen("fotos"), key=lambda f: f["reihenfolge"])]
            kasten = [{**b, "inhalt": i} for b, i in zip(testkasten[1][:5], fotos, strict=False)]
            bekannt.update(nachgestellt.Modell(kasten, welt.konfig).ruecken)
        if ids.sha256(anfrage.bild) not in bekannt:
            raise ModellNichtErreichbar("aus")

    from kolophon_pipeline import ids
    welt.stoerung = letztes_foto_wartet
    # Einer nach dem anderen: Sonst fällt das letzte Foto aus, während andere noch gefragt werden, und sie warten mit
    welt.konfig = replace(welt.konfig, ki=welt.konfig.ki | {"gleichzeitige_aufrufe": 1})
    welt.befehl("einlesen", testkasten[0])
    assert sorted(z["stand"] for z in welt.zeilen("auftraege")) == ["verarbeitet"] * 5 + ["wartet"]
    capsys.readouterr()
    assert welt.befehl("vorlage") == 0
    text = capsys.readouterr().out
    assert not vorlagen(welt) and "K01: 1 Foto wartet" in text
    assert welt.befehl("auswerten") == 1
    text = capsys.readouterr().out
    assert "kein Urteil" in text and "K01" in text


def leer(anfrage):
    if anfrage.aufgabe == "buchruecken_finden":
        return Antwort('{"buchruecken": []}', 10, 10)


def unbrauchbar(anfrage):
    if anfrage.aufgabe == "buchruecken_finden":
        return Antwort("", 10, 10)


@pytest.mark.parametrize("antwort,hinweis", [
    (leer, "kein Buch gefunden"), (unbrauchbar, "nicht verarbeiten")])
def test_ein_boden_ohne_fund_bekommt_eine_leere_tabelle_mit_hinweis(welt, tmp_path, antwort, hinweis):
    welt.kasten = [{**welt.kasten[0], "ruecken": []}]
    welt.stoerung = antwort
    lege(tmp_path / "fotos", "flur/a.jpg", jpeg((5, 5, 5), maße=(600, 400)))
    assert welt.befehl("einlesen", tmp_path / "fotos") == 0
    assert welt.befehl("vorlage") == 0
    assert set(vorlagen(welt)) == {"flur.B1"} and not zeilen(vorlagen(welt)["flur.B1"])
    assert hinweis in seite(welt, "flur.B1") and "data:image/jpeg" in seite(welt, "flur.B1")


def test_die_gespeicherte_zuteilung_gilt(gelaufen):
    # Neu gerechnet fiele die Wahl auf B1; gespeichert ist B2
    gelaufen.pilot.mkdir(parents=True)
    (gelaufen.pilot / "zurueckgehalten.json").write_text('{"K01.B1": false, "K01.B2": true}')
    gelaufen.befehl("vorlage")
    assert [p.stem for p in (gelaufen.pilot / "vorlage" / "zurueckgehalten").glob("*.csv")] == ["K01.B2"]


def test_nummer_bild_und_titel_gehoeren_zum_selben_buch(gelaufen):
    exemplare = {e["exemplar"]: e for e in gelaufen.zeilen("exemplare")}
    anderer = next(e for e in exemplare.values() if e["ausgabe"])
    gelaufen.speicher.daten[(SAMMLUNG, "ausgaben")][(anderer["ausgabe"],)]["titel"] = "Aus dem Katalog"
    gelaufen.befehl("vorlage")
    orte = {o["exemplar"]: o for o in gelaufen.zeilen("standorte")}
    funde = {f["buchruecken"]: f for f in gelaufen.zeilen("buchruecken")}
    for name, datei in vorlagen(gelaufen).items():
        eintraege, text = zeilen(datei), seite(gelaufen, name)
        # Von links nach rechts, wie die Bücher stehen
        plaetze = [orte[z["exemplar"]]["position"] for z in eintraege]
        assert plaetze == sorted(plaetze)
        reihen = re.findall(r"<tr><td>(\d+)</td>.*?base64,([^\"]+)\"", text)
        assert [r[0] for r in reihen] == [z["nr"] for z in eintraege]
        for z, (_, bild) in zip(eintraege, reihen, strict=True):
            e = exemplare[z["exemplar"]]
            assert base64.b64decode(bild) == gelaufen.ablage.lesen(
                SAMMLUNG, f"bilder/gross/{e['ruecken_sha256']}.jpg")
            for f in (funde[i] for i in e["buchruecken"]):
                assert f"left:{f['x']:.2%};top:{f['y']:.2%};width:{f['breite']:.2%};" \
                       f"height:{f['hoehe']:.2%}\"><b>{z['nr']}</b>" in text
            erwartet = "Aus dem Katalog" if e["ausgabe"] == anderer["ausgabe"] else None
            if erwartet:
                assert z["bestimmter_titel"] == erwartet and z["gelesener_titel"] == e["gelesen_titel"]


def test_ein_kasten_den_der_lauf_noch_nicht_uebernommen_hat_gilt_als_wartend(gelaufen, tmp_path, capsys):
    lege(tmp_path / "zweite", "K02/a.jpg", jpeg((9, 9, 9)))
    echt, gelaufen.lauf = gelaufen.lauf, lambda sammlung: 1  # der Lauf bricht gleich ab
    assert gelaufen.befehl("einlesen", tmp_path / "zweite") == 1
    gelaufen.lauf = echt
    capsys.readouterr()
    assert gelaufen.befehl("vorlage") == 0
    assert "K02: 1 Foto wartet" in capsys.readouterr().out
    assert set(vorlagen(gelaufen)) == {"K01.B1", "K01.B2"}
    assert gelaufen.befehl("auswerten") == 1
    assert "K02" in capsys.readouterr().out


@pytest.mark.parametrize("wert,erwartet", [
    ('Titel, "=1+1', 'Titel, "\'=1+1'),
    ("a;'@SUM(A1)", "a;''@SUM(A1)"),
    ('x,\t""-2', 'x,\t""\'-2'),
    ("a; ' +1", "a; ' '+1"),
])
def test_auch_hinter_anfuehrungszeichen_beginnt_keine_formel(wert, erwartet):
    assert entschaerft(wert) == erwartet


def test_was_keine_aufnahme_ist_haelt_keinen_kasten_zurueck(gelaufen, capsys):
    ordner = gelaufen.ablage.ordner(SAMMLUNG) / "abgelegt"
    ordner.mkdir(parents=True, exist_ok=True)
    for name, aufnahme, kasten, anzahl in (
            ("a", "a", "K 9\n", 1), ("b", "b", "K09", "viele"), ("c", ["c"], "K08", 1), ("d", "d", "K07", 2)):
        (ordner / f"{name}.json").write_text(
            json.dumps({"aufnahme": aufnahme, "standort": {"kasten": kasten}, "anzahl": anzahl}))
    assert gelaufen.befehl("vorlage") == 0
    text = capsys.readouterr().out
    assert "K07: 2 Fotos warten" in text
    assert not any(k in text for k in ("K 9", "K09", "K08"))
    assert set(vorlagen(gelaufen)) == {"K01.B1", "K01.B2"}


def test_mehrmals_veraltete_vorlagen_bleiben_alle_erhalten(gelaufen):
    gelaufen.befehl("vorlage")
    ausgefuellt = {name: [] for name in vorlagen(gelaufen)}
    for runde in (1, 2):
        for name, datei in vorlagen(gelaufen).items():
            eintraege = zeilen(datei)
            for z in eintraege:
                z["richtig"], z["richtiger_titel"] = "x", f"Runde {runde}"
            schreibe_zeilen(datei, eintraege)
            ausgefuellt[name].append(datei.read_bytes())
        for e in gelaufen.speicher.daten[(SAMMLUNG, "exemplare")].values():
            e["gelesen_titel"] = f"Neu gelesen {runde}"
        gelaufen.befehl("vorlage")
    for name, datei in vorlagen(gelaufen).items():
        # Zurückgehaltenes bleibt auch dort getrennt
        ordner = gelaufen.pilot / "veraltet" / datei.parent.relative_to(gelaufen.pilot / "vorlage")
        assert [p.read_bytes() for p in sorted(ordner.glob(f"{name}-*.csv"))] == ausgefuellt[name]
