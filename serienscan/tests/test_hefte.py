"""Hefte ohne ISBN: lesen, einmal melden, in die Liste, am Schluss zuordnen und abhaken (#55).

Alle Nummern und Titel sind erfunden.
"""
import itertools

import pytest
from kolophon_core.hefte import Kennzeichen

import bilder
import nachgestellt
from bilder import ANDERE, ISBN
from nachgestellt import TEXT, Fest, Strichcodes, Texterkennung, Welt, daten, kasten, kennung, warte
from kolophon_serienscan.buchwechsel import Buchwechsel
from kolophon_serienscan.aufdruck import Textleser, isbns_im_text, rapidocr
from kolophon_serienscan.leser import Leser
from kolophon_serienscan.sitzung import SitzungsFehler
from kolophon_serienscan.strichcode import Fund, Strichcodeleser

NUMMER = "1234-5679"
EAN = "9771234567003"  # der Strichcode dazu
ISSN = Kennzeichen("issn", NUMMER)
RECLAM = Kennzeichen("reclam", "99991")
RECLAM_ISBN = "9783150999912"
TEXT_ISSN = "ISSN1234-5679"
TEXT_RECLAM = "ReclamBestell-Nr.99991"
TITEL = "Garten der Zahlen"
SATZ = {"titel": TITEL, "autoren": ["Muster, Vera"], "sprache": "de",
        "reihe": "Reclams Universal-Bibliothek", "band": "Nr. 99991"}

LEER = bilder.kamerabild()
ANDERE_FREMDE = "9783000000041"  # erfunden, bei keinem Buch im Kasten


def grau(hell):
    return bilder.kamerabild(grund=hell)


class Codes:
    """Ein Strichcodeleser, der in jedem Bild dasselbe findet."""

    def __init__(self, issns=(), isbns=()):
        self.fund = Fund(frozenset(isbns), None, frozenset(issns))

    def lies(self, grau, gruendlich=True):
        return self.fund


def nach_bild(**je):
    """Texterkennung, deren Antwort von der Helligkeit des Bilds abhängt: `g90=["…"]`."""

    def ocr(bild):
        zeilen = je.get(f"g{round(float(bild.mean()), -1):.0f}", [])
        return Texterkennung(zeilen)(bild)

    return ocr


def immer(*zeilen):
    return lambda bild: Texterkennung(list(zeilen))(bild)


def laeuft(konfig, ocr, folge, strichcode=None):
    """`folge`: Bilder im Abstand von 0,1 s. Zurück: ISBNs, gemeldete und zurückgenommene Hefte."""
    lesen = konfig["lesen"]
    text = Textleser(ocr, lesen["gleiche_lesungen"], lesen["leere_lesungen"], lesen["versuche_je_bild"])
    leser = Leser(lesen, strichcode or Strichcodes(), text, Fest(), wechsel=Buchwechsel(konfig))
    isbns, hefte, zurueck = [], [], []
    for n, bild in enumerate(folge):
        if isbn := leser.verarbeite(bild, n * 0.1):
            isbns.append(isbn)
        if leser.heft:
            hefte.append(leser.heft)
        if leser.ueberholt:
            zurueck.append(leser.ueberholt)
        text.abarbeiten()  # statt des eigenen Fadens
    return isbns, hefte, zurueck, leser


def test_die_schwellen_stehen_in_der_konfiguration(konfig):
    assert konfig["lesen"]["ohne_isbn_lesungen"] >= 2 and konfig["lesen"]["ohne_isbn_sekunden"] > 0


def test_strichcode_einer_zeitschrift_wird_gelesen():
    bild = bilder.grau_rot(bilder.mittig(bilder.strichcode(EAN)))
    fund = Strichcodeleser().lies(bild)
    assert (fund.isbns, fund.issns) == (set(), {NUMMER})


def test_ein_anderer_strichcode_nennt_keine_issn():
    bild = bilder.grau_rot(bilder.mittig(bilder.strichcode("4006381333931")))
    fund = Strichcodeleser().lies(bild)
    assert (fund.isbns, fund.issns) == (set(), set())


