"""Vor dem Start: geschätzte Kosten, und ohne ausdrückliche Bestätigung kein Aufruf."""
import pytest

from kolophon_pilot import cli, schaetzung

KI = {
    "preis_eingabe_usd_je_million": 1.0, "preis_ausgabe_usd_je_million": 10.0, "tageslimit_usd": 2.0,
    "aufgaben": {
        "buchruecken_finden": {"eingabe_token_hoechstens": 2000, "ausgabe_token_hoechstens": 800},
        "ruecken_lesen": {"eingabe_token_hoechstens": 600, "ausgabe_token_hoechstens": 60},
        "seite_lesen": {"eingabe_token_hoechstens": 9999999, "ausgabe_token_hoechstens": 9999999},
    },
}
PILOT = {
    "ruecken_je_foto": 20,
    "schaetzung": {
        "buchruecken_finden": {"je": "foto", "eingabe_token": 1000, "ausgabe_token": 400},
        "ruecken_lesen": {"je": "ruecken", "eingabe_token": 300, "ausgabe_token": 30, "hoechstens_mal": 2},
        "seite_lesen": {"je": "nie"},
    },
}


def test_schaetzung_aus_fotos_ruecken_und_preisen():
    s = schaetzung.schaetze(3, KI, PILOT)
    assert (s.fotos, s.ruecken, s.tageslimit_usd) == (3, 60, 2.0)
    # 3 × (1000 + 4000) + 60 × (300 + 300) Millionstel
    assert s.erwartet_usd == pytest.approx(0.051)
    # 3 × (2000 + 8000) + 60 × 2 × (600 + 600)
    assert s.hoechstens_usd == pytest.approx(0.174)


def test_eine_unbekannte_aufgabe_zaehlt_je_ruecken_mit_ihrer_grenze():
    ki = KI | {"aufgaben": KI["aufgaben"] | {
        "neu": {"eingabe_token_hoechstens": 100, "ausgabe_token_hoechstens": 10}}}
    ohne, mit = schaetzung.schaetze(3, KI, PILOT), schaetzung.schaetze(3, ki, PILOT)
    assert mit.erwartet_usd - ohne.erwartet_usd == pytest.approx(60 * 0.0002)
    assert mit.hoechstens_usd - ohne.hoechstens_usd == pytest.approx(60 * 0.0002)


def test_nur_schaetzen_nennt_kosten_und_limit_ohne_etwas_zu_tun(welt, testkasten, capsys):
    welt.bereit = lambda: pytest.fail("Zum Schätzen braucht es keine Umgebung")
    assert welt.befehl("einlesen", testkasten[0], "--nur-schaetzen") == 0
    text = capsys.readouterr().out
    for teil in ("6 Fotos", "150 Buchrücken", "US-Dollar", "Tageslimit 2,00", "0,70", "2,10"):
        assert teil in text, teil
    assert not welt.dateien() and not welt.aufrufe and not welt.laeufe and not welt.fragen


@pytest.mark.parametrize("antwort", ["nein", "", "j", "vielleicht", None])
def test_ohne_bestaetigung_kein_aufruf_und_nichts_geschrieben(welt, testkasten, capsys, antwort):
    assert welt.befehl("einlesen", testkasten[0], antwort=antwort) == 1
    assert len(welt.fragen) == 1 and "ja" in welt.fragen[0]
    assert not welt.dateien() and not welt.aufrufe and not welt.laeufe and not welt.kataloge.abrufe
    assert "US-Dollar" in capsys.readouterr().out


def test_die_kosten_stehen_vor_der_frage(welt, testkasten, capsys):
    gesehen = []

    def eingabe(frage):
        gesehen.append(capsys.readouterr().out)
        return "nein"

    assert cli.main(["einlesen", str(testkasten[0])], anschluss=welt, eingabe=eingabe) == 1
    assert "US-Dollar" in gesehen[0] and "Tageslimit" in gesehen[0]


def test_ohne_schluessel_wird_gar_nicht_erst_gefragt(welt, testkasten, capsys):
    welt.bereit = lambda: "MISTRAL_API_KEY ist nicht gesetzt."
    assert welt.befehl("einlesen", testkasten[0]) == 2
    assert "MISTRAL_API_KEY" in capsys.readouterr().err
    assert not welt.fragen and not welt.dateien()


def test_ein_abgebrochener_lauf_wird_gemeldet(welt, testkasten, capsys):
    welt.lauf = lambda sammlung: 1
    assert welt.befehl("einlesen", testkasten[0]) == 1
    assert "noch einmal" in capsys.readouterr().err


def test_wartende_fotos_werden_mit_grund_gemeldet(welt, testkasten, capsys):
    welt.konfig.ki["tageslimit_usd"] = 0.0
    assert welt.befehl("einlesen", testkasten[0]) == 0
    text = capsys.readouterr().out
    assert "6 Fotos warten" in text and "Tageslimit" in text and not welt.aufrufe
