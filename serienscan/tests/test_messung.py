"""Zeit vom Auflegen bis zum Erkennen: was gemessen wird, welcher Grund dabeisteht, was der Bericht sagt."""
import json
import stat
from types import SimpleNamespace

import cv2
import numpy as np
import pytest

import bilder
from bilder import ANDERE, ISBN
from nachgestellt import TEXT, Fest, Strichcodes, Texterkennung, warte
from kolophon_serienscan import cli
from kolophon_serienscan.aufdruck import Lesung, Textleser, befund_im_text, isbns_im_text
from kolophon_serienscan.auswertung import Messprotokoll, bericht
from kolophon_serienscan.gruende import GRUENDE, gruende
from kolophon_serienscan.leser import Leser
from kolophon_serienscan.messung import Auflage, Blick, Messung, bildguete

JE_S = 30
ZUFALL = np.random.default_rng(0)
LEER = np.full((36, 64, 3), 100.0)
BUCH, ZWEITES, DRITTES = (ZUFALL.uniform(20, 230, (36, 64, 3)) for _ in range(3))
GRAU = np.full((1080, 1920), 120, np.uint8)
PAUSE = (LEER, 2, None, 0)


def spiele(konfig, plan, lesungen=()):
    """`plan`: (Bild, Dauer, ISBN oder None, Sekunden bis erkannt). Zurück: die Einträge."""
    eintraege, t, vorher, liegt = [], 0.0, None, None
    messung, offen = Messung(konfig, eintraege.append), list(lesungen)
    for bild, dauer, isbn, nach in plan:
        ab = t
        if bild is LEER:
            liegt = None
        while t < ab + dauer - 1e-9:
            code = isbn if isbn and t - ab >= nach else None
            neu = [z for z in offen if z.ende <= t]
            offen = [z for z in offen if z.ende > t]
            # Nach jedem Wechsel regelt die Kamera die Helligkeit nach
            hell = bild * (0.9 + 0.1 * min(1.0, t - ab))
            messung.bild(Blick(hell, GRAU, bild is not vorher, liegt is not None, False, 0, code, 0.02), neu, t)
            if code and code != liegt:
                messung.erkannt(code, "strichcode", t)
                liegt = code
            vorher, t = bild, t + 1 / JE_S
    messung.ende(t)
    return eintraege


def kurz(eintraege):
    return [(e["isbn"], e["bis_erkannt"] and round(e["bis_erkannt"]), round(e["lag"]), e["ohne_luecke"])
            for e in eintraege]


@pytest.mark.parametrize("plan,erwartet", [
    ([PAUSE, (BUCH, 4, ISBN, 1), PAUSE, (ZWEITES, 3, None, 0), PAUSE],
     [(ISBN, 1, 4, False), (None, None, 3, False)]),
    ([PAUSE, (BUCH, 4, ISBN, 1), (ZWEITES, 5, ANDERE, 2), PAUSE],
     [(ISBN, 1, 4, False), (ANDERE, 2, 5, True)]),
    ([PAUSE, (BUCH, 4, ISBN, 1), (ZWEITES, 5, None, 0), PAUSE],
     [(ISBN, 1, 4, False), (None, None, 5, True)]),
    ([PAUSE, (BUCH, 4, ISBN, 1), (DRITTES, 4, ISBN, 1), PAUSE], [(ISBN, 1, 8, False)]),
    ([PAUSE, (BUCH, 0.3, None, 0), PAUSE], []),
    ([PAUSE, (BUCH, 3, ISBN, 1)], [(ISBN, 1, 3, False)]),
], ids=["mit_luecke", "ohne_luecke", "danach_unerkannt", "dasselbe_verschoben", "nur_die_hand", "liegt_am_ende"])
def test_je_buch_ein_eintrag(konfig, plan, erwartet):
    assert kurz(spiele(konfig, plan)) == erwartet


def test_ein_buch_so_hell_wie_der_leere_karton_zaehlt(konfig):
    gleich_hell = BUCH * LEER.mean() / BUCH.mean()
    assert kurz(spiele(konfig, [PAUSE, (gleich_hell, 4, None, 0), PAUSE])) == [(None, None, 4, False)]


def test_liegt_beim_start_schon_ein_buch_lernt_die_messung_das_leere_bild_neu(konfig):
    plan = [(BUCH, 3, ISBN, 1), PAUSE, (ZWEITES, 4, ANDERE, 1), PAUSE]
    assert kurz(spiele(konfig, plan)) == [(ANDERE, 1, 4, False)]


def test_anderer_leerer_karton_wird_nach_einer_weile_gelernt(konfig):
    lesungen = [Lesung(t, t, t + 0.5, "kein_text", None, "") for t in range(3, 40, 3)]
    plan = [PAUSE, (DRITTES, 30, None, 0), (BUCH, 4, ISBN, 1), (DRITTES, 2, None, 0)]
    assert kurz(spiele(konfig, plan, lesungen))[1:] == [(ISBN, 1, 4, False)]