def test_heft_mit_strichcode_wird_einmal_gemeldet(konfig):
    heft = bilder.mittig(bilder.strichcode(EAN))
    isbns, hefte, zurueck, leser = laeuft(
        konfig, Texterkennung(), [heft] * 40, Strichcodeleser())
    assert (isbns, hefte, zurueck) == ([], [ISSN], [])
    assert leser.liegt and "weglegen" in leser.hinweis


def test_vor_der_meldung_bekommt_der_aufdruck_seine_chance(konfig):
    """Auch neben dem Strichcode 977 kann eine ISBN gedruckt sein."""
    konfig = {**konfig, "lesen": {**konfig["lesen"], "ohne_isbn_sekunden": 1e9}}
    ocr = Texterkennung()
    lesen = konfig["lesen"]
    text = Textleser(ocr, lesen["gleiche_lesungen"], lesen["leere_lesungen"], lesen["versuche_je_bild"])
    leser = Leser(lesen, Codes(issns=[NUMMER]), text, Fest(), wechsel=Buchwechsel(konfig))
    for n in range(60):
        leser.verarbeite(LEER, n * 0.1)
        if leser.heft:
            break
        text.abarbeiten()
    assert leser.heft == ISSN and len(ocr.bilder) >= lesen["ohne_isbn_lesungen"]


def test_gedruckte_isbn_neben_dem_strichcode_zaehlt_allein(konfig):
    isbns, hefte, _, _ = laeuft(konfig, immer(TEXT), [LEER] * 100, Codes(issns=[NUMMER]))
    assert (isbns, hefte) == ([ISBN], [])


def test_isbn_strichcode_neben_dem_der_zeitschrift_zaehlt_allein(konfig):
    isbns, hefte, _, _ = laeuft(
        konfig, immer(TEXT_ISSN), [LEER] * 100, Codes(issns=[NUMMER], isbns=[ISBN]))
    assert (isbns, hefte) == ([ISBN], [])


def test_wackelt_das_bild_zaehlt_der_strichcode_nach_einigen_sekunden(konfig):
    wackelt = [grau(60), grau(120)]
    frueh = int(konfig["lesen"]["ohne_isbn_sekunden"] * 10) - 5
    ocr = Texterkennung()
    assert laeuft(konfig, ocr, (wackelt * 50)[:frueh], Codes(issns=[NUMMER]))[1] == []
    assert laeuft(konfig, ocr, (wackelt * 50)[:frueh + 20], Codes(issns=[NUMMER]))[1] == [ISSN]
    assert ocr.bilder == []


def test_zwei_verschiedene_zeitschriftencodes_zaehlen_nicht(konfig):
    assert laeuft(konfig, Texterkennung(), [LEER] * 100, Codes(issns=[NUMMER, "0000-006X"]))[1] == []


@pytest.mark.parametrize("zeile,erwartet", [(TEXT_ISSN, ISSN), (TEXT_RECLAM, RECLAM)])
def test_gedruckt_erst_nach_mehreren_gleichen_lesungen(konfig, zeile, erwartet):
    genug = konfig["lesen"]["ohne_isbn_lesungen"]
    knapp = Texterkennung(*[[zeile]] * (genug - 1))
    assert laeuft(konfig, knapp, [LEER] * 150)[1] == []
    voll = Texterkennung(*[[zeile]] * genug)
    assert laeuft(konfig, voll, [LEER] * 150)[1] == [erwartet]


def test_eine_lesung_daneben_stoert_nicht(konfig):
    ocr = Texterkennung([TEXT_RECLAM], [], [TEXT_RECLAM], [], *[[TEXT_RECLAM]] * 5)
    assert laeuft(konfig, ocr, [LEER] * 150)[1] == [RECLAM]


def test_wechselnde_nummern_zaehlen_nicht(konfig):
    ocr = Texterkennung(*[[TEXT_RECLAM], ["Reclam Bestell-Nr. 99992"]] * 20)
    assert laeuft(konfig, ocr, [LEER] * 150)[1] == []


def test_ein_liegendes_heft_zaehlt_einmal(konfig):
    isbns, hefte, _, leser = laeuft(konfig, immer(TEXT_RECLAM), [LEER] * 200)
    assert (isbns, hefte) == ([], [RECLAM])
    assert "weglegen" in leser.hinweis


def test_angestossen_zaehlt_es_nicht_noch_einmal(konfig):
    folge = [grau(90)] * 30 + [grau(100)] * 60
    assert laeuft(konfig, immer(TEXT_RECLAM), folge)[1] == [RECLAM]


