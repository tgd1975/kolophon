"""Umgestellt oder doppelt (contracts/README.md), je Regel mindestens ein Test."""
from dataclasses import replace
from datetime import datetime

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from kolophon_core import umstellen
from kolophon_core.plaetze import Platz, Wohnungen
from kolophon_core.sichtungen import Gesehen

from umstellwelt import Welt, buch, zeit

ATLAS, GEZEITEN, NEBEL, UHR = (
    "Atlas der leisen Inseln", "Gezeiten der Papierstadt", "Register der Nebel",
    "Die Uhrmacherin von Quell")
ISBN = "9783000000010"


def kasten_mit(*titel, **angaben) -> Welt:
    w = Welt()
    w.lauf(w.foto("a", 0, list(titel), **angaben))
    return w


def hinweise(w: Welt) -> list:
    return [z for z in w.zeilen.values() if z.umstellung and z.exemplar == z.umgestelltes_exemplar]


# --- Regel 1 und 2: am Platz ---

def test_regel_2_ein_fund_nach_der_lage_bleibt_ohne_suche_und_ohne_vergleich():
    w = kasten_mit(ATLAS)
    w.lauf(w.foto("b", 1, [{"titel": ATLAS, "gruppe": "E-a.1"}]))
    assert w.wo("b.1") == "E-a.1" and w.zeilen["b.1"].entscheidung == "platz"
    assert not w.verglichen


def test_regel_2_widersprechende_titel_zweier_durchgaenge_sind_nicht_dasselbe_buch():
    w = kasten_mit(ATLAS)
    w.lauf(w.foto("b", 2, [{"titel": NEBEL, "gruppe": "E-a.1"}]))
    assert w.wo("b.1") != "E-a.1" and w.zeilen["b.1"].entscheidung == "neu"


def test_regel_2_widersprechende_baende_am_platz_sind_zwei_buecher():
    w = kasten_mit({"titel": "Chronik 1"})
    w.lauf(w.foto("b", 2, [{"titel": "Chronik 2", "gruppe": "E-a.1"}]))
    assert w.wo("b.1") != "E-a.1"


def test_regel_2_ein_scan_nimmt_am_platz_das_buch_ohne_scan():
    w = Welt()
    w.lauf(w.foto("a", 0, [{"titel": ATLAS, "isbns": frozenset([ISBN])}]))
    w.buecher["E-a.1"].isbn = ISBN
    w.lauf(w.scan("s1", 1, ISBN, titel=ATLAS))
    assert w.wo("s1") == "E-a.1" and w.zeilen["s1"].entscheidung == "platz"
    w.lauf(w.scan("s2", 2, ISBN, titel=ATLAS))
    # Nur Bücher mit Scan haben sie dort: ein weiteres Exemplar daneben
    assert w.wo("s2") == "E-s2" and w.zeilen["s2"].entscheidung == "neu"


# --- Der Reihe nach (Regel 2) ---

def test_ein_unveraendertes_fach_noch_einmal_fotografiert_bringt_kein_neues_buch():
    titel = [ATLAS, None, None, GEZEITEN, None, None]
    w = kasten_mit(*titel)
    w.lauf(w.foto("b", 2, titel))
    assert set(w.buecher) == {f"E-a.{i}" for i in range(1, 7)}
    assert [w.wo(f"b.{i}") for i in range(1, 7)] == [f"E-a.{i}" for i in range(1, 7)]


def test_zwei_gleiche_buecher_nebeneinander_bleiben_der_reihe_nach():
    w = kasten_mit(ATLAS, ATLAS)
    w.lauf(w.foto("b", 2, [ATLAS, ATLAS]))
    assert (w.wo("b.1"), w.wo("b.2")) == ("E-a.1", "E-a.2") and not w.fragen


def test_dreissig_buecher_und_ein_zweites_foto_mit_siebzehn_ruecken():
    """Der Ablauf aus der Praxis: 30 Bücher im Fach, 14 ohne Titel; das zweite Foto zeigt nur 17
    Rücken, davon 4 unlesbar, einige Titel etwas anders gelesen."""
    namen = ["Birkenzimmer", "Kupferwind", "Salzkontor", "Nachtfähre", "Lindenprobe",
             "Steinkalender", "Federwaage", "Glasgarten", "Mühlenbrief", "Torfmond",
             "Leuchtwerk", "Distelsaat", "Hafenchor", "Rabenmaß", "Winterlinse", "Quittenjahr"]
    erstes = []
    for platz in range(30):
        erstes.append(None if platz % 2 and platz < 28 else namen.pop())
    assert erstes.count(None) == 14
    w = kasten_mit(*erstes)
    assert len(w.buecher) == 30

    zweites = [erstes[i] for i in (0, 1, 2, 4, 6, 7, 8, 10, 12, 14, 16, 18, 20, 22, 24, 26, 29)]
    for i in (3, 9):  # zwei gelesene werden unlesbar, zwei unlesbare bleiben es
        zweites[i] = None
    zweites[0] = zweites[0][:-1]  # ein Zeichen fehlt
    zweites[2] = "Die " + zweites[2]
    zweites[5] = zweites[5] or None
    assert len(zweites) == 17 and zweites.count(None) >= 4
    w.lauf(w.foto("b", 2, zweites))
    assert len(w.buecher) == 30
    assert all(w.zeilen[f"b.{i}"].entscheidung in ("platz", "fach") for i in range(1, 18))


def test_mehr_ruecken_als_buecher_im_fach_bringt_die_ueberzaehligen_neu():
    w = kasten_mit(None, None)
    w.lauf(w.foto("b", 2, [None, None, None]))
    assert len(w.buecher) == 3


def test_ein_neues_gelesenes_buch_nimmt_keinem_unlesbaren_den_platz_wenn_zwei_uebrig_sind():
    w = kasten_mit(None, None)
    w.lauf(w.foto("b", 2, [None, NEBEL, None]))
    assert (w.wo("b.1"), w.wo("b.3")) == ("E-a.1", "E-a.2") and w.wo("b.2") == "E-b.2"


