"""Zeit vom Auflegen bis zum Erkennen: was gemessen wird, welcher Grund dabeisteht, was der Bericht sagt."""
import json
import stat
from datetime import datetime
from types import SimpleNamespace

import cv2
import numpy as np
import pytest

import bilder
from bilder import ANDERE, ISBN
from nachgestellt import TEXT, TEXT_ANDERE, Fest, Strichcodes, Texterkennung, warte
from kolophon_core.hefte import Kennzeichen
from kolophon_serienscan import aufdruck, cli, einstellungen
from kolophon_serienscan.aufdruck import Lesung, Textleser, befund_im_text, isbns_im_text, nur_nummern
from kolophon_serienscan.auswertung import Messprotokoll, bericht
from kolophon_serienscan.buchwechsel import Buchwechsel
from kolophon_serienscan.gruende import GRUENDE, gruende
from kolophon_serienscan.leser import Leser
from kolophon_serienscan.messung import Auflage, Blick, Messung, bildguete
from kolophon_serienscan.schaerfe import Unschaerfen

JE_S = 30
HEFT = Kennzeichen("issn", "12345679")
ZUFALL = np.random.default_rng(0)
LEER = np.full((36, 64, 3), 100.0)


def _buch(*farbe):
    """Ein Umschlag in einer Farbe, mit Muster."""
    return np.clip(ZUFALL.uniform(0.5, 1.2, (36, 64, 1)) * farbe, 0, 255)


BUCH, ZWEITES, DRITTES = _buch(200, 60, 40), _buch(40, 190, 60), _buch(60, 60, 210)
VERSCHOBEN = np.roll(BUCH, (7, 20), (0, 1))
GRAU = np.full((1080, 1920), 120, np.uint8)
LEERBILD = bilder.kamerabild()
PAUSE = (LEER, 2, None, 0)


def spiele(konfig, plan, lesungen=(), unruhig=False, sucht=False, rauschen=0.0):
    """`plan`: (Bild, Dauer, ISBN, Kennzeichen, Menge zur Wahl oder None, Sekunden bis erkannt). Zurück:
    die Einträge."""
    eintraege, t, vorher, liegt, gelesen = [], 0.0, None, None, 0.0
    messung, offen = Messung(konfig, eintraege.append), list(lesungen)
    for bild, dauer, isbn, nach in plan:
        ab = t
        while t < ab + dauer - 1e-9:
            code = isbn if isbn and t - ab >= nach else None
            if code:
                gelesen = t
            elif t - gelesen > konfig["lesen"]["weg_sekunden"]:
                liegt = None
            neu = [z for z in offen if z.ende <= t]
            offen = [z for z in offen if z.ende > t]
            # Nach jedem Wechsel regelt die Kamera die Helligkeit nach
            hell = bild * (0.9 + 0.1 * min(1.0, t - ab)) + ZUFALL.uniform(-rauschen, rauschen, bild.shape)
            messung.bild(Blick(hell, GRAU, bild is not vorher or unruhig and bild is not LEER,
                               liegt is not None, sucht, 0, code if isinstance(code, str) else None, 0.02), neu, t)
            if code and code != liegt:
                if isinstance(code, frozenset):
                    messung.auswahl(code, t)
                else:
                    messung.heft(code, t) if isinstance(code, Kennzeichen) else messung.erkannt(code, "strichcode", t)
                liegt = code
            vorher, t = bild, t + 1 / JE_S
    messung.ende()
    return eintraege