def test_angestossen_mit_strichcode_auch_nicht(konfig):
    folge = [grau(90)] * 60 + [grau(100)] * 60
    assert laeuft(konfig, Texterkennung(), folge, Codes(issns=[NUMMER]))[1] == [ISSN]


def test_weggenommen_und_wieder_hingelegt_wird_es_wieder_gemeldet(konfig):
    """Ob es schon in der Liste steht, entscheidet die Sitzung."""
    folge = [grau(90)] * 30 + [grau(150)] * 60 + [grau(90)] * 30
    assert laeuft(konfig, nach_bild(g90=[TEXT_RECLAM]), folge)[1] == [RECLAM, RECLAM]


def test_das_naechste_heft_wird_gemeldet(konfig):
    folge = [grau(90)] * 30 + [grau(150)] * 40
    ocr = nach_bild(g90=[TEXT_RECLAM], g150=[TEXT_ISSN])
    assert laeuft(konfig, ocr, folge)[1] == [RECLAM, ISSN]


def test_spaet_gelesene_isbn_nimmt_das_heft_zurueck(konfig):
    ocr = Texterkennung(*[[TEXT_RECLAM]] * 6, *[[TEXT]] * 300)
    isbns, hefte, zurueck, leser = laeuft(konfig, ocr, [LEER] * 150)
    assert (hefte, zurueck, isbns) == ([RECLAM], [RECLAM], [ISBN])
    assert leser.hinweis.startswith("Gelesen")


def test_die_isbn_des_naechsten_nimmt_nichts_zurueck(konfig):
    folge = [grau(90)] * 30 + [grau(150)] * 40
    ocr = nach_bild(g90=[TEXT_RECLAM], g150=[TEXT])
    isbns, hefte, zurueck, _ = laeuft(konfig, ocr, folge)
    assert (hefte, zurueck, isbns) == ([RECLAM], [], [ISBN])


def test_nach_gezaehlter_isbn_meldet_das_liegende_buch_nichts_mehr(konfig):
    """Liest die Texterkennung später nur noch die ISSN daneben, ist es kein Heft ohne ISBN."""
    ocr = Texterkennung([TEXT], [TEXT], *[[TEXT_ISSN]] * 40)
    isbns, hefte, _, _ = laeuft(konfig, ocr, [LEER] * 200)
    assert (isbns, hefte) == ([ISBN], [])


@pytest.mark.parametrize("zeile", [TEXT_ISSN, TEXT_RECLAM])
def test_steht_die_isbn_im_selben_gedruckten_bild_zaehlt_nur_sie(konfig, zeile):
    isbns, hefte, _, _ = laeuft(konfig, immer(TEXT, zeile), [LEER] * 100)
    assert (isbns, hefte) == ([ISBN], [])


def test_eine_unlesbare_isbn_schiebt_auch_das_heft_nur_auf(konfig):
    ocr = immer(TEXT_RECLAM, "ISBN 978-3-00-000001-1")  # die Prüfziffer stimmt nicht
    assert laeuft(konfig, ocr, [LEER] * 30)[1] == []
    assert laeuft(konfig, ocr, [LEER] * 300)[1] == [RECLAM]


class AbBild:
    """Ein ISBN-Strichcode erst ab dem `von`-ten Bild und vor dem `bis`-ten, dazu immer dieselben ISSNs."""

    def __init__(self, von, bis=10**9, issns=()):
        self.n, self.von, self.bis, self.issns = 0, von, bis, frozenset(issns)

    def lies(self, grau, gruendlich=True):
        self.n += 1
        return Fund(frozenset([ISBN] if self.von <= self.n < self.bis else []), None, self.issns)


def test_der_strichcode_des_naechsten_buchs_nimmt_nichts_zurueck(konfig):
    folge = [grau(90)] * 40 + [grau(150)] * 20
    isbns, hefte, zurueck, _ = laeuft(konfig, immer(TEXT_RECLAM), folge, AbBild(42))
    assert (isbns, hefte, zurueck) == ([ISBN], [RECLAM], [])


