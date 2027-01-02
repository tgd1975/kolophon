"""Bild für Bild: wann ein Buch zählt, wann gelesen wird und was die Seite dazu sagt."""
import numpy as np
import pytest

import bilder
from bilder import ANDERE, ISBN, ROT
from nachgestellt import TEXT, TEXT_ANDERE, Fest, Strichcodes, Texterkennung
from kolophon_serienscan.buchwechsel import Buchwechsel
from kolophon_serienscan.aufdruck import Textleser
from kolophon_serienscan.leser import Leser
from kolophon_serienscan.strichcode import Strichcodeleser
from kolophon_serienscan.zaehler import Zaehler

LEER = bilder.kamerabild()
A, B, KEINER = {ISBN}, {ANDERE}, set()


def laeuft(konfig, ocr, folge, strichcode=None, schaerfe=None):
    """`folge`: Bilder im Abstand von 0,1 s. Zurück: die gezählten ISBNs und der Leser."""
    text = Textleser(ocr, konfig["lesen"]["gleiche_lesungen"], konfig["lesen"]["leere_lesungen"],
                     konfig["lesen"]["versuche_je_bild"])
    leser = Leser(konfig["lesen"], strichcode or Strichcodeleser(), text, schaerfe or Fest(),
                  wechsel=Buchwechsel(konfig))
    gezaehlt = []
    for n, bild in enumerate(folge):
        if isbn := leser.verarbeite(bild, n * 0.1):
            gezaehlt.append(isbn)
        text.abarbeiten()  # statt des eigenen Fadens
    return gezaehlt, leser


def grau(hell):
    return np.full((1080, 1920, 3), hell, np.uint8)


def test_zaehler_eines_je_buch():
    z = Zaehler(gleiche=2, weg=0.7)
    assert [z.nimm(ISBN, t) for t in (0.0, 0.1, 0.2, 0.5)] == [False, True, False, False]
    assert not z.nimm(None, 0.9)  # kurz weg: noch dasselbe
    assert not z.nimm(ISBN, 1.0)
    z.nimm(None, 2.0)  # lang weg
    assert [z.nimm(ISBN, t) for t in (2.1, 2.2)] == [False, True]


def test_zwei_im_bild_setzen_die_zaehlung_zurueck():
    z = Zaehler(gleiche=2, weg=0.7)
    assert not z.nimm(ISBN, 0.0)
    z.verwirf()
    assert not z.nimm(ISBN, 0.1)
    assert z.nimm(ISBN, 0.2)


def test_leser_zaehlt_ein_gehaltenes_buch_einmal(konfig):
    buch = bilder.mittig(bilder.strichcode())
    leer = bilder.kamerabild()
    gezaehlt, _ = laeuft(konfig, Texterkennung(), [buch] * 6 + [leer] * 10 + [buch] * 4)
    assert gezaehlt == [ISBN, ISBN]


def test_leser_nimmt_bei_zwei_strichcodes_nichts(konfig):
    zwei = bilder.kamerabild((bilder.strichcode(ISBN), 100, 100), (bilder.strichcode(ANDERE), 1000, 600))
    gezaehlt, leser = laeuft(konfig, Texterkennung(), [zwei] * 6)
    assert gezaehlt == []
    assert "Zwei" in leser.hinweis


def test_leser_liest_den_aufdruck_wenn_kein_strichcode_da_ist(konfig):
    buch = bilder.mittig(bilder.aufdruck(TEXT))
    gezaehlt, _ = laeuft(konfig, Texterkennung([TEXT], [TEXT]), [buch] * 30)
    assert gezaehlt == [ISBN]


def test_scheitert_die_texterkennung_immer_hoert_es_beim_selben_bild_auf(konfig, capsys):
    """Sonst liefe dieselbe Lesung ohne Ende und füllte die Ausgabe. Ein neues Bild wird wieder versucht."""
    versuche = konfig["lesen"]["versuche_je_bild"]
    gegeben = []

    def kaputt(bild):
        gegeben.append(1)
        raise MemoryError

    buch = bilder.mittig(bilder.aufdruck(TEXT))
    anderes = bilder.kamerabild((bilder.aufdruck(TEXT_ANDERE), 600, 400), grund=150)  # deutlich anders
    laeuft(konfig, kaputt, [buch] * 30)  # 3 s, kürzer als `erneut_sekunden`
    assert len(gegeben) == versuche
    gegeben.clear()
    laeuft(konfig, kaputt, [buch] * 30 + [anderes] * 30)
    assert len(gegeben) == 2 * versuche
    assert "Ein Bild ließ sich nicht lesen (MemoryError)" in capsys.readouterr().out