def kurz(eintraege):
    return [(e["isbn"], None if e["bis_erkannt"] is None else round(e["bis_erkannt"]), round(e["lag"]), e["ohne_luecke"])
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
    ([PAUSE, (BUCH, 5, None, 0), (ZWEITES, 4, ISBN, 1), PAUSE],
     [(None, None, 5, False), (ISBN, 1, 4, True)]),
    ([PAUSE, (BUCH, 5, None, 0), (ZWEITES, 4, ISBN, 0.1), PAUSE],
     [(None, None, 5, False), (ISBN, 0, 4, True)]),
    ([PAUSE, (BUCH, 5, None, 0), (VERSCHOBEN, 5, ISBN, 1), PAUSE], [(ISBN, 6, 10, False)]),
    ([PAUSE, (BUCH, 2, ISBN, 0), PAUSE], [(ISBN, 0, 2, False)]),
    ([PAUSE, (BUCH, 4, ISBN, 1), (BUCH, 4, ANDERE, 1), PAUSE],
     [(ISBN, 1, 5, False), (ANDERE, None, 3, True)]),
], ids=["mit_luecke", "ohne_luecke", "danach_unerkannt", "dasselbe_verschoben", "nur_die_hand", "liegt_am_ende",
        "unerkannt_dann_gleich_das_naechste", "naechstes_gezaehlt_bevor_der_wechsel_feststeht",
        "unerkannt_und_verschoben", "strichcode_im_ersten_bild", "gleich_aussehender_band"])
def test_je_buch_ein_eintrag(konfig, plan, erwartet):
    assert kurz(spiele(konfig, plan)) == erwartet


def test_drei_unscharfe_buecher_bringen_den_rat_zum_scharfstellen(konfig):
    """Mit den Zeilen, die hier wirklich geschrieben werden; das Bild dazu hat keine einzige Kante."""
    unscharfe = Unschaerfen(konfig)
    for e in spiele(konfig, [PAUSE, (BUCH, 3, None, 0), PAUSE, (ZWEITES, 3, None, 0), PAUSE, (DRITTES, 3, None, 0), PAUSE]):
        assert unscharfe.rat == ""
        unscharfe.buch(e)
    assert unscharfe.rat


def test_ein_buch_so_hell_wie_der_leere_karton_zaehlt(konfig):
    gleich_hell = BUCH * LEER.mean() / BUCH.mean()
    assert gleich_hell.mean() == pytest.approx(LEER.mean())
    assert kurz(spiele(konfig, [PAUSE, (gleich_hell, 4, None, 0), PAUSE])) == [(None, None, 4, False)]


def test_liegt_beim_start_schon_ein_buch_lernt_die_messung_das_leere_bild_neu(konfig):
    plan = [(BUCH, 3, ISBN, 1), PAUSE, (ZWEITES, 4, ANDERE, 1), PAUSE]
    assert kurz(spiele(konfig, plan)) == [(ANDERE, 1, 4, False)]


def test_liegt_beim_start_ein_unerkanntes_buch_stimmen_die_naechsten_zeiten_trotzdem(konfig):
    """Das Buch gilt als leerer Karton. Der echte fällt auf, weil er wiederkehrt, und zählt nicht als Buch."""
    plan = [(DRITTES, 3, None, 0), PAUSE, (BUCH, 4, ISBN, 1), PAUSE, (ZWEITES, 4, ANDERE, 1), PAUSE]
    assert [k[:3] for k in kurz(spiele(konfig, plan))] == [(ISBN, 1, 4), (ANDERE, 1, 4)]


def test_dasselbe_unlesbare_buch_zweimal_ist_kein_leerer_karton(konfig):
    plan = [PAUSE, (BUCH, 4, None, 0), PAUSE, (ZWEITES, 4, ISBN, 1), PAUSE, (BUCH, 4, None, 0), PAUSE]
    assert [k[:3] for k in kurz(spiele(konfig, plan))] == [(None, None, 4), (ISBN, 1, 4), (None, None, 4)]


def test_langsames_wegnehmen_ist_kein_eigenes_buch(konfig):
    hand = [(np.roll(DRITTES, n * 5, 1), 1 / JE_S, None, 0) for n in range(JE_S)]
    assert [k[0] for k in kurz(spiele(konfig, [PAUSE, (BUCH, 3, ISBN, 1), *hand, PAUSE]))] == [ISBN]


def test_eine_lesung_gehoert_zum_buch_auf_ihrem_bild(konfig):
    spaet = Lesung(4.0, 4.0, 7.0, "zwei_isbn", None, "9 vom ersten Buch")
    eigene = Lesung(7.5, 7.5, 8.0, "kein_text", None, "")
    eintraege = spiele(konfig, [PAUSE, (BUCH, 4, None, 0), (LEER, 0.5, None, 0), (ZWEITES, 4, None, 0), PAUSE],
                       [spaet, eigene])
    assert [e["befunde"] for e in eintraege] == [["zwei_isbn"], ["kein_text"]]


