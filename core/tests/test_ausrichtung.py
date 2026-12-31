import random
import time

import pytest

from conftest import lade
from kolophon_core.ausrichtung import Foto, ausrichten
from kolophon_core.funde import Fund
from kolophon_core.schwellen import grenzen_lesen
from kolophon_core.zusammenfuehren import zusammenfuehren

BREITE = 0.1  # ein Rücken ist ein Zehntel des Bilds breit
GRENZEN = grenzen_lesen(lade("grenzen.toml"))


def foto(name, buecher, *, ab=0.0, massstab=1.0, ohne=()):
    """Bild, dessen linker Rand am Rücken Nummer `ab` des Regals liegt."""
    funde = []
    for nummer, buch in enumerate(buecher):
        links = (nummer - ab) * BREITE * massstab
        rechts = links + BREITE * massstab
        if nummer in ohne or links < -1e-9 or rechts > 1 + 1e-9:
            continue
        titel, band = buch if isinstance(buch, tuple) else (buch, None)
        funde.append(Fund(f"{name}-{nummer}", name, links, rechts, titel=titel, band=band,
                          sicherheit=0.7))
    return Foto(name, tuple(funde))


def lies(fotos, schwellen):
    abschnitte = ausrichten(fotos, schwellen, GRENZEN)
    return abschnitte, [zusammenfuehren(a.funde, schwellen) for a in abschnitte]


REGAL = ["Alpha", "Birke", "Citrin", "Dohle", "Esche", "Farn", "Gneis", "Hasel", "Iris",
         "Jade", "Kiesel", "Linde", "Moos", "Nelke", "Opal", "Pappel"]


def test_drei_ueberlappende_bilder_ergeben_das_regal(schwellen):
    abschnitte, (ruecken,) = lies(
        [foto("f1", REGAL), foto("f2", REGAL, ab=3), foto("f3", REGAL, ab=6)], schwellen
    )
    assert len(abschnitte) == 1
    assert [r.titel for r in ruecken] == REGAL
    assert [a.foto for a in abschnitte[0].ausschnitte] == ["f1", "f2", "f3"]


def test_doppelexemplar_bleibt_erhalten(schwellen):
    regal = REGAL[:6] + ["Zeder", "Zeder"] + REGAL[6:10]
    _, (ruecken,) = lies([foto("f1", regal), foto("f2", regal, ab=2)], schwellen)
    assert [r.titel for r in ruecken] == regal


def test_anderer_massstab_und_uebersehener_ruecken(schwellen):
    _, (ruecken,) = lies(
        [foto("f1", REGAL, ohne={5}), foto("f2", REGAL, ab=3, massstab=1.1)], schwellen
    )
    assert [r.titel for r in ruecken] == REGAL[: len(ruecken)]
    assert len(ruecken) == 12


def test_baende_werden_an_der_nummer_erkannt(schwellen):
    regal = [("Chronik", str(n)) for n in range(1, 14)]
    _, (ruecken,) = lies([foto("f1", regal), foto("f2", regal, ab=3)], schwellen)
    assert [r.band for r in ruecken] == [str(n) for n in range(1, 14)]


@pytest.mark.parametrize(
    "zweites",
    [
        foto("f2", ["Chronik"] * 13, ab=3),  # lauter gleiche Lesungen: Versatz offen
        foto("f2", ["Quarz", "Raps", "Salbei"]),  # nichts gemeinsam
        foto("f2", [None, None, None]),  # nichts gelesen
        Foto("f2", ()),
    ],
)
def test_unklarer_anschluss_wird_nicht_geraten(schwellen, zweites):
    erstes = foto("f1", ["Chronik"] * 13 if zweites.funde and zweites.funde[0].titel == "Chronik"
                  else REGAL)
    abschnitte = ausrichten([erstes, zweites], schwellen, GRENZEN)
    assert len(abschnitte) == 2
    assert sum(len(a.funde) for a in abschnitte) == len(erstes.funde) + len(zweites.funde)


def test_keine_fotos(schwellen):
    assert ausrichten([], schwellen, GRENZEN) == ()


def test_rahmen_ohne_breite_beim_ausrichten(schwellen):
    erstes = Foto("f1", (Fund("a", "f1", 0.5, 0.5, titel="Alpha"),))
    zweites = Foto("f2", (Fund("b", "f2", 0.1, 0.1, titel="Alpha"),))
    assert len(ausrichten([erstes, zweites], schwellen, GRENZEN)) == 2