def test_gezaehltes_buch_angestossen_zeigt_nur_die_issn(konfig):
    """Der ISBN-Strichcode ist nach dem Verrutschen kurz nicht lesbar, der der Zeitschrift schon."""
    folge = [grau(90)] * 50 + [grau(100)] * 5
    isbns, hefte, _, _ = laeuft(konfig, Texterkennung(), folge, AbBild(1, 51, [NUMMER]))
    assert (isbns, hefte) == ([ISBN], [])


def mit_aussetzern(konfig, zeile):
    """Gelesen, dann Aussetzer bis zum Ende der Versuche, danach wäre es wieder lesbar."""
    lesen = konfig["lesen"]
    return Texterkennung(
        *[[zeile]] * (lesen["ohne_isbn_lesungen"] + 2), *[[]] * (lesen["versuche_je_bild"] + 1),
        *[[zeile]] * 60)


@pytest.mark.parametrize("zeile,erwartet", [(TEXT_ISSN, ISSN), (TEXT_RECLAM, RECLAM)])
def test_neue_versuche_am_liegenden_heft_zaehlen_es_nicht_noch_einmal(konfig, zeile, erwartet):
    ocr = mit_aussetzern(konfig, zeile)
    assert laeuft(konfig, ocr, [LEER] * 300)[1] == [erwartet]


def test_die_isbn_kommt_auch_bei_den_spaeten_versuchen_noch_an(konfig):
    """Nach den ersten Versuchen wird nur noch ab und zu gelesen."""
    ocr = Texterkennung(*[[TEXT_RECLAM]] * 5, *[[]] * 3, *[[TEXT]] * 40)
    isbns, hefte, zurueck, _ = laeuft(konfig, ocr, [LEER] * 300)
    assert (hefte, zurueck, isbns) == ([RECLAM], [RECLAM], [ISBN])


@pytest.mark.parametrize("zeilen", [
    ["ISSN1234-5679"], ["1SSN 1234-5679"], ["ISSN 1234-5679 12", "ISSN 0000-006X"],
    ["lssn", "1234-5679"], ["ISSN0000-006X"],
])
def test_eine_issn_geht_nie_als_isbn_durch(zeilen):
    assert isbns_im_text(zeilen) == set()


@pytest.mark.parametrize("zeile,erwartet", [
    ("ISSN1234-S679", ISSN), ("ReclamBestell-Nr.999I1", Kennzeichen("reclam", "99911"))])
def test_ziffern_in_alter_schrift_wie_bei_der_isbn(zeile, erwartet):
    text = Textleser(Texterkennung([zeile]), gleiche=2, leere=2, versuche=3)
    text.lese(LEER[:, :, 0])
    assert text.befund.kennzeichen == erwartet


@pytest.fixture(scope="module")
def ocr():
    return rapidocr({"faeden_ocr": 2, "ocr_seite": 1280})


@pytest.mark.parametrize("zeile,erwartet", [
    ("ISSN 1234-5679", ISSN),
    ("Reclam Bestell-Nr. 99991", RECLAM),
    ("Universal-Bibliothek Nr. 99991", RECLAM),
])
def test_die_echte_texterkennung_findet_die_nummer(ocr, zeile, erwartet):
    text = Textleser(ocr, gleiche=2, leere=2, versuche=3)
    text.lese(bilder.grau_rot(bilder.mittig(bilder.aufdruck(zeile))))
    assert text.befund.kennzeichen == erwartet


# Liste und Schluss


def meldung(welt):
    return welt.sitzung.ansicht()["meldungen"][-1]


def liste(welt):
    """Die Liste am Schluss; danach wird weiter gescannt."""
    welt.sitzung.fertig()
    hefte = welt.sitzung.ansicht()["hefte"]
    welt.sitzung.weiter()
    return hefte


def test_heft_mit_issn_steht_mit_dem_namen_in_der_liste(welt):
    welt.reihen[NUMMER] = "Jahrbuch der Nacht"
    welt.sitzung.heft(ISSN)
    m = meldung(welt)
    assert (m["ton"], m["kopf"], m["heft"]) == ("ohne", "Keine ISBN, weglegen", "ISSN 1234-5679")
    assert welt.reihen_gefragt == []  # hält den nächsten Scan nicht auf
    welt.nachschlagen_fertig()
    (h,) = liste(welt)
    assert (h["nummer"], h["name"], h["vorschlag"]) == ("ISSN 1234-5679", "Jahrbuch der Nacht", None)
    assert (h["passend"], h["weitere"]) == ([], [])  # welches Heft, rät niemand
    assert welt.gefragt == [] and welt.sende() == [] and welt.zweifel == []