def test_der_leere_karton_darf_rauschen(konfig):
    plan = [PAUSE, (BUCH, 4, ISBN, 1), PAUSE, (ZWEITES, 4, ANDERE, 1), PAUSE]
    assert kurz(spiele(konfig, plan, rauschen=12.0)) == [(ISBN, 1, 4, False), (ANDERE, 1, 4, False)]


def _form_abstand(a, b):
    return float(abs(a.mean(axis=2) / a.mean() - b.mean(axis=2) / b.mean()).mean())


def test_ein_fast_leeres_bild_beendet_das_buch_nicht(konfig):
    """Zwischen `frei` und `belegt` bleibt es, wie es war."""
    k = konfig["messung"]
    halb = next(b for b in (LEER + a * (BUCH - LEER) for a in np.linspace(0, 1, 50))
                if k["frei"] + 0.02 < _form_abstand(b, LEER) < k["belegt"] - 0.02)
    plan = [PAUSE, (BUCH, 3, ISBN, 1), (halb, 1, None, 0), (BUCH, 3, None, 0), PAUSE]
    assert kurz(spiele(konfig, plan)) == [(ISBN, 1, 7, False)]


def test_aendert_sich_langsam_das_licht_liegt_kein_buch_da(konfig):
    schraeg = np.linspace(-50, 50, 64)[None, :, None]
    plan = [PAUSE, *((LEER + schraeg * n / 40, 0.5, None, 0) for n in range(41))]
    assert _form_abstand(plan[-1][0], LEER) > konfig["messung"]["belegt"]
    assert spiele(konfig, plan) == []


HAND = np.where(np.arange(64)[None, :, None] < 40, _buch(150, 170, 220), BUCH)  # ruht über dem Buch
RUECKEN = _buch(90, 160, 200)


def _text(ab):
    return Lesung(ab, ab, ab + 0.4, "keine_nummer", None, "")


@pytest.mark.parametrize("plan,lesungen,erwartet", [
    ([(BUCH, 5, None, 0), (HAND, 1, None, 0), (BUCH, 3, None, 0)], [_text(3)], [(None, None, 9)]),
    ([(BUCH, 5, None, 0), (HAND, 1, None, 0), (BUCH, 3, ISBN, 1)], [], [(ISBN, 7, 9)]),
    ([(BUCH, 5, None, 0), (HAND, 1, ISBN, 0.4), (BUCH, 3, ISBN, 0)], [], [(ISBN, 5, 9)]),
    ([(BUCH, 5, None, 0), (HAND, 1, ISBN, 0.4), (BUCH, 3, ISBN, 0.5)], [], [(ISBN, 5, 9)]),
    ([(BUCH, 3, ISBN, 1), (HAND, 1, None, 0), (BUCH, 3, None, 0)], [], [(ISBN, 1, 7)]),
    ([(BUCH, 5, None, 0), (DRITTES, 4, ISBN, 1), (BUCH, 4, None, 0)], [_text(3)],
     [(None, None, 5), (ISBN, 1, 4), (None, None, 4)]),
    ([(BUCH, 5, None, 0), (VERSCHOBEN, 4, ISBN, 0)], [], [(ISBN, 5, 9)]),
    ([(BUCH, 5, None, 0), (VERSCHOBEN, 4, ISBN, 0.1)], [], [(ISBN, 5, 9)]),
    ([(BUCH, 5, None, 0), (np.roll(HAND, 3, 1), 0.2, None, 0), (VERSCHOBEN, 4, ISBN, 0.1)], [], [(ISBN, 5, 9)]),
], ids=["hand_unerkannt", "hand_dann_erkannt", "gezaehlt_mit_der_hand_im_bild",
        "mit_der_hand_gezaehlt_danach_kurz_nichts", "hand_nach_dem_erkennen", "wieder_dasselbe_lesbare_buch",
        "gerueckt_und_sofort_gezaehlt", "gerueckt_und_gleich_gezaehlt", "gerueckt_mit_hand"])