def test_widerspruch_zur_geltenden_angabe_verhindert_die_zuordnung_der_reihe_nach():
    w = kasten_mit({"titel": None, "gelesen": buch(None)})  # vom Rücken war nichts zu lesen
    w.buecher["E-a.1"].buch = buch(ATLAS)  # aus einer bestätigten Ausgabe
    w.lauf(w.foto("b", 2, [NEBEL]))
    assert w.wo("b.1") == "E-b.1"


def mit_eingaben(*titel) -> Welt:
    w = kasten_mit(*titel)
    for b in w.buecher.values():
        b.eingaben = b.gescannt = True
    return w


def ohne_neues(w: Welt, vorher: int) -> None:
    """Der Reihe nach fragt nie ein Modell."""
    assert len(w.buecher) == vorher and not w.verglichen


def test_dreissig_unlesbare_mit_eingaben_und_ein_ruecken_weniger_bringen_kein_neues_buch():
    w = mit_eingaben(*[None] * 30)
    w.urteil = "unklar"
    w.lauf(w.foto("b", 2, [None] * 29))
    ohne_neues(w, 30)


@pytest.mark.parametrize("titel, zweites", [
    ([ATLAS] + [None] * 10, [None] * 10 + [ATLAS]),
    ([ATLAS] + [None] * 10 + [GEZEITEN], [GEZEITEN] + [None] * 10 + [ATLAS]),
    ([None] * 5 + [ATLAS] + [None] * 5, [ATLAS] + [None] * 10),
], ids=["ans andere Ende", "getauscht", "aus der Mitte"])
def test_ein_im_fach_umgeraeumtes_buch_bringt_keine_neuen(titel, zweites):
    w = mit_eingaben(*titel)
    w.urteil = "unklar"
    w.lauf(w.foto("b", 2, zweites))
    ohne_neues(w, len(titel))
    assert w.buecher[w.wo(f"b.{zweites.index(ATLAS) + 1}")].buch.titel == ATLAS


def test_wartende_funde_werden_zwischen_den_schon_entschiedenen_eingeordnet():
    """Regel 12: Im ersten Lauf warten acht Funde. Anker sind dann die schon entschiedenen."""
    titel = [ATLAS] + [None] * 8 + [GEZEITEN]
    w = mit_eingaben(*titel)
    w.urteil = "unklar"
    zweites = w.foto("b", 2, titel)
    w.wartet = {f"b.{i}" for i in range(2, 10)}
    w.lauf(zweites)
    w.wartet = set()
    w.lauf([s for s in zweites if s.kennung not in w.zeilen])
    ohne_neues(w, 10)
    assert [w.wo(f"b.{i}") for i in range(1, 11)] == [f"E-a.{i}" for i in range(1, 11)]


def test_wartende_funde_halten_ihren_platz_in_der_reihe():
    w = kasten_mit(None, None, None)
    zweites = w.foto("b", 2, [None, None, None])
    w.wartet = {"b.1"}
    w.lauf(zweites)
    assert (w.wo("b.2"), w.wo("b.3")) == ("E-a.2", "E-a.3")


def test_ein_abgegebenes_buch_bekommt_der_reihe_nach_nichts():
    w = kasten_mit(None, None)
    w.buecher["E-a.1"].abgegeben = True
    w.lauf(w.foto("b", 2, [None, None]))
    assert "E-a.1" not in {w.wo("b.1"), w.wo("b.2")} and len(w.buecher) == 3


def test_mehr_ruecken_als_buecher_nur_die_ueberzaehligen_sind_neu_auch_gegen_die_reihe():
    """Was zwischen den Nachbarn nichts findet, sucht im ganzen Fach weiter."""
    w = kasten_mit(None, None, ATLAS)
    w.lauf(w.foto("b", 2, [ATLAS, None, None, None]))
    assert len(w.buecher) == 4


def test_ein_gesperrtes_buch_das_zur_wahl_stand_zaehlt_fuer_die_sperre():
    w = kasten_mit(None)
    w.buecher["E-a.1"].eingaben = w.buecher["E-a.1"].gesperrt = True
    w.lauf(w.foto("b", 2, [None, None]))
    (neu,) = [i for i in ("b.1", "b.2") if w.wo(i) != "E-a.1"]
    assert "E-a.1" in w.zeilen[neu].gleich_fuer_sperre


def test_bei_ungleicher_zahl_zaehlt_ein_gesperrtes_fuer_alle_unlesbaren_dort():
    """Welcher Rücken das gesperrte Buch ist, sieht niemand."""
    w = kasten_mit(None, None, None)
    w.buecher["E-a.3"].eingaben = w.buecher["E-a.3"].gesperrt = True
    w.lauf(w.foto("b", 2, [None, None]))
    for i in ("b.1", "b.2"):
        assert w.wo(i) == "E-a.3" or "E-a.3" in w.zeilen[i].gleich_fuer_sperre, i
    assert not w.verglichen


def test_bei_ungleicher_zahl_zaehlt_ein_gesperrtes_auch_fuer_einen_neu_lesbaren_ruecken():
    # Zwei Bücher ohne Titel, eines gesperrt; das neue Foto zeigt nur noch einen Rücken, jetzt lesbar
    for gesperrt, frei in (("E-a.1", "E-a.2"), ("E-a.2", "E-a.1")):
        w = kasten_mit(None, None)
        w.buecher[gesperrt].gesperrt = True
        w.lauf(w.foto("b", 2, [NEBEL]))
        assert w.wo("b.1") in (gesperrt, frei)
        assert {w.wo("b.1"), *w.zeilen["b.1"].gleich_fuer_sperre} >= {gesperrt}


def test_bei_ungleicher_zahl_zaehlt_kein_gesperrtes_fuer_einen_ruecken_mit_gleichem_titel():
    w = kasten_mit(ATLAS, None, None)
    w.buecher["E-a.2"].gesperrt = True
    w.lauf(w.foto("b", 2, [ATLAS]))
    assert w.wo("b.1") == "E-a.1" and not w.zeilen["b.1"].gleich_fuer_sperre