def test_dasselbe_heft_steht_einmal_da(welt):
    welt.sitzung.heft(ISSN)
    welt.sitzung.heft(ISSN)
    assert (meldung(welt)["ton"], meldung(welt)["kopf"]) == (
        "schon", "Keine ISBN, weglegen – steht schon in der Liste")
    assert len(liste(welt)) == 1


def test_nur_beim_scannen(welt):
    welt.sitzung.fertig()
    welt.sitzung.heft(ISSN)
    assert liste(welt) == []


def test_nach_einem_neustart_steht_die_liste_da_bis_abgehakt(welt):
    welt.reihen[NUMMER] = "Jahrbuch der Nacht"
    welt.sitzung.heft(ISSN)
    welt.nachschlagen_fertig()
    neu = Welt(welt.ordner, welt.fern).start()
    (h,) = liste(neu)
    assert h["name"] == "Jahrbuch der Nacht"
    neu.sitzung.hake_ab(h["kennung"])
    assert liste(neu) == [] and liste(Welt(welt.ordner, welt.fern).start()) == []
    with pytest.raises(SitzungsFehler):
        neu.sitzung.hake_ab(h["kennung"])


def test_die_liste_gehoert_zum_kasten(welt):
    welt.sitzung.heft(ISSN)
    welt.sitzung.waehle("K02", None)
    assert liste(welt) == []
    welt.sitzung.heft(ISSN)  # dieselbe Reihe in einem anderen Kasten: ein eigener Eintrag
    assert meldung(welt)["ton"] == "ohne"
    welt.sitzung.zur_wahl()
    assert [(k["kasten"], k["hefte"]) for k in welt.sitzung.ansicht()["kaesten"]] == [
        ("K01", 1), ("K02", 1)]


def reclam(welt, saetze=(SATZ,)):
    welt.katalog[RECLAM_ISBN] = list(saetze)
    welt.sitzung.heft(RECLAM)
    welt.nachschlagen_fertig()
    (h,) = liste(welt)
    return h


def test_reclam_heft_mit_vorschlag_laut_katalog(welt):
    h = reclam(welt)
    assert welt.gefragt == [RECLAM_ISBN]
    assert h["nummer"] == "Reclam Nr. 99991"
    assert h["vorschlag"] == {
        "titel": TITEL, "autor": "Muster, Vera", "reihe": "Reclams Universal-Bibliothek"}
    assert [b["exemplar"] for b in h["passend"]] == [kennung(3)]
    assert [b["exemplar"] for b in h["weitere"]] == [kennung(1), kennung(2)]
    assert welt.sende() == []  # ohne Mensch geht nichts hinaus


@pytest.mark.parametrize("saetze", [
    [],
    [{**SATZ, "band": "Nr. 99992"}],
    [{**SATZ, "reihe": "Bücher der Nacht"}],
    [{**SATZ, "titel": None}],
], ids=["unbekannt", "andere_nummer", "andere_reihe", "ohne_titel"])
def test_kennt_der_katalog_das_heft_nicht_bleibt_die_nummer(welt, saetze):
    h = reclam(welt, saetze)
    assert (h["vorschlag"], h["passend"], h["weitere"], h["nummer"]) == (
        None, [], [], "Reclam Nr. 99991")


def test_zuordnen_sendet_nur_was_stimmt(welt):
    h = reclam(welt)
    welt.sitzung.ordne_zu(h["kennung"], kennung(3))
    assert daten(welt.sende()) == [
        ("angabe_korrigiert", {"exemplar": kennung(3), "feld": feld, "wert": wert})
        for feld, wert in (("titel", TITEL), ("autoren", ["Muster, Vera"]),
                           ("reihe", "Reclams Universal-Bibliothek"), ("band", "99991"))]
    assert liste(welt) == []
    assert welt.sitzung.ansicht()["zaehler"]["gescannt"] == 0  # als gescannt gilt nichts


def test_ohne_autor_und_reihe_laut_katalog_bleibt_das_feld_unberuehrt(welt):
    h = reclam(welt, [{**SATZ, "autoren": []}])
    welt.sitzung.ordne_zu(h["kennung"], kennung(3))
    assert [e["daten"]["feld"] for e in welt.sende()] == ["titel", "reihe", "band"]