def test_hand_und_zurechtruecken_machen_aus_einem_buch_keine_zwei(konfig, plan, lesungen, erwartet):
    """Danach stimmt auch der leere Karton noch: Das nächste Buch wird richtig gemessen."""
    eintraege = spiele(konfig, [PAUSE, *plan, PAUSE, (ZWEITES, 4, ANDERE, 1), PAUSE], lesungen)
    assert [k[:3] for k in kurz(eintraege)] == [*erwartet, (ANDERE, 1, 4)]


def _andere_farbe(bild):
    """Dasselbe Bild in Graustufen, in ganz anderen Farben: der nächste Band einer Reihe."""
    return np.repeat(bild.mean(axis=2, keepdims=True), 3, axis=2) * [0.1, 0.3, 2.6]


@pytest.mark.parametrize("drittes", [_andere_farbe(BUCH), BUCH], ids=["naechster_band", "gleichfarbiger_band"])
def test_ein_anderes_buch_zwischen_zwei_aehnlichen_bleibt_ein_eigenes(konfig, drittes):
    plan = [PAUSE, (BUCH, 4, None, 0), (ZWEITES, 4, None, 0), (drittes, 4, ISBN, 2), PAUSE]
    eintraege = kurz(spiele(konfig, plan, [_text(3), _text(7)]))
    assert [k[:3] for k in eintraege] == [(None, None, 4), (None, None, 4), (ISBN, 2, 4)]


def test_ein_kurz_gezeigtes_buch_zwischen_zwei_baenden_bleibt_ein_eigenes(konfig):
    plan = [PAUSE, (BUCH, 4, None, 0), (ZWEITES, 1.5, None, 0), (_andere_farbe(BUCH), 4, None, 0), PAUSE]
    assert len(spiele(konfig, plan, [_text(3), _text(6.5), _text(9)])) == 3


def test_zwei_hefte_ohne_pause_bleiben_zwei(konfig):
    plan = [PAUSE, (BUCH, 4, HEFT, 1), (DRITTES, 4, None, 0), PAUSE]
    lesung_danach = Lesung(6.5, 6.5, 7.0, "issn", None, "ISSN 0000-0019", Kennzeichen("issn", "00000019"))
    assert [round(e["lag"]) for e in spiele(konfig, plan, [lesung_danach])] == [4, 4]


def test_ohne_text_und_ohne_gezaehltes_buch_gilt_kein_buch_als_leerer_karton(konfig):
    plan = [PAUSE, (BUCH, 5, None, 0), (HAND, 1, None, 0), (BUCH, 3, None, 0), PAUSE, (ZWEITES, 4, ANDERE, 1), PAUSE]
    eintraege = kurz(spiele(konfig, plan))
    assert eintraege[0][2] == 5 and eintraege[-1][:3] == (ANDERE, 1, 4)


@pytest.mark.parametrize("nummer,lesung_danach", [
    (ISBN, Lesung(6.5, 6.5, 7.0, "gelesen", ISBN, TEXT)),
    (HEFT, Lesung(6.5, 6.5, 7.0, "issn", None, "ISSN 1234-5679", HEFT)),
])
def test_stark_verschoben_und_wieder_gelesen_bleibt_ein_eintrag(konfig, nummer, lesung_danach):
    (e,) = spiele(konfig, [PAUSE, (BUCH, 4, nummer, 1), (DRITTES, 4, None, 0), PAUSE], [lesung_danach])
    assert (round(e["bis_erkannt"]), round(e["lag"])) == (1, 8)
    assert e["isbn"] == nummer if nummer == ISBN else e["art"] == "issn"