def test_leser_sagt_wenn_es_zu_dunkel_ist(konfig):
    _, leser = laeuft(konfig, Texterkennung(), [bilder.kamerabild(grund=10)] * 3)
    assert "dunkel" in leser.hinweis


@pytest.mark.parametrize("funde,erwartet", [
    ([A], []),
    ([A, B] * 6, []),
    ([A, A | B] * 6, []),
    ([A, A, B, B], [ISBN, ANDERE]),
], ids=["einmal_ist_keinmal", "abwechselnd", "mal_beide_mal_eine", "eine_dann_die_andere"])
def test_welche_strichcodes_zaehlen(konfig, funde, erwartet):
    bilder_ = [LEER] * max(len(funde), 4)
    assert laeuft(konfig, Texterkennung(), bilder_, Strichcodes(*funde))[0] == erwartet


def test_zwei_gedruckte_isbn_zaehlen_nie(konfig):
    ocr = Texterkennung(*[[TEXT, TEXT_ANDERE]] * 40)
    gezaehlt, leser = laeuft(konfig, ocr, [LEER] * 30, Strichcodes())
    assert gezaehlt == [] and "Zwei" in leser.hinweis


def test_steht_beides_im_bild_gilt_der_strichcode(konfig):
    """Auch wenn der Aufdruck daneben eine andere ISBN nennt."""
    beides = bilder.kamerabild((bilder.strichcode(ISBN), 400, 300), (bilder.aufdruck(TEXT_ANDERE), 400, 700))
    ocr = Texterkennung(*[[TEXT_ANDERE]] * 30)
    assert laeuft(konfig, ocr, [beides] * 30)[0] == [ISBN]


def test_nach_dem_strichcode_gilt_der_alte_aufdruck_nicht_mehr(konfig):
    """Erst ein Aufdruck, dann ein Buch mit Strichcode, dann nichts: Der Aufdruck zählt nicht noch einmal."""
    funde = Strichcodes(*[KEINER] * 15, *[B] * 10)

    def ocr(bild):
        return Texterkennung([TEXT])(bild) if funde.bilder <= 15 else []

    assert laeuft(konfig, ocr, [LEER] * 45, funde)[0] == [ISBN, ANDERE]


def test_text_wird_erst_gelesen_wenn_der_strichcode_laenger_weg_ist(konfig):
    ocr = Texterkennung()
    laeuft(konfig, ocr, [LEER] * 14, Strichcodes(*[A] * 8))
    assert ocr.bilder == []


def test_beim_scharfstellen_wird_weder_gezaehlt_noch_gelesen(konfig):
    ocr = Texterkennung()
    gezaehlt, _ = laeuft(konfig, ocr, [LEER] * 25, Strichcodes(*[A] * 5), Fest(sucht=True))
    assert gezaehlt == [] and ocr.bilder == []


def test_scharfgestellt_wird_an_gleich_gemachten_bildern(konfig):
    """Rot und grau sind verschieden scharf: Im Wechsel schwankte die Messung von Stufe zu Stufe."""
    gesehen = []

    class Sucht(Fest):
        def schritt(self, grau, gelesen, jetzt):
            gesehen.append(float(grau.mean()))

    rot = np.full((1080, 1920, 3), ROT[::-1], np.uint8)
    laeuft(konfig, Texterkennung(), [rot] * 8, Strichcodes(), Sucht(sucht=True))
    assert len(gesehen) == 8 and len(set(gesehen)) == 1
    assert abs(gesehen[0] - 79) < 2  # das Graubild; im Rotkanal wären es 190


def test_der_rat_steht_nur_da_wenn_sonst_nichts_zu_sagen_ist(konfig):
    _, leser = laeuft(konfig, Texterkennung(), [LEER] * 3, Strichcodes())
    leser.rat = lambda: "Rat"
    leser.verarbeite(LEER, 0.4)
    assert leser.hinweis == "Rat"
    leser.verarbeite(bilder.kamerabild(grund=10), 100.0)
    for n in range(40):
        leser.verarbeite(bilder.kamerabild(grund=10), 100.1 + n * 0.1)
    assert "dunkel" in leser.hinweis


