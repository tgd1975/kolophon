"""Welches erfasste Buch eines Kastens ist mit einem Scan gemeint? Alle Titel und ISBNs sind erfunden."""
from kolophon_core.serienscan import Art, Kastenbuch, zuordnen

ISBN = "9783000000003"
ANDERE = "9783000000010"
DRITTE = "9783000000027"


def buch(exemplar, *, position=1, boden="B1", **angaben):
    standort = {"kasten": "K01", "boden": boden, "reihe": 1, "position": position}
    return Kastenbuch(exemplar=exemplar, standort=standort, **angaben)


def angabe(titel="Der Garten der Zahlen", autoren=("Vera Muster",), **mehr):
    return {"titel": titel, "autoren": list(autoren), "sprache": "de", **mehr}


def test_die_geltende_isbn_trifft_genau_ein_buch():
    ergebnis = zuordnen(ISBN, [buch("a", isbn=ISBN), buch("b", isbn=ANDERE)])
    assert (ergebnis.art, ergebnis.exemplar) == (Art.EINDEUTIG, "a")


def test_die_geltende_isbn_geht_vor_den_moeglichen_ausgaben():
    buecher = [buch("a", ausgaben=frozenset({ISBN})), buch("b", isbn=ISBN)]
    assert zuordnen(ISBN, buecher).exemplar == "b"


def test_sonst_zaehlen_die_moeglichen_ausgaben():
    buecher = [buch("a", isbn=ANDERE, ausgaben=frozenset({ISBN})), buch("b")]
    ergebnis = zuordnen(ISBN, buecher)
    assert (ergebnis.art, ergebnis.exemplar) == (Art.EINDEUTIG, "a")


def test_sonst_titel_und_autor_aus_dem_katalog():
    buecher = [
        buch("a", titel="Garten der Zahlen", autoren=("Muster, Vera",), sprache="de"),
        buch("b", titel="Ein ganz anderes Buch", autoren=("Vera Muster",)),
    ]
    ergebnis = zuordnen(ISBN, buecher, [angabe()])
    assert (ergebnis.art, ergebnis.exemplar) == (Art.EINDEUTIG, "a")


def test_ohne_katalog_bleibt_es_ein_zweifel():
    ergebnis = zuordnen(ISBN, [buch("a", titel="Der Garten der Zahlen", autoren=("Vera Muster",))])
    assert (ergebnis.art, ergebnis.exemplar, ergebnis.kandidaten) == (Art.ZWEIFEL, None, ())


def test_ein_anderer_autor_passt_nicht():
    buecher = [buch("a", titel="Der Garten der Zahlen", autoren=("Otto Beispiel",))]
    assert zuordnen(ISBN, buecher, [angabe()]).kandidaten == ()


def test_ein_anderer_band_passt_nicht():
    buecher = [buch("a", titel="Die Chronik, Band 1", autoren=("Vera Muster",))]
    ergebnis = zuordnen(ISBN, buecher, [angabe("Die Chronik", bandzaehlung=["2"])])
    assert (ergebnis.art, ergebnis.kandidaten) == (Art.ZWEIFEL, ())


def test_nur_der_titel_ohne_autor_ist_nicht_eindeutig():
    """Ohne Autor passt ein Titel wie „Gedichte“ zu vielem: lieber fragen."""
    buecher = [buch("a", titel="Der Garten der Zahlen")]
    ergebnis = zuordnen(ISBN, buecher, [angabe()])
    assert (ergebnis.art, ergebnis.kandidaten) == (Art.ZWEIFEL, ("a",))
    buecher = [buch("a", titel="Der Garten der Zahlen", autoren=("Vera Muster",))]
    assert zuordnen(ISBN, buecher, [angabe(autoren=())]).art == Art.ZWEIFEL


def test_mehrere_passende_sind_ein_zweifel_in_der_reihenfolge_im_regal():
    buecher = [
        buch("c", isbn=ISBN, boden="B10"), buch("b", isbn=ISBN, boden="B2", position=7),
        buch("a", isbn=ISBN, boden="B2", position=3), buch("d", isbn=ANDERE),
    ]
    ergebnis = zuordnen(ISBN, buecher)
    assert (ergebnis.art, ergebnis.exemplar) == (Art.ZWEIFEL, None)
    assert ergebnis.kandidaten == ("a", "b", "c")


def test_dieselbe_isbn_noch_einmal_aendert_nichts():
    ergebnis = zuordnen(ISBN, [buch("a", isbn=ISBN, gescannt=ISBN), buch("b", isbn=ANDERE)])
    assert (ergebnis.art, ergebnis.exemplar, ergebnis.kandidaten) == (Art.SCHON_GESCANNT, "a", ())


def test_ein_zweites_passendes_buch_ist_eine_frage_und_kein_stiller_scan():
    buecher = [
        buch("a", isbn=ISBN, gescannt=ISBN), buch("b", isbn=ISBN, position=2),
        buch("c", ausgaben=frozenset({ISBN}), position=3),
        buch("d", titel="Der Garten der Zahlen", autoren=("Vera Muster",), position=4),
    ]
    ergebnis = zuordnen(ISBN, buecher, [angabe()])
    assert (ergebnis.art, ergebnis.exemplar) == (Art.SCHON_GESCANNT, "a")
    assert ergebnis.kandidaten == ("b", "c", "d")


def test_ein_scan_mit_anderer_isbn_belegt_das_buch():
    """Das passende Buch ist schon vergeben: Das nächstbeste wird gefragt, nicht genommen."""
    buecher = [buch("a", isbn=ISBN, gescannt=ANDERE), buch("b", ausgaben=frozenset({ISBN}))]
    ergebnis = zuordnen(ISBN, buecher)
    assert (ergebnis.art, ergebnis.kandidaten) == (Art.ZWEIFEL, ("b",))


def test_von_zwei_gleichen_bleibt_das_ohne_scan():
    buecher = [buch("a", isbn=ISBN, gescannt=DRITTE), buch("b", isbn=ISBN)]
    assert zuordnen(ISBN, buecher).exemplar == "b"


def test_ein_leerer_kasten_ist_ein_zweifel():
    assert zuordnen(ISBN, []).art == Art.ZWEIFEL


def test_ueber_den_titel_nicht_an_eine_bestaetigte_ausgabe_mit_anderer_isbn():
    """Ein Mensch hat die Ausgabe bestimmt: Eine andere ISBN passt dann nicht von selbst dazu."""
    werk = {"titel": "Der Garten der Zahlen", "autoren": ("Vera Muster",), "isbn": ANDERE}
    ergebnis = zuordnen(ISBN, [buch("a", bestaetigt=True, **werk)], [angabe()])
    assert (ergebnis.art, ergebnis.kandidaten) == (Art.ZWEIFEL, ("a",))
    # Nur von der KI bestimmt: Die gescannte ISBN gilt mehr
    assert zuordnen(ISBN, [buch("a", **werk)], [angabe()]).exemplar == "a"
    # Bestätigt, aber ohne ISBN: keine andere, die widerspricht
    ohne = buch("a", bestaetigt=True, **(werk | {"isbn": None}))
    assert zuordnen(ISBN, [ohne], [angabe()]).exemplar == "a"