def test_die_werte_im_eintrag_stimmen(konfig):
    lesungen = [Lesung(2.5, 2.6, 3.6, "kein_text", None, ""), Lesung(4.0, 4.1, 5.1, "gelesen", ISBN, TEXT)]
    (e,) = spiele(konfig, [PAUSE, (BUCH, 6, ISBN, 5), PAUSE], lesungen)
    zeiten = [e[n] for n in ("bis_ruhig", "bis_erste_lesung", "bis_erster_text", "bis_erkannt", "lesezeit", "lag")]
    assert zeiten == pytest.approx([0.13, 0.6, 3.1, 5.0, 2.0, 6.0], abs=0.07)
    assert (e["lesungen"], e["befunde"], e["text"]) == (2, ["kein_text", "gelesen"], TEXT)
    assert (e["bewegungen"], e["nochmals"], e["bildzeit_ms"], e["scharfstellen"]) == (0, 0, 20, 0)
    # Aufgelegt bei Sekunde 2 von 10
    assert (datetime.now().astimezone() - datetime.fromisoformat(e["zeit"])).total_seconds() == pytest.approx(8, abs=2)


@pytest.mark.parametrize("umstand,grund", [({}, None), ({"unruhig": True}, "verwackelt"), ({"sucht": True}, "scharfstellen")])
def test_gruende_kommen_aus_dem_was_zu_sehen_war(konfig, umstand, grund):
    """Eine Bewegung am Anfang genügt nicht für „lag nicht ruhig“."""
    lesungen = [Lesung(t, t, t + 0.5, "kein_text", None, "") for t in (3.0, 4.0, 5.0)]
    plan = [PAUSE, (BUCH, 1, None, 0), (BUCH.copy(), 5, None, 0), PAUSE]
    eintraege = spiele(konfig, plan, lesungen, **umstand)
    if umstand.get("unruhig"):
        assert eintraege == []  # nie ruhig und nichts gezählt: kein Buch, nur Bewegung
        eintraege = spiele(konfig, [PAUSE, (BUCH, 6, ISBN, 5), PAUSE], lesungen, **umstand)
    (e,) = eintraege
    assert {"verwackelt", "scharfstellen"} & set(e["gruende"]) == ({grund} if grund else set())


def test_lesungen_nach_dem_erkennen_zaehlen_nicht_mit(konfig):
    lesungen = [Lesung(2.5, 2.5, 2.8, "kein_text", None, ""), Lesung(4.0, 4.0, 4.5, "keine_nummer", None, "")]
    (e,) = spiele(konfig, [PAUSE, (BUCH, 4, ISBN, 1), PAUSE], lesungen)
    assert e["befunde"] == ["kein_text"]


def test_textleser_merkt_sich_wann_das_bild_kam():
    uhr = SimpleNamespace(jetzt=1.0)
    text = Textleser(Texterkennung([TEXT]), 2, 2, 3, uhr=lambda: uhr.jetzt)
    text.gib(GRAU)
    uhr.jetzt = 3.0
    text.abarbeiten()
    (z,) = text.lesungen
    assert (z.gegeben, z.beginn, z.befund, z.isbn) == (1.0, 3.0, "gelesen", ISBN)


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
    ([TEXT, TEXT_ANDERE], None, "zwei_isbn"),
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
    text = Textleser(ocr, 2, 2, 3, uhr=lambda: uhr.jetzt)
    return uhr, text, Leser(konfig["lesen"], strichcodes, text, Fest(), Messung(konfig, schreibe),
                            wechsel=Buchwechsel(konfig))


@pytest.mark.parametrize("zeile,ergebnis,nummer,art", [
    (TEXT, "isbn", ISBN, "aufdruck"),
    ("ISSN 1234-5679", "heft", None, "issn"),
])
def test_leser_misst_was_der_aufdruck_zeigt(konfig, zeile, ergebnis, nummer, art):
    """Der ganze Weg im Leser: leer, Buch oder Heft, leer."""
    eintraege = []
    uhr, text, leser = leser_mit(konfig, eintraege.append, Texterkennung(*[[zeile]] * 20), Strichcodes())
    leer = bilder.kamerabild()
    buch = bilder.kamerabild((np.full((700, 1900, 3), 240, np.uint8), 0, 0), (bilder.aufdruck(zeile), 600, 300))
    for n, bild in enumerate([leer] * 20 + [buch] * 30 + [leer] * 10):
        uhr.jetzt = n * 0.1
        leser.verarbeite(bild, uhr.jetzt)
        if bild is buch:
            text.abarbeiten()
        else:
            text._auftrag = None  # beim leeren Karton gibt es nichts zu lesen
    leser.ende()
    (e,) = eintraege
    assert (e["ergebnis"], e["isbn"], e["art"]) == (ergebnis, nummer, art)
    assert 0.4 < e["bis_erkannt"] < 1.5 and 2.5 < e["lag"] < 3.3