@pytest.mark.parametrize("saat", range(40))
def test_im_zufallsregal_geht_kein_buch_verloren(schwellen, saat):
    """Überlappung, Maßstab, Messfehler, Übersehenes und Doppelexemplare sind zufällig."""
    zufall = random.Random(saat)
    breiten = [zufall.uniform(0.025, 0.07) for _ in range(40)]
    titel = [f"Buch {i}" for i in range(40)]
    for i in zufall.sample(range(39), 3):
        titel[i + 1] = titel[i]
    fotos, start, gesehen = [], 0.0, set()
    for n in range(3):
        massstab, funde = zufall.uniform(0.92, 1.08), []
        for i in range(40):
            links = (sum(breiten[:i]) - start) * massstab
            rechts = links + breiten[i] * massstab
            if links < 0 or rechts > 1 or zufall.random() < 0.05:
                continue
            gesehen.add(i)
            funde.append(Fund(f"{n}-{i}", f"f{n}", links + zufall.gauss(0, 0.002),
                              rechts + zufall.gauss(0, 0.002),
                              titel=titel[i] if zufall.random() > 0.08 else None))
        fotos.append(Foto(f"f{n}", tuple(funde)))
        start += zufall.uniform(0.3, 0.7)
    abschnitte, gruppen = lies(fotos, schwellen)
    if len(abschnitte) > 1:
        return  # gemeldet statt geraten
    buecher = [{int(k.split("-")[1]) for k in r.funde} for r in gruppen[0]]
    assert all(len(b) == 1 for b in buecher), "zwei Bücher zu einem verschmolzen"
    assert set().union(*buecher) == gesehen


@pytest.mark.parametrize("saat", range(25))
def test_reihenfolge_und_doppelte_funde_sind_egal(schwellen, saat):
    zufall = random.Random(saat)
    regal = [zufall.choice(["Alpha", "Birke", "Citrin", "Dohle", "Esche", None]) for _ in range(20)]
    fotos = [foto("f1", regal), foto("f2", regal, ab=3, massstab=1.05), foto("f3", regal, ab=7)]

    def gemischt(f):
        funde = list(f.funde) * 2
        zufall.shuffle(funde)
        return Foto(f.kennung, tuple(funde))

    erwartet = ausrichten(fotos, schwellen, GRENZEN)
    assert ausrichten([gemischt(f) for f in fotos], schwellen, GRENZEN) == erwartet


def test_dasselbe_foto_zweimal(schwellen):
    f = foto("f1", REGAL)
    assert ausrichten([f, f], schwellen, GRENZEN) == ausrichten([f], schwellen, GRENZEN)


def voll(name, titel):
    return Foto(name, tuple(
        Fund(f"{name}-{i:03}", name, i / len(titel), (i + 1) / len(titel), titel=t)
        for i, t in enumerate(titel)
    ))


def test_sechzig_gleiche_titel_dauern_nicht_lange(schwellen):
    beginn = time.perf_counter()
    abschnitte = ausrichten([voll("f1", ["Chronik"] * 60), voll("f2", ["Chronik"] * 60)],
                            schwellen, GRENZEN)
    assert time.perf_counter() - beginn < 2
    assert len(abschnitte) == 2  # unsicher statt geraten


def test_zu_viele_funde_in_einem_foto_sind_unsicher(schwellen):
    titel = [f"Buch {i}" for i in range(GRENZEN.funde_je_foto + 1)]
    abschnitte = ausrichten([voll("f1", titel), voll("f2", titel)], schwellen, GRENZEN)
    assert len(abschnitte) == 2
    assert sum(len(a.funde) for a in abschnitte) == 2 * len(titel)


def test_zwei_gleich_gute_lagen_werden_nicht_geraten(schwellen):
    erstes = foto("f1", ["Alpha", "Alpha", "Dohle"])
    zweites = foto("f2", ["Alpha", "Dohle", "Dohle"])
    assert len(ausrichten([erstes, zweites], schwellen, GRENZEN)) == 2


def test_ein_widerspruch_wiegt_eine_uebereinstimmung_auf(schwellen):
    erstes, zweites = foto("f1", ["Alpha", "Alpha"]), foto("f2", ["Alpha", "Birke"])
    assert len(ausrichten([erstes, zweites], schwellen, GRENZEN)) == 2


@pytest.mark.parametrize("massstab, abschnitte", [(1.15, 1), (0.85, 1), (1.6, 2), (0.6, 2)])
def test_der_massstab_darf_nur_wenig_abweichen(schwellen, massstab, abschnitte):
    zweites = foto("f2", REGAL, ab=3, massstab=massstab)
    assert len(ausrichten([foto("f1", REGAL), zweites], schwellen, GRENZEN)) == abschnitte


def test_auch_verwackelte_gleiche_titel_dauern_nicht_lange(schwellen):
    zufall = random.Random(4)

    def verwackelt(name):
        return Foto(name, tuple(
            Fund(f"{name}-{i:02}", name, i / 60 + zufall.gauss(0, 0.001),
                 (i + 1) / 60 + zufall.gauss(0, 0.001), titel="Chronik")
            for i in range(60)
        ))

    fotos = [verwackelt("f1"), verwackelt("f2")]
    beginn = time.perf_counter()
    abschnitte = ausrichten(fotos, schwellen, GRENZEN)
    assert time.perf_counter() - beginn < 2
    assert len(abschnitte) == 2