def test_bei_gleicher_zahl_zaehlt_kein_gesperrtes_fuer_die_anderen():
    w = kasten_mit(None, None)
    w.buecher["E-a.1"].eingaben = w.buecher["E-a.1"].gesperrt = True
    w.lauf(w.foto("b", 2, [None, None]))
    assert (w.wo("b.1"), w.wo("b.2")) == ("E-a.1", "E-a.2")
    assert not any(z.gleich_fuer_sperre for z in w.zeilen.values())


def test_widerspricht_nur_der_titel_am_platz_zaehlt_das_gesperrte_fuer_die_sperre():
    w = kasten_mit(ATLAS)
    w.buecher["E-a.1"].gesperrt = True
    w.lauf(w.foto("b", 2, [{"titel": NEBEL, "gruppe": "E-a.1"}]))
    assert w.wo("b.1") != "E-a.1" and w.zeilen["b.1"].gleich_fuer_sperre == ("E-a.1",)


def test_ein_wartender_unlesbarer_ruecken_nennt_die_nicht_gesehenen_seines_fachs():
    """Damit eine Vormerkung zu ihm schon vor dem nächsten Lauf eines davon zurückhält."""
    w = kasten_mit(ATLAS, None, None)
    zweites = w.foto("b", 2, [ATLAS, None])
    w.wartet = {"b.2"}
    ergebnis = w.lauf(zweites)
    assert ergebnis.wartend == {"offen:b.2": ("E-a.2", "E-a.3")}


def test_der_reihe_nach_gilt_zwischen_denselben_nachbarn():
    w = kasten_mit(None, ATLAS, None)
    w.lauf(w.foto("b", 2, [None, ATLAS]))
    # Links vom Nachbarn bleibt links: nie das Buch rechts davon
    assert w.wo("b.1") == "E-a.1"


# --- Regel 3: im selben Kasten ---

def test_regel_3_im_selben_fach_ohne_vergleich_und_ohne_hinweis():
    w = kasten_mit(ATLAS, GEZEITEN)
    w.urteil = "verschieden"  # dürfte nicht gefragt werden
    w.lauf(w.foto("b", 2, [GEZEITEN, ATLAS]))
    assert (w.wo("b.1"), w.wo("b.2")) == ("E-a.2", "E-a.1")
    assert not w.verglichen and not hinweise(w) and len(w.buecher) == 2


def test_regel_3_ein_foto_des_ganzen_kastens_findet_auch_im_anderen_fach():
    w = kasten_mit(ATLAS)
    w.lauf(w.foto("b", 2, [{"titel": ATLAS, "boden": "B2"}], ganzer=True))
    assert w.wo("b.B2.1") == "E-a.1" and w.zeilen["b.B2.1"].entscheidung == "fach"
    assert w.platz("E-a.1") == ("K01", "B2") and not hinweise(w)


def test_regel_3_ein_foto_eines_fachs_meldet_den_wechsel_dorthin():
    w = kasten_mit(ATLAS)
    w.lauf(w.foto("b", 2, [ATLAS], boden="B2"))
    assert w.zeilen["b.1"].entscheidung == "umgestellt" and hinweise(w)


def test_regel_3_ein_buch_ohne_fach_bekommt_beim_ersten_foto_seinen_platz():
    w = Welt()
    w.lauf(w.scan("s", 0, ISBN, titel=ATLAS))
    assert w.platz("E-s") == ("K01", None)
    w.lauf(w.foto("b", 2, [ATLAS]))
    assert w.wo("b.1") == "E-s" and w.platz("E-s") == ("K01", "B1") and not hinweise(w)


# --- Regel 4: in der Wohnung ---

def test_regel_4_ein_kasten_nach_dem_umstellen_bringt_nichts_doppelt():
    w = Welt()
    w.lauf(w.foto("a", 0, [ATLAS, GEZEITEN], kasten="K01", ganzer=True))
    w.lauf(w.foto("b", 0.1, [NEBEL], kasten="K02", ganzer=True))
    w.lauf(w.foto("c", 2, [ATLAS, NEBEL], kasten="K02", ganzer=True))
    assert w.wo("c.1") == "E-a.1" and w.zeilen["c.1"].entscheidung == "umgestellt"
    assert len(w.buecher) == 3 and w.platz("E-a.1") == ("K02", "B1")
    (z,) = hinweise(w)
    assert (z.von.kasten, z.nach.kasten, z.vergleich) == ("K01", "K02", "passt")
    assert (z.ruecken_vorher, z.ruecken_nachher) == ("bild-a.1", "bild-c.1")


def test_regel_4_ein_abgegebenes_buch_kommt_nicht_in_frage():
    w = kasten_mit(ATLAS)
    w.buecher["E-a.1"].abgegeben = True
    w.lauf(w.foto("b", 2, [ATLAS], kasten="K02"))
    assert w.wo("b.1") == "E-b.1"


def test_regel_4_ueber_den_titel_nie_mit_anderer_gescannter_isbn():
    w = kasten_mit(ATLAS)
    w.buecher["E-a.1"].fest = "9783000000027"
    w.lauf(w.scan("s", 2, ISBN, titel=ATLAS, kasten="K02"))
    assert w.wo("s") == "E-s"


def test_regel_4_zwei_ruecken_einer_aufnahme_gehen_nie_an_dasselbe_exemplar():
    w = kasten_mit(ATLAS)
    w.lauf(w.foto("b", 2, [ATLAS, ATLAS], kasten="K02"))
    assert w.wo("b.1") == "E-a.1" and w.wo("b.2") == "E-b.2"


def test_regel_4_im_selben_durchgang_an_zwei_plaetzen_sind_es_zwei():
    w = Welt()
    w.lauf(w.foto("a", 0, [ATLAS], kasten="K01"))
    w.lauf(w.foto("b", 0.2, [ATLAS], kasten="K02"))
    assert w.wo("b.1") == "E-b.1" and w.zeilen["b.1"].gleich_fuer_sperre == ("E-a.1",)


