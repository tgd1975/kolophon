"""Exemplare bleiben: zuerst Überlappung im selben Bild, erst dann zwischen Bildern (contracts/)."""
import random
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from kolophon_core.funde import Fund
from kolophon_core.kennungen import Antwort, exemplare_zuordnen

T = datetime(2030, 1, 1, tzinfo=timezone.utc)


def fund(kennung, bild, platz, titel=None, oben=0.1):
    return Fund(kennung, bild, platz * 0.1, (platz + 1) * 0.1, titel=titel, oben=oben, unten=oben + 0.4)


def antwort(kennung, minuten, *funde):
    return Antwort(kennung, T + timedelta(minutes=minuten), funde)


def neu(fund_kennung):
    return "neu-" + fund_kennung


def ordne(antworten, schwellen, grenzen, bisher=None, bilder=None):
    if bilder is None:
        bilder = sorted({f.foto for a in antworten for f in a.funde})
    return exemplare_zuordnen(antworten, bilder, bisher or {}, neu, schwellen, grenzen)


def regal(kennung, minuten, bild, *titel, ab=0):
    return antwort(kennung, minuten,
                   *[fund(f"{kennung}-{i}", bild, ab + i, t) for i, t in enumerate(titel)])


def test_ueberlappende_bilder_teilen_die_exemplare(schwellen, grenzen):
    a = regal("a", 0, "b1", "Alpha", "Birke", "Citrin", ab=7)  # am rechten Bildrand
    b = regal("b", 1, "b2", "Citrin", "Dohle")
    ergebnis = ordne([a, b], schwellen, grenzen)
    assert ergebnis == {"a-0": "neu-a-0", "a-1": "neu-a-1", "a-2": "neu-a-2",
                        "b-0": "neu-a-2", "b-1": "neu-b-1"}


def test_neue_lesung_behaelt_die_kennung(schwellen, grenzen):
    erste = regal("a", 0, "b1", "Alpha", "Birke")
    zweite = antwort("b", 1, fund("x", "b1", 1.05, "Birke"), fund("y", "b1", 0.05, "Alfa"),
                     fund("z", "b1", 5, "Esche"))
    ergebnis = ordne([erste, zweite], schwellen, grenzen)
    assert (ergebnis["y"], ergebnis["x"], ergebnis["z"]) == ("neu-a-0", "neu-a-1", "neu-z")
    # Was die neue Antwort nicht mehr findet, bleibt
    assert ordne([erste, antwort("b", 1, fund("z", "b1", 5))], schwellen, grenzen)["a-1"] == "neu-a-1"


def test_liegende_stapel_werden_an_der_hoehe_unterschieden(schwellen, grenzen):
    erste = antwort("a", 0, fund("a1", "b1", 0, oben=0.0), fund("a2", "b1", 0, oben=0.5))
    zweite = antwort("b", 1, fund("x", "b1", 0, oben=0.5))
    assert ordne([erste, zweite], schwellen, grenzen)["x"] == "neu-a2"


def test_je_bild_und_antwort_hoechstens_ein_fund_je_exemplar(schwellen, grenzen):
    erste = antwort("a", 0, fund("a1", "b1", 0))
    doppelt = antwort("b", 1, fund("x", "b1", 0), fund("y", "b1", 0.2))
    spaeter = antwort("c", 2, fund("z", "b1", 0))
    ergebnis = ordne([erste, doppelt, spaeter], schwellen, grenzen)
    assert (ergebnis["x"], ergebnis["y"], ergebnis["z"]) == ("neu-a1", "neu-y", "neu-a1")


def test_bisherige_zuordnung_bleibt(schwellen, grenzen):
    a, b = regal("a", 0, "b1", "Alpha"), regal("b", 1, "b2", "Alpha")
    bisher = {"a-0": "e1", "b-0": "e2"}
    assert ordne([a, b], schwellen, grenzen, bisher) == bisher