def test_eine_lesung_gehoert_zum_buch_auf_ihrem_bild(konfig):
    spaet = Lesung(4.0, 4.0, 7.0, "zwei_isbn", None, "vom ersten Buch")
    eigene = Lesung(7.5, 7.5, 8.0, "kein_text", None, "")
    eintraege = spiele(konfig, [PAUSE, (BUCH, 4, None, 0), (LEER, 0.5, None, 0), (ZWEITES, 4, None, 0), PAUSE],
                       [spaet, eigene])
    assert [e["befunde"] for e in eintraege] == [[], ["kein_text"]]


def lesung(befund, beginn=0.5, ende=1.0):
    return Lesung(beginn, beginn, ende, befund, None, "")


def auflage(**felder):
    return Auflage(0.0, **{"ruhezeit": 6.0, "guete": [(1.6, 0.0, 150.0)], "bildzeiten": [0.03], **felder})


@pytest.mark.parametrize("felder,lesungen,erwartet", [
    ({"isbn": ISBN, "art": "strichcode", "erkannt": 1.0}, [], []),
    ({}, [], ["textlesen"]),
    ({"isbn": ISBN, "art": "aufdruck", "erkannt": 6.0}, [lesung("gelesen", 3, 4)], ["textlesen"]),
    ({}, [lesung("issn")], ["issn"]),
    ({"isbn": ISBN, "art": "aufdruck", "erkannt": 6.0}, [lesung("issn")], ["unklar"]),
    ({}, [lesung("reclam")], ["reclam"]),
    ({}, [lesung("zwei_isbn"), lesung("kein_text")], ["zwei_isbn"]),
    ({}, [lesung("nummer_ungueltig")], ["nummer_ungueltig"]),
    ({}, [lesung("gelesen")], ["einmal_gelesen"]),
    ({"breiten": [150.0] * 9}, [lesung("kein_text")], ["code_schmal", "kein_text"]),
    ({"breiten": [1000.0] * 9}, [lesung("kein_text")], ["code_breit", "kein_text"]),
    ({"breiten": [400.0] * 9}, [lesung("keine_nummer")], ["code_unlesbar", "keine_nummer"]),
    ({"sucht": 2.0}, [lesung("kein_text")], ["scharfstellen", "kein_text"]),
    ({"ruhezeit": 1.0}, [lesung("keine_nummer")], ["verwackelt", "keine_nummer"]),
    ({"guete": [(1.5, 0.0, 20.0)]}, [lesung("kein_text")], ["dunkel", "kein_text"]),
    ({"guete": [(1.5, 0.1, 150.0)]}, [lesung("kein_text")], ["lichtfleck", "kein_text"]),
    ({"guete": [(1.05, 0.0, 150.0)]}, [lesung("kein_text")], ["unscharf", "kein_text"]),
    ({"bildzeiten": [0.3]}, [lesung("kein_text")], ["rechner", "kein_text"]),
    ({}, [lesung("kein_text", 0.5, 4.0)], ["rechner", "kein_text"]),
])
def test_grund(konfig, felder, lesungen, erwartet):
    assert gruende(auflage(**felder), lesungen, felder.get("erkannt", 6.0), konfig) == erwartet
    assert set(erwartet) <= set(GRUENDE)


@pytest.mark.parametrize("texte,kennzeichen,erwartet", [
    ([], None, "kein_text"),
    (["Der Garten der Zahlen"], None, "keine_nummer"),
    (["Tel. 01 000 00 00"], None, "keine_nummer"),
    ([TEXT], None, "gelesen"),
    (["ISBN 978-3-00-000000-4"], None, "nummer_ungueltig"),  # falsche Prüfziffer
    (["ISBN 978-3-00-0"], None, "nummer_ungueltig"),
    (["ISSN 1234-5679"], SimpleNamespace(art="issn"), "issn"),
])
def test_befund_einer_lesung(texte, kennzeichen, erwartet):
    assert befund_im_text(texte, isbns_im_text(texte), kennzeichen) == erwartet


@pytest.mark.parametrize("groesse", [30, 90])
def test_schaerfe_haengt_nicht_an_der_menge_des_texts(konfig, groesse):
    scharf = bilder.grau_rot(bilder.mittig(bilder.aufdruck(TEXT, groesse)))
    unscharf = cv2.GaussianBlur(scharf, (0, 0), 9)
    assert bildguete(unscharf)[0] < konfig["messung"]["unscharf"] < bildguete(scharf)[0]


def leser_mit(konfig, schreibe, ocr, strichcodes):
    uhr = SimpleNamespace(jetzt=0.0)
    text = Textleser(ocr, 2, 2, uhr=lambda: uhr.jetzt)
    return uhr, text, Leser(konfig["lesen"], strichcodes, text, Fest(), Messung(konfig, schreibe))