def scheitert_beim(monkeypatch, schlange, mal):
    """Das `mal`-te Ablegen scheitert, etwa weil die Platte voll ist."""
    echt, n = schlange.lege, itertools.count(1)

    def lege(*argumente):
        if next(n) == mal:
            raise OSError("voll")
        echt(*argumente)

    monkeypatch.setattr(schlange, "lege", lege)


@pytest.mark.parametrize("neustart", [True, False], ids=["nach_neustart", "im_selben_lauf"])
@pytest.mark.parametrize("mal", [2, 3, 5])
def test_eine_abgebrochene_zuordnung_wird_nachgeholt(welt, monkeypatch, mal, neustart):
    h = reclam(welt)
    with monkeypatch.context() as m:
        scheitert_beim(m, welt.sitzung._schlange, mal)
        with pytest.raises(OSError):
            welt.sitzung.ordne_zu(h["kennung"], kennung(3))
    w = Welt(welt.ordner, welt.fern).start() if neustart else welt
    assert {e["daten"]["feld"] for e in w.sende()} == {"titel", "autoren", "reihe", "band"}
    assert len(w.sende()) == 4 and liste(w) == []


def test_scheitert_schon_das_erste_ablegen_bleibt_alles_wie_es_war(welt, monkeypatch):
    h = reclam(welt)
    with monkeypatch.context() as m:
        scheitert_beim(m, welt.sitzung._schlange, 1)
        with pytest.raises(OSError):
            welt.sitzung.ordne_zu(h["kennung"], kennung(3))
    neu = Welt(welt.ordner, welt.fern).start()
    assert neu.sende() == [] and [x["kennung"] for x in liste(neu)] == [h["kennung"]]
    neu.sitzung.ordne_zu(h["kennung"], kennung(3))
    assert len(neu.sende()) == 4


def test_ein_beschaedigter_eintrag_verhindert_den_start_nicht(welt):
    h = reclam(welt)
    eintrag = next(e for e in welt.sitzung._schlange.hefte() if e["kennung"] == h["kennung"])
    for kaputt in ([{"kennung": "keine"}], [{}], 7):
        welt.sitzung._schlange.lege({**eintrag, "ereignisse": kaputt}, "hefte")
        neu = Welt(welt.ordner, welt.fern).start()
        assert neu.sende() == [] and liste(neu) == []
        assert len(neu.sitzung._schlange.hefte()) == 1  # bleibt liegen


# B7: nach dem Zuordnen werden die Zweifel neu verglichen
@pytest.mark.parametrize("n", [1, 3], ids=["ausgabe_gewaehlt", "nur_gelesen"])
def test_nach_dem_zuordnen_kennt_ein_zweifel_den_neuen_titel(welt, n):
    neuer = "Die Uhr am Fluss"
    welt.katalog[ANDERE_FREMDE] = [{"titel": neuer, "autoren": ["Muster, Vera"], "sprache": "de"}]
    welt.lies(ANDERE_FREMDE)
    welt.nachschlagen_fertig()
    (z,) = welt.zweifel
    assert z["kandidaten"] == []
    welt.sitzung.ordne_zu(reclam(welt, [{**SATZ, "titel": neuer}])["kennung"], kennung(n))
    (z,) = welt.zweifel
    assert [b["exemplar"] for b in z["kandidaten"]] == [kennung(n)]
    assert kennung(n) not in [b["exemplar"] for b in z["weitere"]]


@pytest.mark.parametrize(("n", "isbn"), [(1, ISBN), (2, ANDERE)], ids=["gewaehlt", "vorschlag"])
def test_ein_zugeordnetes_heft_hat_die_isbn_der_falschen_ausgabe_nicht_mehr(welt, n, isbn):
    """Sonst bekäme das Heft den Scan des Buchs, dem diese ISBN wirklich gehört."""
    welt.sitzung.ordne_zu(reclam(welt)["kennung"], kennung(n))
    welt.sende()
    for w in (welt, Welt(welt.ordner, welt.fern).start()):
        w.lies(isbn)
        w.nachschlagen_fertig()
        (z,) = w.zweifel
        assert z["isbn"] == isbn and z["kandidaten"] == [] and z["neu"]
    assert all(e["art"] != "isbn_gescannt" for e in welt.sende())