def test_schrittweise_und_neu_gerechnet_ergeben_dasselbe(schwellen, grenzen):
    zufall = random.Random(5)
    for runde in range(20):
        titel = [zufall.choice(["Alpha", "Birke", "Citrin", "Dohle", "Esche", None]) for _ in range(16)]
        antworten = []
        for n in range(6):
            ab = zufall.randrange(0, 7)
            antworten.append(regal(f"r{runde}-{n}", n, f"b{zufall.randrange(3)}-{ab}", *titel[ab:ab + 10]))
        # Aufnahmereihenfolge: nach dem linken Rand am Regal
        bilder = sorted({a.funde[0].foto for a in antworten}, key=lambda b: (int(b.split("-")[1]), b))
        alles = ordne(antworten, schwellen, grenzen, bilder=bilder)
        schrittweise = {}
        for n in range(1, len(antworten) + 1):
            schrittweise = ordne(antworten[:n], schwellen, grenzen, schrittweise, bilder)
        assert schrittweise == alles
        gemischt = list(antworten)
        zufall.shuffle(gemischt)
        assert ordne(gemischt, schwellen, grenzen, bilder=bilder) == alles
        assert set(alles) == {f.kennung for a in antworten for f in a.funde}
        for a in antworten:
            eigene = [alles[f.kennung] for f in a.funde]
            assert len(set(eigene)) == len(eigene)


def test_dieselben_fotos_noch_einmal_legen_nichts_neu_an(schwellen, grenzen):
    """Die zweite Aufnahme bekommt dieselbe Antwort: gleiche Zeit, und sie kann zuerst kommen."""
    titel = ("Alpha", "Birke", "Citrin", "Dohle")
    erste = [regal("m", 0, "b1", *titel), regal("n", 0, "b2", "Citrin", "Dohle", "Esche")]
    bilder = ["b1", "b2", "c1", "c2"]
    bisher = ordne(erste, schwellen, grenzen, bilder=bilder[:2])
    zweite = [regal("a", 0, "c1", *titel), regal("z", 0, "c2", "Citrin", "Dohle", "Esche")]
    ergebnis = ordne(erste + zweite, schwellen, grenzen, bisher=bisher, bilder=bilder)
    assert set(ergebnis.values()) == set(bisher.values())
    assert [ergebnis[f"a-{i}"] for i in range(4)] == [ergebnis[f"m-{i}"] for i in range(4)]


BREITE = 0.11  # Rückenbreite als Anteil der Bildbreite
BUECHER = [f"Buch {i}" for i in range(13)]


def foto(bild, ab=0.0, *, buecher=BUECHER, ohne=(), beginn=0.0, rahmen={}, rest={}):
    """Foto, dessen linker Rand bei `ab` am Boden liegt. Buch i steht ab `beginn + i * BREITE`.

    `rahmen` setzt je Buch, wo das Modell es im Bild sieht; `rest` den Titel eines Anschnitts.
    """
    funde = []
    for i, titel in enumerate(buecher):
        links = beginn + i * BREITE - ab
        links, rechts = rahmen.get(i, (max(0.0, links), min(1.0, links + BREITE)))
        if i in ohne or rechts - links <= 1e-9:
            continue
        funde.append(Fund(f"{bild}-{i:02}", bild, links, rechts, titel=rest.get(i, titel)))
    return funde


def in_reihenfolge(*fotos):
    """Die Antworten einer Aufnahme."""
    return [replace(antwort(f[0].foto, n, *f), aufnahme="a") for n, f in enumerate(fotos)]


def je_buch(ergebnis):
    """Buchnummer -> ihre Exemplare."""
    buecher = {}
    for kennung, exemplar in ergebnis.items():
        buecher.setdefault(int(kennung.split("-")[1]), set()).add(exemplar)
    return buecher


def schraeg(anschnitt, titel, **mehr):
    """Freihändig schräg: Am rechten Rand liegen die Rahmen um 0,03 zu weit links.

    Buch 9 ist kaum zu sehen und verfehlt nach dem Ausrichten seine Stelle. Buch 8 daneben ist
    anders gelesen als sonst, damit die Verschiebung nicht in den Maßstab eingeht.
    """
    return foto("b1", rahmen={8: (0.85, 0.96), 9: (anschnitt, 1.0)},
                rest={8: "Bach acht", 9: titel},
                ohne={10, 11, 12}, **mehr)