def test_der_leser_gibt_der_messung_alles_weiter(konfig):
    """Daran hängen die Gründe: Bewegung, Schärfesuche, Strichcode, Rechenzeit."""
    kasten = np.array([[700, 200], [1100, 200], [1100, 400], [700, 400]], float)
    _, _, leser = leser_mit(konfig, None, Texterkennung(), Strichcodes(kasten=kasten))
    blicke = []
    leser._messung.bild = lambda blick, lesungen, jetzt: blicke.append(blick)
    buch = bilder.kamerabild((np.full((700, 1900, 3), 240, np.uint8), 0, 0))
    for n, (bild, sucht) in enumerate([(LEERBILD, False), (LEERBILD, True), (buch, False), (buch, False)]):
        leser.schaerfe.sucht = sucht
        leser.verarbeite(bild, n * 0.1)
    assert [b.bewegt for b in blicke[1:]] == [False, True, False]
    assert [b.sucht for b in blicke] == [False, True, False, False]
    assert all(b.code_breite == pytest.approx(400) and b.code_isbn is None and b.rechenzeit > 0 for b in blicke)


def test_ein_fehler_in_der_messung_haelt_das_scannen_nicht_auf(konfig, capsys):
    def kaputt(eintrag):
        raise RuntimeError

    _, _, leser = leser_mit(konfig, kaputt, Texterkennung(), Strichcodes({ISBN}, {ISBN}, {ANDERE}, {ANDERE}))
    leser._messung.bild = kaputt
    assert [leser.verarbeite(bilder.kamerabild(), n * 0.1) for n in range(4)] == [None, ISBN, None, ANDERE]
    assert capsys.readouterr().out.count("Zeitmessung ist ausgefallen") == 1


def test_ein_fehler_beim_abschluss_gibt_die_kamera_trotzdem_frei(aufbau, capsys):
    def kaputt():
        raise RuntimeError

    aufbau.betrieb._miss = lambda eintrag: None
    aufbau.betrieb.an()
    aufbau.betrieb._leser._messung.ende = kaputt
    aufbau.betrieb.aus()
    assert aufbau.kamera.zu and not aufbau.betrieb.laeuft
    assert "ausgefallen" in capsys.readouterr().out


def test_ein_fehler_beim_festhalten_einer_lesung_haelt_das_lesen_nicht_auf(monkeypatch):
    def kaputt(texte):
        raise RuntimeError

    monkeypatch.setattr(aufdruck, "nur_nummern", kaputt)
    text = Textleser(Texterkennung([TEXT], [TEXT]), 2, 2, 3)
    text.lese(GRAU)
    text.lese(GRAU)
    assert text.isbn == ISBN and not text.lesungen


def test_von_anderen_woertern_bleibt_nichts_stehen():
    assert nur_nummern(["Vera Muster, Tel. 01 000 00 00", "ISBN 978-3-00-0", "Vera Muster"]) == (
        "… … … 01 000 00 00 | ISBN 978-3-00-0")
    # Die Texterkennung verschluckt oft Leerzeichen
    assert nur_nummern(["VeraMuster,Tel.010000000", "ISBNzur3000000001", "ISBN 3-OO-l00000-X"]) == (
        "…,….010000000 | ISBN…3000000001 | ISBN 3-OO-l00000-X")


def test_beim_scannen_laeuft_die_messung_von_selbst_mit(aufbau):
    eintraege = []
    aufbau.betrieb._miss = eintraege.append
    aufbau.betrieb.an()
    warte(lambda: aufbau.betrieb._leser._messung._leer is not None)
    buch = bilder.kamerabild((np.full((700, 1900, 3), 240, np.uint8), 0, 0), (bilder.strichcode(ISBN), 700, 200))
    aufbau.kamera.zeige(buch)
    warte(lambda: aufbau.betrieb.liegt)
    aufbau.betrieb.aus()
    (e,) = eintraege
    assert (e["ergebnis"], e["isbn"], e["art"]) == ("isbn", ISBN, "strichcode") and e["bis_erkannt"] <= e["lag"]