def test_ein_zugeordnetes_buch_steht_nicht_mehr_zur_wahl(welt):
    """Auch bevor die Pipeline die Angaben verarbeitet hat, und nach einem Neustart."""
    welt.sitzung.ordne_zu(reclam(welt)["kennung"], kennung(3))
    welt.sende()
    for w in (welt, Welt(welt.ordner, welt.fern).start()):
        w.katalog[RECLAM_ISBN] = [SATZ]
        w.sitzung.heft(RECLAM)
        w.nachschlagen_fertig()
        (h,) = liste(w)
        assert [b["exemplar"] for b in h["passend"] + h["weitere"]] == [kennung(1), kennung(2)]
        with pytest.raises(SitzungsFehler):
            w.sitzung.ordne_zu(h["kennung"], kennung(3))


def test_mit_scan_oder_bestaetigter_ausgabe_nicht_zur_wahl(tmp_path):
    fern = kasten()
    fern.exemplare[0]["isbn_gescannt"] = ISBN
    fern.exemplare[2]["bestaetigt"] = True
    fern.exemplare[2]["ausgabe"] = fern.ausgaben[0]["ausgabe"]
    welt = Welt(tmp_path, fern).start()
    h = reclam(welt)
    assert [b["exemplar"] for b in h["passend"] + h["weitere"]] == [kennung(2)]
    for exemplar in (kennung(1), kennung(3), kennung(4), "gibt-es-nicht"):
        with pytest.raises(SitzungsFehler):
            welt.sitzung.ordne_zu(h["kennung"], exemplar)
    assert welt.sende() == [] and len(liste(welt)) == 1


def test_ohne_vorschlag_laesst_sich_nichts_zuordnen(welt):
    h = reclam(welt, [])
    with pytest.raises(SitzungsFehler):
        welt.sitzung.ordne_zu(h["kennung"], kennung(3))


def test_ohne_erfasstes_heft_legt_das_programm_nichts_an(tmp_path):
    fern = nachgestellt.Server([nachgestellt.exemplar(1, gescannt=ISBN)])
    welt = Welt(tmp_path, fern).start()
    h = reclam(welt)
    assert h["vorschlag"] and (h["passend"], h["weitere"]) == ([], [])
    assert welt.sende() == [] and len(liste(welt)) == 1


def test_die_gescannte_isbn_nimmt_ihr_reclam_heft_aus_der_liste(welt):
    """Erst die Seite mit der Nummer gezeigt, dann umgedreht: Es hat doch eine ISBN."""
    welt.sitzung.waehle("K02", None)
    welt.sitzung.heft(RECLAM)
    welt.sitzung.waehle("K01", None)
    welt.sitzung.heft(RECLAM)
    welt.sitzung.heft(ISSN)
    welt.lies(ISBN)
    assert len(liste(welt)) == 2  # eine andere ISBN ändert nichts
    welt.lies(RECLAM_ISBN)
    assert [h["nummer"] for h in liste(welt)] == ["ISSN 1234-5679"]
    neu = Welt(welt.ordner, welt.fern).start()
    assert [h["nummer"] for h in liste(neu)] == ["ISSN 1234-5679"]
    neu.sitzung.waehle("K02", None)
    assert len(liste(neu)) == 1  # der andere Kasten behält seinen Eintrag


def test_scheitert_der_scan_bleibt_das_heft_in_der_liste(welt, monkeypatch):
    welt.sitzung.heft(RECLAM)
    with monkeypatch.context() as m:
        scheitert_beim(m, welt.sitzung._schlange, 1)
        with pytest.raises(OSError):
            welt.lies(RECLAM_ISBN)
    assert len(liste(welt)) == 1


def test_doch_eine_isbn_und_der_eintrag_ist_wieder_weg(welt):
    welt.sitzung.heft(ISSN)
    welt.sitzung.heft_mit_isbn(ISSN)
    welt.lies(ISBN)
    assert liste(welt) == [] and liste(Welt(welt.ordner, welt.fern).start()) == []


def test_ein_frueherer_eintrag_bleibt_dabei_stehen(welt):
    """Das liegende Buch hat eine ISBN; das Heft mit derselben ISSN davor hatte keine."""
    welt.sitzung.heft(ISSN)
    welt.sitzung.heft(ISSN)
    welt.sitzung.heft_mit_isbn(ISSN)
    assert len(liste(welt)) == 1