def test_am_ruhigen_bild_folgen_nach_einigen_versuchen_nur_noch_wenige(konfig):
    ocr = Texterkennung()
    laeuft(konfig, ocr, [LEER] * 120, Strichcodes())
    versuche, erneut = konfig["lesen"]["versuche_je_bild"], konfig["lesen"]["erneut_sekunden"]
    assert versuche < len(ocr.bilder) <= versuche + 12 / erneut


def test_ein_liegendes_buch_wird_auch_spaet_noch_gelesen(konfig):
    """Die ersten Versuche gehen daneben, und nichts bewegt sich: Trotzdem wird weiter gelesen."""
    leere = konfig["lesen"]["versuche_je_bild"] + 1
    ocr = Texterkennung(*[[]] * leere, *[[TEXT]] * 20)
    assert laeuft(konfig, ocr, [LEER] * 120, Strichcodes())[0] == [ISBN]


def _mit_aussetzern(konfig):
    """Gelesen, dann Aussetzer bis zum Ende der Versuche, danach wäre es wieder lesbar."""
    gleiche, versuche = konfig["lesen"]["gleiche_lesungen"], konfig["lesen"]["versuche_je_bild"]
    return Texterkennung(*[[TEXT]] * (gleiche + 2), *[[]] * versuche, *[[TEXT]] * 40)


def test_ein_gezaehltes_buch_das_liegen_bleibt_zaehlt_nicht_noch_einmal(konfig):
    assert laeuft(konfig, _mit_aussetzern(konfig), [LEER] * 200, Strichcodes())[0] == [ISBN]


def test_nach_einer_bewegung_zaehlt_dieselbe_isbn_wieder(konfig):
    """Das zweite Exemplar desselben Buchs."""
    folge = [grau(60)] * 60 + [grau(180)] * 60
    assert laeuft(konfig, _mit_aussetzern(konfig), folge, Strichcodes())[0] == [ISBN, ISBN]


def test_nach_dem_scharfstellen_gibt_es_sofort_neue_versuche(konfig):
    """Auch ohne Bewegung: Das Bild ist ein anderes."""
    konfig = {**konfig, "lesen": {**konfig["lesen"], "erneut_sekunden": 1e9}}
    schaerfe = Fest()
    versuche = konfig["lesen"]["versuche_je_bild"]
    ocr = Texterkennung()

    def folge():
        for n in range(90):
            schaerfe.sucht = 30 <= n < 50
            yield LEER

    laeuft(konfig, ocr, folge(), Strichcodes(), schaerfe)
    assert len(ocr.bilder) == 2 * versuche


def test_bewegtes_wird_nicht_gelesen(konfig):
    ocr = Texterkennung()
    laeuft(konfig, ocr, [grau(60), grau(120)] * 10, Strichcodes())
    assert ocr.bilder == []


def test_nach_einer_bewegung_zaehlt_das_neue_bild_mit_neuen_versuchen(konfig):
    ocr = Texterkennung()
    laeuft(konfig, ocr, [grau(60)] * 30 + [grau(180)] * 30, Strichcodes())
    assert len(ocr.bilder) == 2 * konfig["lesen"]["versuche_je_bild"]
    assert abs(ocr.bilder[konfig["lesen"]["versuche_je_bild"]].mean() - 180) < 5


def test_die_texterkennung_bekommt_den_rotkanal(konfig):
    ocr = Texterkennung()
    rot = np.full((1080, 1920, 3), ROT[::-1], np.uint8)
    laeuft(konfig, ocr, [rot] * 12, Strichcodes())
    assert ocr.bilder and abs(ocr.bilder[0].mean() - ROT[0]) < 3


def test_lesbarer_strichcode_zaehlt_trotz_halb_gelesener_isbn(konfig):
    """Derselbe Aufdruck einmal lesbar, einmal unter dem Aufkleber verstümmelt."""
    halb = "ISBN 978-3-00-0?0000-3"
    ocr = Texterkennung(*[[TEXT, halb]] * 40)
    assert laeuft(konfig, ocr, [LEER] * 60, Strichcodes(*[KEINER] * 30, *[A] * 30))[0] == [ISBN]
    assert len(ocr.lesungen) < 40  # der Aufdruck allein zählte nicht


FALSCH_GEDRUCKT = "ISBN 978-3-00-000001-1"  # die Prüfziffer stimmt nicht


