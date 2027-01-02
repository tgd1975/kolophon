"""Reihenfolge, frühere Belege und Lücken, mit wenigen künstlichen Zeilen."""
import json
from datetime import UTC, datetime, timedelta

from kolophon_core.lebenslauf import GEBRAUCHT, Sammlung, gewendete_eingabe, lebenslauf

T = datetime(2030, 3, 4, tzinfo=UTC)
ORT = {"raum": None, "kasten": "K1", "boden": "B1", "reihe": None, "position": 1}


def um(minuten):
    return T + timedelta(minutes=minuten)


def sammlung(**zeilen):
    return Sammlung({t: zeilen.get(t, []) for t in GEBRAUCHT})


def antwort(eingabe, minuten, versuch=1, *, aufgabe="ruecken_lesen", roh="{}", **anders):
    return {"ki_antwort": f"{aufgabe}-{eingabe[:4]}-{versuch}", "aufgabe": aufgabe, "eingabe": eingabe, "modell": "m",
            "prompt_version": "1", "versuch": versuch, "gueltig": True, "rohantwort": roh, "zeitpunkt": um(minuten),
            "eingabe_token": 1, "ausgabe_token": 1, "kosten_usd": 0.5} | anders


def fund(sha="aa", kennung="f1"):
    return {"buchruecken": kennung, "bild": "b1", "aufnahme": "x1", "x": 0.1, "y": 0.2, "breite": 0.3, "hoehe": 0.4,
            "winkel": 0.0, "boden_im_bild": 1, "sha256": sha, "gefunden": um(1)}


FOTO = {"bild": "b1", "datei": "bilder/foto.jpg", "aufgenommen": T, "kasten": "K1", "boden": None}


def exemplar(**anders):
    return {"exemplar": "e1", "buchruecken": ["f1"], "aufnahme": "x1", "ausgabe": None, "status": "offen",
            "erkennung": "sicher", "bestaetigt": False, "ruecken_sha256": "aa"} | anders


def fassung(nummer, minuten, **daten):
    leer = dict.fromkeys(("titel", "autor", "verlag", "sprache", "ausgabe", "erkennung", "ruecken_bild"))
    return {"art": "buch", "kennung": "e1", "nummer": nummer, "geloescht": False, "zeitpunkt": um(minuten),
            "daten": json.dumps(leer | {"bestaetigt": False, "vorgemerkt": False, "standort": ORT} | daten)}


def lauf(beginn, vorige, letzte):
    return {"beginn": um(beginn), "programm": f"p{beginn}", "vorige_rueckmeldung": vorige, "letzte_rueckmeldung": letzte}


def test_gleichzeitige_versuche_stehen_der_reihe_nach():
    s = sammlung(exemplare=[exemplar()], fotos=[FOTO], buchruecken=[fund()], ki_antworten=[
        antwort("aa", 5, 2), antwort("aa", 5, 1, gueltig=False, roh=None), antwort(gewendete_eingabe("aa"), 5)])
    gefragt = [e for e in lebenslauf(s, "e1").eintraege if e.art == "gefragt"]
    assert [(e.daten["versuch"], e.daten["gewendet"]) for e in gefragt][-1] == (2, False)
    assert {e.daten["gewendet"] for e in gefragt} == {True, False}


def test_eine_fassung_steht_nach_den_antworten_ihres_laufs():
    s = sammlung(
        exemplare=[exemplar()], fotos=[FOTO], buchruecken=[fund()],
        ki_antworten=[antwort("aa", 12), antwort("aa", 25, 2)],
        rueckmeldungen=[fassung(1, 0, titel="Alt"), fassung(2, 0, titel="Neu")],
        laeufe=[lauf(20, 1, 2), lauf(10, 0, 1)])
    eintraege = [e for e in lebenslauf(s, "e1").eintraege if e.art in ("gefragt", "fassung")]
    assert [e.art for e in eintraege] == ["gefragt", "fassung", "gefragt", "fassung"]
    assert [e.zeitpunkt for e in eintraege if e.art == "fassung"] == [um(10), um(20)]
    assert eintraege[-1].daten["geaendert"] == {"titel": {"alt": "Alt", "neu": "Neu"}}
    assert eintraege[-1].daten["programm"] == "p20"


def test_ein_geloeschtes_buch_und_seine_letzten_angaben():
    weg = fassung(2, 1) | {"geloescht": True, "daten": None}
    l = lebenslauf(sammlung(rueckmeldungen=[fassung(1, 0, titel="Alt"), weg]), "e1")
    assert l.eintraege[-1].daten["geloescht"] and l.eintraege[-1].daten["geaendert"]["titel"]["neu"] is None
    assert (l.jetzt["vorhanden"], l.jetzt["titel"], l.bild) == (False, "Alt", None)