def test_eine_spaete_antwort_nach_dem_abhaken_aendert_nichts(welt):
    welt.reihen[NUMMER] = "Jahrbuch der Nacht"
    welt.sitzung.heft(ISSN)
    welt.sitzung.hake_ab(liste(welt)[0]["kennung"])
    welt.nachschlagen_fertig()
    assert liste(welt) == []


def test_abgehakt_waehrend_der_katalog_antwortet_bleibt_abgehakt(welt):
    welt.sitzung.heft(RECLAM)

    def antwortet(isbn):
        welt.sitzung.hake_ab(liste(welt)[0]["kennung"])
        return [SATZ]

    welt.katalog_fragt = antwortet
    welt.nachschlagen_fertig()
    assert welt.gefragt == [RECLAM_ISBN] and liste(welt) == []


def test_der_vorschlag_steht_auch_nach_einem_neustart_da(welt):
    vorher = reclam(welt)
    neu = Welt(welt.ordner, welt.fern).start()
    assert liste(neu) == [vorher] and neu.gefragt == []
    neu.sitzung.ordne_zu(vorher["kennung"], kennung(3))
    assert len(neu.sende()) == 4


def test_hefte_eines_anderen_datenbestands_erscheinen_nicht(welt):
    welt.sitzung.heft(ISSN)
    welt.fern.datenbestand = kennung(501)
    neu = Welt(welt.ordner, welt.fern).start()
    assert liste(neu) == [] and neu.sitzung.ansicht()["hefte_offen"] == 0
    welt.fern.datenbestand = kennung(500)
    assert len(liste(Welt(welt.ordner, welt.fern).start())) == 1  # gelöscht ist nichts


def test_ohne_antwort_fragt_das_naechste_mal_wieder(welt):
    def kaputt(isbn):
        raise OSError

    welt.katalog_fragt = kaputt
    welt.sitzung.heft(RECLAM)
    welt.nachschlagen_fertig()
    assert liste(welt)[0]["vorschlag"] is None
    welt.katalog_fragt = lambda isbn: [SATZ]
    welt.sitzung.heft(RECLAM)
    welt.nachschlagen_fertig()
    assert liste(welt)[0]["vorschlag"]["titel"] == TITEL


def test_ueber_die_seite(aufbau):
    seite = aufbau.seite()
    seite.post("/api/start", json={"kasten": "K01", "raum": None, "sammlung": "probe"})
    aufbau.kamera.zeige(bilder.mittig(bilder.strichcode(EAN)))
    m = warte(lambda: seite.get("/api/stand").json()["meldungen"], 60)[-1]
    assert (m["ton"], m["heft"]) == ("ohne", "ISSN 1234-5679")
    seite.post("/api/fertig")
    stand = seite.get("/api/stand").json()
    (h,) = stand["hefte"]
    assert seite.post("/api/heft/zuordnen", json={
        "kennung": h["kennung"], "exemplar": kennung(1)}).status_code == 409
    assert seite.post("/api/heft/abhaken", json={"kennung": "falsch"}).status_code == 409
    assert seite.post("/api/heft/abhaken", json={"kennung": h["kennung"]}).status_code == 200
    assert seite.get("/api/stand").json()["hefte"] == []
    aufbau.sitzung.sende()
    assert aufbau.fern.ereignisse == {}


def test_die_kamera_nimmt_das_heft_zurueck_wenn_die_isbn_doch_noch_kommt(tmp_path, konfig):
    """Vom Bild bis zur Liste: Der Betrieb reicht die späte ISBN an die Sitzung weiter."""
    aufbau = nachgestellt.Aufbau(tmp_path / "daten", konfig)
    zeilen = [TEXT_ISSN]
    aufbau.betrieb._ocr = lambda bild: Texterkennung(list(zeilen))(bild)
    try:
        aufbau.seite().post("/api/start", json={"kasten": "K01", "raum": None, "sammlung": "probe"})
        warte(aufbau.schlange.hefte, 60)
        zeilen[:] = [TEXT]
        warte(lambda: not aufbau.schlange.hefte(), 60)
    finally:
        aufbau.betrieb.aus()