def test_leser_misst_ein_buch_mit_aufdruck(konfig):
    """Der ganze Weg im Leser: leer, Buch, leer."""
    eintraege = []
    uhr, text, leser = leser_mit(konfig, eintraege.append, Texterkennung([TEXT], [TEXT]), Strichcodes())
    leer = bilder.kamerabild()
    buch = bilder.kamerabild((np.full((700, 1900, 3), 240, np.uint8), 0, 0), (bilder.aufdruck(TEXT), 600, 300))
    # Beim leeren Karton gibt es nichts zu lesen: Die vorgegebenen Lesungen gelten dem Buch
    for n, bild in enumerate([leer] * 20 + [buch] * 30 + [leer] * 10):
        uhr.jetzt = n * 0.1
        leser.verarbeite(bild, uhr.jetzt)
        if bild is buch:
            text.abarbeiten()
        else:
            text._auftrag = None
    (e,) = eintraege
    assert (e["ergebnis"], e["isbn"], e["art"], e["befunde"][:2]) == ("isbn", ISBN, "aufdruck", ["gelesen"] * 2)
    assert 0.4 < e["bis_erkannt"] < 1.5 and 2.5 < e["lag"] < 3.3


def test_ein_fehler_in_der_messung_haelt_das_scannen_nicht_auf(konfig, capsys):
    def kaputt(eintrag):
        raise RuntimeError

    _, _, leser = leser_mit(konfig, kaputt, Texterkennung(), Strichcodes({ISBN}, {ISBN}, {ANDERE}, {ANDERE}))
    leser._messung.bild = kaputt
    assert [leser.verarbeite(bilder.kamerabild(), n * 0.1) for n in range(4)] == [None, ISBN, None, ANDERE]
    assert capsys.readouterr().out.count("Zeitmessung ist ausgefallen") == 1


def test_beim_scannen_laeuft_die_messung_von_selbst_mit(aufbau):
    eintraege = []
    aufbau.betrieb._miss = eintraege.append
    aufbau.betrieb.an()
    warte(lambda: aufbau.betrieb._leser._messung._leer is not None)
    buch = bilder.kamerabild((np.full((700, 1900, 3), 240, np.uint8), 0, 0), (bilder.strichcode(ISBN), 700, 200))
    aufbau.kamera.zeige(buch)
    warte(lambda: aufbau.betrieb.liegt)
    aufbau.kamera.zeige(bilder.kamerabild())
    (e,) = warte(lambda: eintraege)
    assert (e["ergebnis"], e["isbn"], e["art"]) == ("isbn", ISBN, "strichcode") and e["bis_erkannt"] <= e["lag"]


def test_auswertung_braucht_weder_schluessel_noch_server(tmp_path, capsys):
    Messprotokoll(tmp_path / "messung")(eintrag())
    fehlt = str(tmp_path / "kein.token")
    assert cli.main(["--auswertung", "--daten", str(tmp_path), "--schluesseldatei", fehlt]) == 0
    assert "Strichcode: 1 erkannt" in capsys.readouterr().out


def eintrag(**felder):
    return {"zeit": "2026-01-02T10:00:00+00:00", "ergebnis": "isbn", "isbn": ISBN, "art": "strichcode",
            "bis_erkannt": 0.8, "lag": 2.0, "gruende": [], **felder}


def test_protokoll_und_bericht(tmp_path):
    ordner = tmp_path / "messung"
    protokoll = Messprotokoll(ordner)
    protokoll(eintrag())
    protokoll(eintrag(art="aufdruck", isbn=ANDERE, bis_erkannt=5.25, gruende=["textlesen"]))
    protokoll(eintrag(ergebnis="nichts", isbn=None, art=None, bis_erkannt=None, lag=12.0, gruende=["unscharf"]))
    protokoll(eintrag(ergebnis="heft", isbn=None, art="issn", bis_erkannt=4.0, gruende=["issn"]))
    (datei,) = ordner.iterdir()
    assert stat.S_IMODE(datei.stat().st_mode) == 0o600 and datei.name == "2026-01-02.jsonl"
    with datei.open("a") as f:
        f.write('{"halb')
    text = bericht(ordner)
    assert "4 aufgelegt" in text and "Strichcode: 1 erkannt, Mitte 0,8 s" in text
    assert "nicht erkannt: 1, zusammen 12,0 s" in text and "1 × Bild unscharf" in text
    assert text.index("12,0 s  nicht erkannt") < text.index(f"{ANDERE}: Texterkennung")


def test_bericht_ohne_messung(tmp_path):
    assert "Noch keine Messung" in bericht(tmp_path / "fehlt")


def test_protokoll_ueberlebt_einen_unbeschreibbaren_ordner(tmp_path, capsys):
    (tmp_path / "datei").write_text("")
    protokoll = Messprotokoll(tmp_path / "datei" / "messung")
    protokoll(eintrag())
    protokoll(eintrag())
    assert capsys.readouterr().out.count("nicht speichern") == 1


def test_eintrag_ist_json(konfig):
    (e,) = spiele(konfig, [PAUSE, (BUCH, 4, ISBN, 1), PAUSE])
    assert json.loads(json.dumps(e)) == e