def test_eine_falsch_gedruckte_zweite_isbn_schiebt_nur_auf(konfig):
    ocr = Texterkennung(*[[TEXT, FALSCH_GEDRUCKT]] * 40)
    assert laeuft(konfig, ocr, [LEER] * 200, Strichcodes())[0] == [ISBN]
    versuche = konfig["lesen"]["versuche_je_bild"]
    frueh = Texterkennung(*[[TEXT, FALSCH_GEDRUCKT]] * 40)
    assert laeuft(konfig, frueh, [LEER] * 30, Strichcodes())[0] == []
    assert len(frueh.bilder) == versuche


def test_beim_naechsten_buch_wird_wieder_aufgeschoben(konfig):
    versuche = konfig["lesen"]["versuche_je_bild"]
    bilder_ = []

    def ocr(bild):
        bilder_.append(round(float(bild.mean())))
        return Texterkennung([TEXT if bilder_[-1] == 60 else TEXT_ANDERE, FALSCH_GEDRUCKT])(bild)

    gezaehlt, _ = laeuft(konfig, ocr, [grau(60)] * 70 + [grau(180)] * 30, Strichcodes())
    assert gezaehlt == [ISBN]
    assert bilder_.count(180) == versuche  # in 3 s noch nicht mehr


def test_zwei_gueltige_gedruckte_zaehlen_auch_spaet_nie(konfig):
    ocr = Texterkennung(*[[TEXT, TEXT_ANDERE]] * 80)
    assert laeuft(konfig, ocr, [LEER] * 600, Strichcodes())[0] == []


ZART = np.full((1080, 1920, 3), ROT[::-1], np.uint8)  # Rot- und Grünkanal weit auseinander


def nach_kanal(rot=(), gruen=()):
    """Texterkennung, die je Kanal eigene Zeilen liefert und festhält, welchen sie bekam."""
    kanaele = []
    je = {"rot": list(rot), "gruen": list(gruen)}

    def ocr(bild):
        kanal = "rot" if abs(bild.mean() - ROT[0]) < 5 else "gruen"
        assert kanal == "rot" or abs(bild.mean() - ROT[1]) < 5
        kanaele.append(kanal)
        return Texterkennung(je[kanal].pop(0) if je[kanal] else [])(bild)

    return ocr, kanaele


def test_bringt_rot_nichts_ist_gruen_dran_und_dann_wieder_rot(konfig):
    ocr, kanaele = nach_kanal()
    laeuft(konfig, ocr, [ZART] * 120, Strichcodes())
    assert kanaele[:4] == ["rot", "gruen", "rot", "gruen"]


def test_zarte_rote_schrift_wird_im_gruenkanal_gelesen(konfig):
    ocr, kanaele = nach_kanal(gruen=[[TEXT]] * 20)
    assert laeuft(konfig, ocr, [ZART] * 60, Strichcodes())[0] == [ISBN]
    assert kanaele[:3] == ["rot", "gruen", "gruen"]


def test_die_bestaetigung_darf_aus_beiden_kanaelen_kommen(konfig):
    ocr, kanaele = nach_kanal(rot=[[TEXT]], gruen=[[TEXT]])
    assert laeuft(konfig, ocr, [ZART] * 60, Strichcodes())[0] == [ISBN]
    assert kanaele[:3] == ["rot", "rot", "gruen"]


def test_ein_neues_bild_beginnt_wieder_mit_rot(konfig):
    ocr, kanaele = nach_kanal()
    heller = np.full((1080, 1920, 3), (ROT[2] + 20, ROT[1] + 20, ROT[0]), np.uint8)
    konfig = {**konfig, "lesen": {**konfig["lesen"], "versuche_je_bild": 1, "erneut_sekunden": 1e9}}
    laeuft(konfig, ocr, [ZART] * 20 + [heller] * 20, Strichcodes())
    assert kanaele == ["rot", "rot"]


@pytest.mark.parametrize("breite,wort", [(200, "heran"), (1000, "weiter weg"), (500, "Still")])
def test_bei_unlesbarem_strichcode_ein_hinweis_zum_abstand(konfig, breite, wort):
    kasten = np.array([[0, 0], [breite, 0], [breite, 100], [0, 100]], np.float32)
    _, leser = laeuft(konfig, Texterkennung(), [LEER] * 6, Strichcodes(kasten=kasten))
    assert wort in leser.hinweis