def test_regel_4_nach_der_pause_ist_es_umgestellt():
    w = Welt()
    w.lauf(w.foto("a", 0, [ATLAS], kasten="K01"))
    w.lauf(w.foto("b", 1, [ATLAS], kasten="K02"))
    assert w.wo("b.1") == "E-a.1"


def test_regel_4_je_platz_zaehlt_nur_die_juengste_aufnahme_des_durchgangs():
    w = Welt()
    w.lauf(w.foto("a", 0, [ATLAS], kasten="K01"))
    w.lauf(w.foto("b", 0.2, [GEZEITEN], kasten="K01"))
    w.lauf(w.foto("c", 0.4, [ATLAS], kasten="K02"))
    assert w.wo("c.1") == "E-a.1"


def test_regel_4_zwischen_zwei_wohnungen_wird_nichts_zusammengelegt():
    w = Welt(Wohnungen({"K01": "W1", "K02": "W2"}, 2))
    w.lauf(w.foto("a", 0, [ATLAS], kasten="K01"))
    w.lauf(w.foto("b", 2, [ATLAS], kasten="K02"))
    assert w.wo("b.1") == "E-b.1" and not w.fragen


def test_regel_4_ohne_sichere_wohnung_wird_gefragt():
    w = Welt(Wohnungen({"K01": "W1", "K03": "W2"}, 2))
    w.lauf(w.foto("a", 0, [ATLAS], kasten="K01"))
    w.lauf(w.foto("b", 2, [ATLAS], kasten="K02"))
    (frage,) = w.fragen.values()
    assert frage.grund == "wohnung_unbekannt" and frage.kandidaten == ("E-a.1",)
    assert w.zeilen["b.1"].exemplar is None and len(w.buecher) == 1


def test_regel_4_eine_aeltere_sichtung_stellt_nichts_um():
    w = Welt()
    w.lauf(w.foto("neu", 5, [ATLAS], kasten="K02"))
    w.lauf(w.foto("alt", 0, [ATLAS], kasten="K01"))
    assert w.wo("alt.1") == "E-neu.1" and w.platz("E-neu.1") == ("K02", "B1") and not hinweise(w)


# --- Regel 5: Rückenvergleich ---

def test_regel_5_deutlich_verschieden_ist_ein_eigenes_buch_und_fuer_die_sperre_dasselbe():
    w = Welt()
    w.urteil = "verschieden"
    w.lauf(w.foto("a", 0, [ATLAS], kasten="K01"))
    w.lauf(w.foto("b", 2, [ATLAS], kasten="K02"))
    assert w.wo("b.1") == "E-b.1" and w.zeilen["b.1"].gleich_fuer_sperre == ("E-a.1",)
    assert w.verglichen == [("bild-a.1", "bild-b.1")], "der ältere zuerst"


def test_regel_5_ohne_ruecken_ist_es_unklar_und_ohne_aufruf():
    w = Welt()
    w.lauf(w.scan("s", 0, ISBN, titel=ATLAS))
    w.lauf(w.foto("b", 2, [ATLAS], kasten="K02"))
    (z,) = hinweise(w)
    assert z.vergleich == "unklar" and z.ruecken_vorher is None and not w.verglichen


def test_regel_5_solange_die_antwort_fehlt_bleibt_die_sichtung_offen():
    w = Welt()
    w.urteil = None
    w.lauf(w.foto("a", 0, [ATLAS], kasten="K01"))
    ergebnis = w.lauf(w.foto("b", 2, [ATLAS], kasten="K02"))
    assert "b.1" not in w.zeilen and len(w.buecher) == 1
    assert ergebnis.wartend == {"offen:b.1": ("E-a.1",)}
    w.urteil = "passt"
    w.lauf([w.sichtungen["b.1"]])
    assert w.wo("b.1") == "E-a.1"


# --- Regel 6 und 7: zurück am alten Platz, trennen ---

def umgestellt() -> Welt:
    w = Welt()
    w.lauf(w.foto("a", 0, [ATLAS], kasten="K01"))
    w.lauf(w.foto("b", 2, [ATLAS], kasten="K02"))
    assert w.wo("b.1") == "E-a.1"
    return w


def test_regel_6_zeigt_der_alte_platz_das_buch_noch_werden_es_zwei():
    w = umgestellt()
    w.lauf(w.foto("c", 4, [ATLAS], kasten="K01"))
    neu = "T-U-b.1"
    assert w.wo("c.1") == "E-a.1" and w.wo("b.1") == neu
    assert w.platz("E-a.1") == ("K01", "B1") and w.platz(neu) == ("K02", "B1")
    assert w.zeilen["b.1"].umgestelltes_exemplar == "E-a.1" and not hinweise(w)


def test_regel_6_war_der_alte_platz_leer_ist_es_zurueckgestellt():
    w = umgestellt()
    w.lauf(w.foto("leer", 3, [GEZEITEN], kasten="K01"))
    w.lauf(w.foto("c", 4, [ATLAS], kasten="K01"))
    assert w.wo("c.1") == "E-a.1" and len(w.buecher) == 2


def test_regel_6_unlesbares_auf_der_aufnahme_belegt_nichts():
    w = umgestellt()
    w.lauf(w.foto("leer", 3, [GEZEITEN], kasten="K01"))
    w.ohne_beleg.add(("leer", "B1"))
    w.lauf(w.foto("c", 4, [ATLAS], kasten="K01"))
    assert len({w.wo("b.1"), w.wo("c.1")}) == 2


def test_regel_6_erst_der_alte_dann_der_neue_kasten_zaehlt():
    w = Welt()
    w.lauf(w.foto("a", 0, [ATLAS], kasten="K01"))
    w.lauf(w.foto("leer", 2, [GEZEITEN], kasten="K01"))
    w.lauf(w.foto("b", 2.1, [ATLAS], kasten="K02"))
    w.lauf(w.foto("c", 4, [ATLAS], kasten="K01"))
    assert w.wo("c.1") == "E-a.1" and w.wo("b.1") == "E-a.1"