def test_auswertung_braucht_weder_schluessel_noch_server(tmp_path, capsys):
    Messprotokoll(tmp_path / "messung")(eintrag())
    fehlt = str(tmp_path / "kein.token")
    assert cli.main(["--auswertung", "--daten", str(tmp_path), "--schluesseldatei", fehlt]) == 0
    assert "Strichcode: 1 erkannt" in capsys.readouterr().out


def test_das_programm_schliesst_die_messung_an(tmp_path, monkeypatch):
    """Ohne `miss` liefe alles, nur gemessen würde nichts."""
    gesehen = {}

    class Halt(Exception):
        pass

    def betrieb(*args, **kwargs):
        gesehen.update(kwargs)
        raise Halt

    monkeypatch.setattr(cli, "Kamerabetrieb", betrieb)
    monkeypatch.setattr(cli.Server, "info", lambda selbst: None)
    monkeypatch.setattr(cli.Sitzung, "verbinde", lambda selbst: None)
    monkeypatch.setenv(einstellungen.SCHLUESSEL_VARIABLE, "nur-fuer-den-test")
    with pytest.raises(Halt):
        cli.main(["--daten", str(tmp_path), "--port", "0", "--kein-browser"])
    assert gesehen["leistung"]._profil == "performance"
    # Ohne `fragen` käme bei mehreren ISBN nie eine Frage
    assert gesehen["fragen"] is not None and gesehen["fragen"] is gesehen["hefte"]
    gesehen["miss"](eintrag())
    assert "1 aufgelegt" in bericht(tmp_path / "messung")


def test_auswertung_liest_im_repository_nur_unter_data(capsys):
    ordner = einstellungen.WURZEL / "serienscan"
    assert cli.main(["--auswertung", "--daten", str(ordner)]) == 1
    assert "data/" in capsys.readouterr().err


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
    assert stat.S_IMODE(ordner.stat().st_mode) == 0o700
    assert stat.S_IMODE(datei.stat().st_mode) == 0o600 and datei.name == "2026-01-02.jsonl"
    protokoll(eintrag(bis_erkannt=None))
    with datei.open("ab") as f:
        f.write('{"hälfte'.encode()[:4])  # mitten im Umlaut abgebrochen
    text = bericht(ordner)
    assert "5 aufgelegt" in text and "nicht zu sehen: 1" in text and "Strichcode: 1 erkannt, Mitte 0,8 s" in text
    assert "nicht erkannt: 1, zusammen 12,0 s" in text and "1 × Bild unscharf" in text
    assert text.index("10:00 Uhr, 12,0 s  nicht erkannt") < text.index(f"{ANDERE}: Texterkennung")


def test_bericht_je_tag_der_neueste_zuletzt(tmp_path):
    protokoll = Messprotokoll(tmp_path)
    protokoll(eintrag(zeit="2026-01-03T00:10:00+01:00"))
    protokoll(eintrag())
    erster, zweiter = bericht(tmp_path).split("\n\n")
    assert erster.startswith("2026-01-02: 1") and zweiter.startswith("2026-01-03: 1")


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


@pytest.mark.parametrize("zeilen", [["ISBN 3-00-000000"], [TEXT, "ISBN 3-00-000000"]], ids=["allein", "neben_einer_ganzen"])
def test_eine_halb_gelesene_isbn_steht_als_ungueltige_nummer_im_befund(zeilen):
    text = Textleser(Texterkennung(zeilen), 2, 2, 3)
    text.lese(GRAU)
    assert text.lesungen[-1].befund == "nummer_ungueltig"


# Mehrere ISBN an einem Buch (#67)

DRITTE = "9783000000027"
WAHL, ANDERE_WAHL = frozenset({ISBN, ANDERE}), frozenset({DRITTE, "9783000000034"})