def test_umgestellt_mit_beiden_rueckenbildern():
    sichtung = {"sichtung": "s1", "zeitpunkt": um(3), "exemplar": "e1", "entscheidung": "umgestellt", "umstellung": "u1",
                "umgestelltes_exemplar": "e1", "von": json.dumps(ORT), "nach": json.dumps(ORT | {"kasten": "K2"}),
                "vergleich": "passt", "ruecken_vorher": "aa", "ruecken_nachher": "bb"}
    s = sammlung(exemplare=[exemplar()], sichtungen=[sichtung, sichtung | {"umstellung": None}])
    (e,) = lebenslauf(s, "e1").eintraege
    assert (e.art, e.daten["nach"]["kasten"], e.frueher) == ("umgestellt", "K2", False)
    assert [(b.art, b.datei) for b in e.bilder] == [("vorher", "bilder/aa.jpg"), ("nachher", "bilder/bb.jpg")]


def test_getrennt_nach_dem_umstellen_ist_ein_frueherer_beleg():
    sichtung = {"sichtung": "s1", "zeitpunkt": um(3), "exemplar": "e2", "entscheidung": "antwort", "umstellung": "u1",
                "umgestelltes_exemplar": "e1", "von": None, "nach": None, "vergleich": None, "ruecken_vorher": None,
                "ruecken_nachher": None}
    (e,) = lebenslauf(sammlung(exemplare=[exemplar()], sichtungen=[sichtung]), "e1").eintraege
    assert e.frueher and e.bilder == ()


def test_das_gesendete_bild_ersetzt_den_ausschnitt_nur_wenn_es_mitgeschrieben_ist():
    zeilen = dict(exemplare=[exemplar()], fotos=[FOTO], buchruecken=[fund()], ki_antworten=[antwort("aa", 5)])
    bild = lambda **mehr: next(
        e for e in lebenslauf(sammlung(**zeilen, **mehr), "e1").eintraege if e.art == "gefragt").bilder[0]
    assert (bild().art, bild().datei) == ("ausschnitt", "bilder/aa.jpg")
    frage = {"aufgabe": "ruecken_lesen", "eingabe": "aa", "inhalt": "i", "text": None, "bild_sha256": "zz",
             "nachgetragen": False}
    aufruf = {"ki_antwort": "ruecken_lesen-aa-1", "inhalt": "i", "prompt_sha256": "p", "gedanken": "hm"}
    gesendet = bild(ki_eingaben=[frage], ki_aufrufe=[aufruf])
    assert (gesendet.art, gesendet.datei) == ("gefragt", "bilder/zz.jpg")


def _korrigiert(kennung, minuten, feld, wert):
    daten = {"exemplar": "e1", "feld": feld, "wert": wert}
    ereignis = {"ereignis": kennung, "art": "angabe_korrigiert", "geraet": "g", "zeitpunkt": um(minuten),
                "empfangen": um(minuten), "daten": json.dumps(daten)}
    korrektur = {"ereignis": kennung, "exemplar": "e1", "feld": feld, "wert": json.dumps(wert), "zeitpunkt": um(minuten)}
    return ereignis, korrektur, {"exemplar": "e1", "art": "ereignis", "beleg": kennung}


def test_der_wert_davor_kommt_aus_der_fassung_dann_aus_der_korrektur():
    eingaben = [_korrigiert("k1", 5, "titel", "Zwei"), _korrigiert("k2", 6, "titel", "Drei"),
                _korrigiert("k3", 7, "widmung", "für dich")]
    ereignisse, korrekturen, spuren = map(list, zip(*eingaben))
    s = sammlung(exemplare=[exemplar()], ereignisse=ereignisse, korrekturen=korrekturen, spuren=spuren,
                 rueckmeldungen=[fassung(1, 0, titel="Eins"), fassung(2, 6, titel="Drei")])
    daten = {e.beleg: e.daten for e in lebenslauf(s, "e1").eintraege if e.art == "eingabe"}
    assert (daten["k1"]["vorher"], daten["k2"]["vorher"]) == ("Eins", "Zwei")
    assert "vorher" not in daten["k3"], "unbekannt ist nicht leer"


def test_eine_umgeleitete_eingabe_ist_beim_ersten_buch_frueher():
    ereignis, korrektur, spur = _korrigiert("k1", 5, "titel", "Zwei")
    s = sammlung(exemplare=[exemplar(), exemplar(exemplar="e2")], ereignisse=[ereignis],
                 korrekturen=[korrektur | {"exemplar": "e2"}], spuren=[spur, spur | {"exemplar": "e2"}])
    assert [next(e for e in lebenslauf(s, k).eintraege if e.art == "eingabe").frueher for k in ("e1", "e2")] == [
        True, False]