def test_regel_7_doch_zwei_buecher_trennt_und_bleibt_getrennt():
    w = umgestellt()
    umstellung = w.zeilen["b.1"].umstellung
    w.buecher["E-a.1"].eingaben = True
    w.lauf(trennungen=[umstellung])
    neu = f"T-{umstellung}"
    assert w.wo("a.1") == "E-a.1" and w.wo("b.1") == neu
    assert w.platz("E-a.1") == ("K01", "B1") and w.platz(neu) == ("K02", "B1")
    stand = dict(w.zeilen)
    w.lauf(trennungen=[umstellung])
    assert w.zeilen == stand and len(w.buecher) == 2
    # Beide kommen in Frage: Das Programm legt sie nie zusammen, es fragt
    w.lauf(w.foto("d", 6, [ATLAS], kasten="K03"))
    (frage,) = w.fragen.values()
    assert frage.kandidaten == ("E-a.1", neu) and frage.grund == "mehrere_passen"


def test_regel_7_spaetere_sichtungen_am_neuen_platz_gehen_mit():
    w = umgestellt()
    umstellung = w.zeilen["b.1"].umstellung
    w.lauf(w.foto("b2", 5, [{"titel": ATLAS, "gruppe": "E-a.1"}], kasten="K02"))
    w.lauf(w.scan("s", 6, ISBN, kasten="K02", genannt="E-a.1"))
    w.lauf(trennungen=[umstellung])
    assert {w.wo("b.1"), w.wo("b2.1"), w.wo("s")} == {f"T-{umstellung}"}


# --- Regel 8: Frage ---

def zwei_kandidaten() -> Welt:
    w = Welt()
    w.lauf(w.foto("a", 0, [ATLAS], kasten="K01"))
    w.lauf(w.foto("b", 0.1, [ATLAS], kasten="K02"))
    w.lauf(w.foto("c", 3, [ATLAS], kasten="K03"))
    (frage,) = w.fragen.values()
    assert frage.grund == "mehrere_passen" and frage.kandidaten == ("E-a.1", "E-b.1")
    assert w.zeilen["c.1"].entscheidung == "frage" and len(w.buecher) == 2
    return w


def test_regel_8_die_frage_bleibt_bis_zur_antwort():
    w = zwei_kandidaten()
    stand = dict(w.zeilen)
    w.lauf()
    assert w.zeilen == stand and list(w.fragen) == ["F-c.1"]


def test_regel_8_die_erste_wirksame_antwort_gilt():
    w = zwei_kandidaten()
    w.lauf(antworten={"F-c.1": ["E-fremd", "E-b.1", "E-a.1"]})
    z = w.zeilen["c.1"]
    assert (z.exemplar, z.entscheidung, z.frage) == ("E-b.1", "antwort", "F-c.1")
    assert z.umstellung and not w.fragen and w.platz("E-b.1") == ("K03", "B1")


def test_regel_8_keines_davon_ist_ein_eigenes_buch():
    w = zwei_kandidaten()
    w.lauf(antworten={"F-c.1": [None]})
    assert w.wo("c.1") == "E-c.1" and w.zeilen["c.1"].entscheidung == "antwort"


def test_regel_8_bleibt_nur_ein_kandidat_entscheidet_regel_4():
    w = zwei_kandidaten()
    w.buecher["E-b.1"].abgegeben = True
    w.lauf()
    assert w.wo("c.1") == "E-a.1" and w.zeilen["c.1"].entscheidung == "umgestellt"


def test_regel_8_ein_neuer_fund_nach_der_lage_gehoert_zur_offenen_sichtung():
    w = zwei_kandidaten()
    w.lauf(w.foto("c2", 4, [{"titel": ATLAS, "gruppe": "frage:F-c.1"}], kasten="K03"))
    assert w.zeilen["c2.1"].frage == "F-c.1" and w.zeilen["c2.1"].exemplar is None
    w.lauf(antworten={"F-c.1": ["E-a.1"]})
    assert w.wo("c.1") == w.wo("c2.1") == "E-a.1"


def frage_mit_ausgeschiedenem() -> Welt:
    """Ein Kandidat scheidet nur wegen des Rückens aus, zwei bleiben: Frage."""
    w = Welt()
    for nummer, kasten in enumerate(("K01", "K02", "K03")):
        w.lauf(w.foto(f"a{nummer}", nummer / 10, [ATLAS], kasten=kasten))
    w.urteile = {("bild-a0.1", "bild-c.1"): "verschieden"}
    w.lauf(w.foto("c", 3, [ATLAS], kasten="K04"))
    assert w.zeilen["c.1"].gleich_fuer_sperre == ("E-a0.1",) and list(w.fragen) == ["F-c.1"]
    return w


def test_eine_offene_frage_behaelt_wer_fuer_die_sperre_zaehlt():
    w = frage_mit_ausgeschiedenem()
    w.urteile = {}  # Auch wenn es die Antwort von damals nicht mehr gibt
    stand = dict(w.zeilen)
    w.lauf()
    assert w.zeilen == stand
    w.lauf(antworten={"F-c.1": [None]})
    assert "E-a0.1" in w.zeilen["c.1"].gleich_fuer_sperre


def test_eine_offene_frage_behaelt_das_gesperrte_das_im_fach_zur_wahl_stand():
    """Es zählt nur im Lauf, der der Reihe nach sucht; die Frage bleibt länger."""
    w = Welt()
    w.lauf(w.foto("x", 0, [ATLAS], kasten="K05"))
    w.lauf(w.foto("y", 0.1, [ATLAS], kasten="K06"))
    w.lauf(w.foto("a", 3, [None]))
    w.buecher["E-a.1"].gesperrt = w.buecher["E-a.1"].eingaben = True
    w.lauf(w.foto("b", 6, [ATLAS]))
    assert w.zeilen["b.1"].gleich_fuer_sperre == ("E-a.1",) and list(w.fragen) == ["F-b.1"]
    stand = dict(w.zeilen)
    w.lauf()
    assert w.zeilen == stand
    w.lauf(antworten={"F-b.1": [None]})
    assert w.zeilen["b.1"].gleich_fuer_sperre == ("E-a.1",)