@pytest.mark.parametrize("anschnitt, titel", [
    (0.955, "Rest eines Namens"),  # falsch gelesen
    (0.94, None),  # gar nicht gelesen, teils vom Rahmen des Nachbarn verdeckt
])
def test_anschnitt_neben_seinem_buch_geht_in_ihm_auf(schwellen, grenzen, anschnitt, titel):
    antworten = in_reihenfolge(schraeg(anschnitt, titel), foto("b2", 0.52))
    buecher = je_buch(ordne(antworten, schwellen, grenzen))
    assert sorted(buecher) == list(range(13))
    assert all(len(e) == 1 for e in buecher.values())
    assert len(set().union(*buecher.values())) == 13


def test_zwei_anschnitte_vor_dem_ganzen_buch_ergeben_ein_exemplar(schwellen, grenzen):
    """Die beiden decken einander zu wenig; erst das dritte Foto zeigt das Buch ganz."""
    fotos = [foto("b1", -0.04, beginn=0.04), foto("b2", 0.02, beginn=0.04),
             foto("b3", 0.52, beginn=0.04)]
    buecher = je_buch(ordne(in_reihenfolge(*fotos), schwellen, grenzen))
    assert all(len(e) == 1 for e in buecher.values())
    assert len(set().union(*buecher.values())) == 13


def test_anschnitt_ohne_ganzes_gegenstueck_bleibt(schwellen, grenzen):
    """Kein anderes Foto zeigt Buch 9: Das Buch dahinter ist es nicht."""
    antworten = in_reihenfolge(schraeg(0.94, None), foto("b2", 0.52, ohne={9}))
    ergebnis = ordne(antworten, schwellen, grenzen)
    assert list(ergebnis.values()).count(ergebnis["b1-09"]) == 1


def test_anschnitt_des_zweiten_doppels_macht_kein_drittes(schwellen, grenzen):
    doppelt = BUECHER[:8] + ["Zeder", "Zeder"] + BUECHER[10:]
    antworten = in_reihenfolge(schraeg(0.94, None, buecher=doppelt),
                               foto("b2", 0.52, buecher=doppelt))
    ergebnis = ordne(antworten, schwellen, grenzen)
    assert ergebnis["b1-09"] == ergebnis["b2-09"] != ergebnis["b2-08"] == ergebnis["b1-08"]
    assert len(set(ergebnis.values())) == 13


def test_ein_vergebenes_exemplar_eines_anschnitts_bleibt(schwellen, grenzen):
    fotos = [foto("b1", -0.04, beginn=0.04), foto("b2", 0.02, beginn=0.04),
             foto("b3", 0.52, beginn=0.04)]
    antworten = in_reihenfolge(*fotos)
    bisher = ordne(antworten[:2], schwellen, grenzen)
    assert bisher["b1-08"] != bisher["b2-08"]
    ergebnis = ordne(antworten, schwellen, grenzen, bisher=bisher)
    assert {k: ergebnis[k] for k in bisher} == bisher


def test_eine_spaetere_aufnahme_nimmt_kein_exemplar_weg(schwellen, grenzen):
    """Was eine Aufnahme ergeben hat, bleibt, egal ob danach auf einmal oder Schritt für Schritt."""
    erste = in_reihenfolge(foto("b1", -0.04, beginn=0.04), foto("b2", 0.02, beginn=0.04))
    zweite = [replace(antwort("b3", 5, *foto("b3", 0.52, beginn=0.04)), aufnahme="z")]
    bilder = ["b1", "b2", "b3"]
    vorher = ordne(erste, schwellen, grenzen, bilder=bilder[:2])
    assert vorher["b1-08"] != vorher["b2-08"]
    alles = ordne(erste + zweite, schwellen, grenzen, bilder=bilder)
    assert alles == ordne(erste + zweite, schwellen, grenzen, bisher=vorher, bilder=bilder)