def was(eintraege):
    return [(e["ergebnis"], e["isbn"], e["art"]) for e in eintraege]


def test_eine_frage_zaehlt_als_ein_buch_mit_seinem_grund(konfig):
    (e,) = spiele(konfig, [PAUSE, (BUCH, 4, WAHL, 1), PAUSE])
    assert was([e]) == [("auswahl", None, "auswahl")]
    assert e["bis_erkannt"] == pytest.approx(1, abs=0.1) and e["gruende"] == ["zwei_isbn"]


@pytest.mark.parametrize("plan,erwartet", [
    ([(BUCH, 4, WAHL, 1), (BUCH, 3, ISBN, 0.5)], [("isbn", ISBN, "strichcode")]),
    ([(BUCH, 3, WAHL, 1), (ZWEITES, 4, ISBN, 0.1)], [("isbn", ISBN, "strichcode")]),
    ([(BUCH, 4, WAHL, 1), (ZWEITES, 5, DRITTE, 2)], [("auswahl", None, "auswahl"), ("isbn", DRITTE, "strichcode")]),
    ([(BUCH, 4, WAHL, 1), (ZWEITES, 4, DRITTE, 0.1)], [("auswahl", None, "auswahl"), ("isbn", DRITTE, "strichcode")]),
    ([(BUCH, 4, WAHL, 1), (ZWEITES, 4, ANDERE_WAHL, 1)], [("auswahl", None, "auswahl")] * 2),
    ([(BUCH, 4, ISBN, 1), (ZWEITES, 4, ANDERE_WAHL, 1)], [("isbn", ISBN, "strichcode"), ("auswahl", None, "auswahl")]),
], ids=["beantwortet", "umgedreht_und_beantwortet", "naechstes_buch", "naechstes_gleich_gezaehlt",
        "zwei_fragen", "nach_einem_buch"])
def test_frage_und_naechstes_buch_in_der_messung(konfig, plan, erwartet):
    assert was(spiele(konfig, [PAUSE, *plan, PAUSE])) == erwartet


def test_auch_zwei_strichcodes_stehen_als_grund_da(konfig):
    assert gruende(auflage(mehrere=True), [], 6.0, konfig)[0] == "zwei_isbn"
    gefragt = auflage(auswahl=WAHL, mehrere=True, art="auswahl", erkannt=1.0)
    assert gruende(gefragt, [lesung("zwei_isbn")], 1.0, konfig) == ["zwei_isbn"]


def test_der_leser_meldet_frage_und_beide_codes_der_messung(konfig):
    eintraege = []
    _, _, leser = leser_mit(konfig, eintraege.append, Texterkennung(), Strichcodes(WAHL, WAHL, WAHL))
    gerufen, blicke = [], []
    leser._messung.bild = lambda blick, lesungen, jetzt: blicke.append(blick.mehrere)
    leser._messung.auswahl = lambda isbns, jetzt: gerufen.append(isbns)
    for n in range(4):
        leser.verarbeite(bilder.kamerabild(), n * 0.1)
    assert (gerufen, blicke) == ([WAHL], [True, True, True, False])


def test_ein_fehler_beim_messen_der_frage_haelt_nichts_auf(konfig, capsys):
    def kaputt(*args):
        raise RuntimeError

    _, _, leser = leser_mit(konfig, kaputt, Texterkennung(), Strichcodes(WAHL, WAHL))
    leser._messung.auswahl = kaputt
    gefragt = []
    for n in range(3):
        leser.verarbeite(bilder.kamerabild(), n * 0.1)
        gefragt.append(leser.auswahl)
    assert gefragt == [None, WAHL, None]
    assert "Zeitmessung ist ausgefallen" in capsys.readouterr().out


def test_der_bericht_nennt_die_auswahl(tmp_path):
    Messprotokoll(tmp_path)(eintrag(ergebnis="auswahl", isbn=None, art="auswahl", gruende=["zwei_isbn"]))
    text = bericht(tmp_path)
    assert "Auswahl zwischen ISBN: 1 erkannt" in text
    assert "1 × zwei verschiedene ISBN im Bild" in text and "mehrere ISBN: zwei verschiedene" in text