def test_gesucht_wird_nicht_in_jedem_buch_des_bestands(monkeypatch):
    """Bei 3.000 Büchern darf eine Aufnahme nicht jedes mit jedem Rücken vergleichen."""
    namen = [a + b for a in ("Birken", "Kupfer", "Salz", "Lerchen", "Torf", "Distel", "Hafen", "Raben",
                             "Winter", "Quitten")
             for b in ("zimmer", "wind", "kontor", "probe", "kalender", "waage", "garten", "brief",
                       "mond", "werk")]
    w = Welt()
    for nummer in range(10):
        w.lauf(w.foto(f"a{nummer}", nummer, namen[nummer * 10:nummer * 10 + 10], boden=f"B{nummer}"))
    aufrufe = []
    echt = umstellen.gleiches_buch
    monkeypatch.setattr(umstellen, "gleiches_buch", lambda *a: aufrufe.append(1) or echt(*a))
    w.lauf(w.foto("b", 20, namen[:10], kasten="K02"))
    assert w.wo("b.1") == "E-a0.1" and len(aufrufe) <= 30


# --- Regeln 10 bis 12: Scan und Warten ---

def test_regel_10_ein_scan_mit_exemplar_und_standort_stellt_um():
    w = kasten_mit(ATLAS)
    w.lauf(w.scan("s", 2, ISBN, kasten="K02", genannt="E-a.1"))
    z = w.zeilen["s"]
    assert (z.entscheidung, z.exemplar, z.vergleich) == ("genannt", "E-a.1", "unklar")
    assert w.platz("E-a.1") == ("K02", None) and z.ruecken_vorher == "bild-a.1"


def test_regel_10_in_einer_anderen_wohnung_zaehlt_der_scan_der_platz_bleibt():
    w = Welt(Wohnungen({"K01": "W1", "K02": "W2"}, 2))
    w.lauf(w.foto("a", 0, [ATLAS]))
    w.lauf(w.scan("s", 2, ISBN, kasten="K02", genannt="E-a.1"))
    assert w.wo("s") == "E-a.1" and w.platz("E-a.1") == ("K01", "B1") and not hinweise(w)


def test_regel_11_ein_eigenes_buch_wird_nicht_gesucht():
    w = Welt()
    w.lauf(w.scan("s", 0, ISBN, titel=ATLAS))
    w.lauf(w.scan("s2", 1, ISBN, titel=ATLAS, eigenes_buch=True))
    assert w.wo("s2") == "E-s2" and w.zeilen["s2"].entscheidung == "neu"


def test_regel_12_eine_wartende_sichtung_bekommt_keine_zeile():
    w = Welt()
    w.wartet = {"s", "b.1"}
    w.lauf(w.scan("s", 0, ISBN, titel=ATLAS))
    w.lauf(w.foto("b", 1, [ATLAS]))
    assert not w.zeilen and not w.buecher
    w.wartet = set()
    w.lauf([w.sichtungen["s"], w.sichtungen["b.1"]])
    assert w.wo("s") == w.wo("b.1") == "E-s"


# --- Testfälle aus der Prüfung des Vertrags ---

def test_das_aeltere_foto_des_zweiten_exemplars_kommt_spaet():
    w = Welt()
    w.lauf(w.foto("b", 2, [ATLAS], kasten="K02"))
    w.lauf(w.foto("a", 0, [ATLAS], kasten="K01"))
    assert w.wo("a.1") == "E-b.1"
    w.lauf(w.foto("c", 4, [ATLAS], kasten="K01"))
    assert len(w.buecher) == 2 and w.wo("c.1") == w.wo("a.1") != w.wo("b.1")


def test_im_durchgang_verdeckt_und_doch_zwei():
    w = Welt()
    w.lauf(w.foto("a", 0, [ATLAS], kasten="K01"))
    w.lauf(w.foto("a2", 0.1, [GEZEITEN], kasten="K01"))  # Atlas verdeckt
    w.ohne_beleg.add(("a2", "B1"))
    w.lauf(w.foto("b", 0.2, [ATLAS], kasten="K02"))
    w.lauf(w.foto("c", 3, [ATLAS], kasten="K01"))
    assert w.wo("c.1") == "E-a.1" and w.wo("b.1") != "E-a.1"


# --- Grenzfälle der Regeln ---


def frage_neben_gesperrtem() -> Welt:
    """Eine offene Frage, und eines der ausgeschiedenen Bücher ist gesperrt."""
    w = Welt()
    w.lauf(w.foto("a", 0, [ATLAS], kasten="K01"))
    w.lauf(w.foto("b", 0.1, [ATLAS], kasten="K02"))
    w.lauf(w.foto("x", 0.2, [None], kasten="K03"))
    w.buecher["E-x.1"].gesperrt = w.buecher["E-x.1"].eingaben = True
    w.lauf(w.foto("c", 3, [ATLAS], kasten="K03"))
    assert w.zeilen["c.1"].entscheidung == "frage"
    return w


def test_ein_zweiter_lauf_behaelt_bei_der_frage_das_gesperrte():
    w = frage_neben_gesperrtem()
    stand = dict(w.zeilen)
    assert w.zeilen["c.1"].gleich_fuer_sperre == ("E-x.1",)
    w.lauf()
    assert w.zeilen == stand


def test_regel_8_auch_keines_davon_behaelt_das_gesperrte_fuer_die_sperre():
    w = frage_neben_gesperrtem()
    w.lauf(antworten={"F-c.1": [None]})
    assert "E-x.1" in w.zeilen["c.1"].gleich_fuer_sperre


def test_regel_8_eine_antwort_auf_ein_buch_derselben_aufnahme_gilt_nicht():
    w = zwei_kandidaten()
    w.lauf(w.foto("c2", 4, [{"titel": ATLAS, "gruppe": "frage:F-c.1"}], kasten="K03"))
    w.buecher["E-a.1"].gesehen.append(Gesehen("c2.9", zeit(4), Platz("K03", "B1"), "fund", "c2"))
    w.lauf(antworten={"F-c.1": ["E-a.1"]})
    assert w.zeilen["c.1"].exemplar != "E-a.1"


def test_regel_5_ein_verschiedener_ruecken_bei_einer_frage_zaehlt_fuer_die_sperre():
    w = zwei_kandidaten()
    w.lauf(w.foto("d", 3.1, [ATLAS], kasten="K04"))
    w.urteile[("bild-a.1", "bild-e.1")] = "verschieden"
    w.lauf(w.foto("e", 9, [ATLAS], kasten="K05"))
    assert "E-a.1" in w.zeilen["e.1"].gleich_fuer_sperre


def test_ein_spaet_eingetroffenes_foto_aendert_den_von_hand_gesetzten_platz_nicht():
    w = kasten_mit(ATLAS)
    w.buecher["E-a.1"].platz, w.buecher["E-a.1"].von_hand = Platz("K05", "B1"), zeit(3)
    w.lauf(w.foto("b", 2, [ATLAS], kasten="K02"))
    assert w.platz("E-a.1") == ("K05", "B1")


def test_regel_3_ein_scan_bei_zwei_passenden_im_kasten_fragt():
    w = kasten_mit(ATLAS, ATLAS)
    w.lauf(w.scan("s", 2, ISBN, titel=ATLAS, boden="B2"))
    assert w.zeilen["s"].entscheidung == "frage"


def test_regel_6_eine_aeltere_sichtung_am_alten_platz_trennt_nicht():
    w = umgestellt()
    w.lauf(w.foto("alt", 1, [ATLAS], kasten="K01"))
    assert w.wo("alt.1") == "E-a.1" and len(w.buecher) == 1 and w.platz("E-a.1") == ("K02", "B1")


def test_regel_4_bei_einer_wohnung_zaehlt_auch_ein_kasten_ohne_regal():
    w = Welt(Wohnungen({"K01": "W1"}, 1))
    w.lauf(w.foto("a", 0, [ATLAS]))
    w.lauf(w.foto("b", 2, [ATLAS], kasten="K02"))
    assert w.wo("b.1") == "E-a.1" and not w.fragen


def test_regel_4_ein_anderer_band_ist_nicht_das_gleiche_buch():
    w = kasten_mit({"titel": "Chronik", "buch": buch("Chronik", band="1")})
    w.lauf(w.foto("b", 2, [{"titel": "Chronik", "buch": buch("Chronik", band="2")}], kasten="K02"))
    assert w.wo("b.1") == "E-b.1"


def test_regel_4_die_pause_zaehlt_ab_dem_ende_der_aufnahme():
    w = Welt()
    w.lauf(w.foto("a", 0, [ATLAS], minuten=40))
    w.lauf(w.foto("b", 0.5, [ATLAS], kasten="K02"))
    assert w.wo("b.1") == "E-b.1"


def test_regel_4_eine_unfertige_aufnahme_verdraengt_die_juengste_nicht():
    w = kasten_mit(ATLAS)
    b = w.foto("b", 0.2, [GEZEITEN])
    w.aufnahmen["b"] = replace(w.aufnahmen["b"], fertig=False)
    w.lauf(b)
    w.lauf(w.foto("c", 0.4, [ATLAS], kasten="K02"))
    assert w.wo("c.1") == "E-c.1"


def test_regel_3_ein_scan_eines_gescannten_buchs_im_anderen_fach_gibt_einen_hinweis():
    w = Welt()
    w.lauf(w.scan("s1", 0, ISBN, titel=ATLAS, boden="B1"))
    w.lauf(w.scan("s2", 2, ISBN, titel=ATLAS, boden="B2"))
    assert w.zeilen["s2"].entscheidung == "umgestellt" and hinweise(w)


def test_regel_6_deutlich_verschieden_am_alten_platz_ist_ein_anderes_buch():
    w = umgestellt()
    w.urteil = "verschieden"
    w.lauf(w.foto("c", 4, [ATLAS], kasten="K01"))
    assert w.wo("c.1") == "E-c.1" and w.platz("E-a.1") == ("K02", "B1")


def test_regel_6_ohne_antwort_des_vergleichs_bleibt_die_sichtung_offen():
    w = umgestellt()
    w.urteil = None
    w.lauf(w.foto("c", 4, [ATLAS], kasten="K01"))
    assert "c.1" not in w.zeilen and len(w.buecher) == 1


def test_regel_6_eine_aufnahme_vor_dem_buch_belegt_nichts():
    w = Welt()
    w.lauf(w.foto("leer", 0, [GEZEITEN]))
    w.lauf(w.foto("a", 1, [ATLAS, GEZEITEN]))
    w.lauf(w.foto("b", 3, [ATLAS], kasten="K02"))
    w.lauf(w.foto("c", 5, [ATLAS]))
    assert w.wo("b.1") != w.wo("c.1")


def test_regel_6_eine_unfertige_aufnahme_belegt_nichts():
    w = umgestellt()
    leer = w.foto("leer", 3, [GEZEITEN])
    w.aufnahmen["leer"] = replace(w.aufnahmen["leer"], fertig=False)
    w.lauf(leer)
    w.lauf(w.foto("c", 4, [ATLAS]))
    assert w.wo("b.1") != w.wo("c.1")


def test_regel_7_beim_trennen_bleibt_der_von_hand_gesetzte_platz():
    w = umgestellt()
    w.buecher["E-a.1"].platz, w.buecher["E-a.1"].von_hand = Platz("K05", "B1"), zeit(3)
    w.lauf(trennungen=[w.zeilen["b.1"].umstellung])
    assert w.platz("E-a.1") == ("K05", "B1")


def test_regel_7_ein_getrenntes_paar_fragt_auch_beim_foto_des_ganzen_kastens():
    w = umgestellt()
    w.lauf(trennungen=[w.zeilen["b.1"].umstellung])
    w.lauf(w.foto("d", 6, [{"titel": ATLAS, "boden": "B2"}], kasten="K02", ganzer=True))
    assert len(w.fragen) == 1


def test_regel_7_trennen_und_ein_neues_foto_im_selben_lauf():
    w = umgestellt()
    w.lauf(w.foto("d", 6, [ATLAS], kasten="K03"), trennungen=[w.zeilen["b.1"].umstellung])
    assert [len(f.kandidaten) for f in w.fragen.values()] == [2]


def test_regel_10_ohne_sichere_wohnung_stellt_der_scan_um_mit_hinweis():
    w = Welt(Wohnungen({"K01": "W1", "K03": "W2"}, 2))
    w.lauf(w.foto("a", 0, [ATLAS]))
    w.lauf(w.scan("s", 2, ISBN, kasten="K02", genannt="E-a.1"))
    assert w.platz("E-a.1") == ("K02", None) and hinweise(w)


def test_regel_10_die_isbn_eines_scans_gilt_schon_im_selben_lauf():
    w = kasten_mit(ATLAS)
    w.lauf(w.scan("s", 2, ISBN, kasten="K01", genannt="E-a.1") + w.scan("s2", 3, ISBN, kasten="K02"))
    assert w.wo("s2") == "E-a.1"


# --- Grenzfälle der Reihenfolge ---


def test_dieselbe_lesung_wie_frueher_widerspricht_einer_korrektur_nicht():
    w = kasten_mit({"titel": ATLAS, "gelesen": buch(ATLAS)})
    w.buecher["E-a.1"].buch = buch("Ganz anderes Werk")
    w.lauf(w.foto("b", 2, [ATLAS]))
    assert w.wo("b.1") == "E-a.1"


def test_der_reihe_nach_nie_an_ein_buch_das_im_durchgang_anderswo_stand():
    w = Welt()
    w.lauf(w.foto("a", 0, [None]))
    w.lauf(w.foto("b", 2, [{"titel": None}], kasten="K02"))
    w.buecher["E-a.1"].gesehen.append(Gesehen("b.9", zeit(2), Platz("K02", "B1"), "fund", "b"))
    w.lauf(w.foto("c", 2.2, [None]))
    assert w.wo("c.1") == "E-c.1"


def test_ein_gelesener_ruecken_mit_buch_anderswo_nimmt_keines_ohne_titel():
    w = kasten_mit(None)
    w.lauf(w.foto("b", 2, [ATLAS], kasten="K02"))
    w.lauf(w.foto("c", 4, [ATLAS]))
    assert w.wo("c.1") == "E-b.1"


def test_gelesene_ruecken_kommen_zuerst_zu_aehnlich_betitelten():
    w = kasten_mit(ATLAS, None)
    w.lauf(w.foto("b", 2, [None, ATLAS[:-1]]))
    assert w.wo("b.2") == "E-a.1"


def test_ein_gelesener_und_ein_unlesbarer_tauschen_ohne_neues_buch():
    w = kasten_mit(None, GEZEITEN)
    w.lauf(w.foto("b", 2, [None, NEBEL]))
    assert len(w.buecher) == 2


def test_ohne_gesperrtes_buch_entsteht_bei_ungleicher_zahl_kein_sperrpaar():
    w = kasten_mit(None)
    w.lauf(w.foto("b", 2, [None, None]))
    assert not any(z.gleich_fuer_sperre for z in w.zeilen.values())


# --- Ein zweiter Lauf ändert nichts ---

TITEL = st.sampled_from([ATLAS, GEZEITEN, NEBEL, UHR, None])
# Wenige verschiedene Titel in vier Kästen: So entstehen Fragen und Ausgeschiedene
SCHRITT = st.tuples(st.sampled_from(["K01", "K02", "K03", "K04"]), st.sampled_from(["B1", "B2"]),
                    st.booleans(), st.lists(st.sampled_from([ATLAS, ATLAS, GEZEITEN, None]), max_size=3),
                    st.sampled_from([0.1, 2]))


@settings(max_examples=300, deadline=None)
@given(st.lists(SCHRITT, min_size=1, max_size=5), st.data())
def test_ein_zweiter_lauf_mit_demselben_bestand_aendert_nichts(schritte, daten):
    # K01 und K03 in verschiedenen Wohnungen, K02 und K04 in keinem Regal
    w = Welt(Wohnungen({"K01": "W1", "K03": "W2"}, 2))
    urteile = {}

    def vergleiche(alt, neu):
        w.verglichen.append((alt, neu))
        if (alt, neu) not in urteile:
            urteile[alt, neu] = daten.draw(st.sampled_from(["passt", "unklar", "verschieden"]))
        return urteile[alt, neu]

    w._vergleiche = vergleiche
    stunde = 0.0
    for nummer, (kasten, boden, ganzer, titel, weiter) in enumerate(schritte):
        stunde += weiter
        w.lauf(w.foto(f"a{nummer}", stunde, titel, kasten=kasten, boden=boden, ganzer=ganzer))
        for _, buch_ in sorted(w.buecher.items()):
            if not buch_.gesperrt and daten.draw(st.booleans()):
                buch_.gesperrt = buch_.eingaben = True
    zeilen, buecher, fragen = dict(w.zeilen), repr(sorted(w.buecher.items())), list(w.fragen)
    w.verglichen.clear()
    w.lauf()
    assert w.zeilen == zeilen and repr(sorted(w.buecher.items())) == buecher
    assert list(w.fragen) == fragen
    # Nur offene Fragen werden noch einmal geprüft; Entschiedenes nie
    assert bool(w.verglichen) <= bool(fragen)


@given(st.lists(TITEL, min_size=1, max_size=8), st.data())
def test_ein_unveraendertes_fach_bringt_nie_ein_neues_buch(titel, daten):
    """Auch wenn Rücken beim zweiten Mal unlesbar sind oder fehlen."""
    w = kasten_mit(*titel)
    zweites = [t for t in titel if daten.draw(st.booleans())]
    zweites = [t if daten.draw(st.booleans()) else None for t in zweites]
    vorher = set(w.buecher)
    w.lauf(w.foto("b", 2, zweites))
    assert set(w.buecher) == vorher
