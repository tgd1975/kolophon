"""Der Anschluss an K10plus, mit erfundenen Antworten (Issue 71)."""
from urllib.parse import parse_qs, urlsplit

import pytest

from hilfen import CONFIG, WURZEL
from kolophon_pipeline import ausgaben, konfiguration
from kolophon_pipeline.kataloge import vorhandene
from kolophon_pipeline.kataloge.basis import Suche

# Nur Druckausgaben: weder elektronische Fassungen noch Mikroformen, keine Zeitschriften, keine Aufsätze
NUR_BUECHER = 'pica.bbg="A*" not pica.bbg="Ab*" not pica.bbg="As*"'


def _feld(tag, ind2=" ", **unter):
    teile = "".join(f'<subfield code="{c.lstrip("_")}">{w}</subfield>' for c, w in unter.items())
    return f'<datafield tag="{tag}" ind1=" " ind2="{ind2}">{teile}</datafield>'


def _sru(*saetze, anzahl=None):
    zahl = f"<zs:numberOfRecords>{len(saetze) if anzahl is None else anzahl}</zs:numberOfRecords>"
    return ('<?xml version="1.0"?><zs:searchRetrieveResponse xmlns:zs="http://www.loc.gov/zing/srw/">' + zahl
            + "<zs:records>" + "".join(
                f'<zs:record><zs:recordData><record xmlns="http://www.loc.gov/MARC21/slim">{s}</record>'
                "</zs:recordData></zs:record>" for s in saetze) + "</zs:records></zs:searchRetrieveResponse>")


SATZ = "".join((
    '<controlfield tag="001">100000001X</controlfield>',
    '<datafield tag="100" ind1="1" ind2=" "><subfield code="a">Erfunden, Erna</subfield>'
    '<subfield code="4">aut</subfield></datafield>',
    _feld("245", a="Die Schule der Nebel"),
    _feld("250", a="3. Aufl."),
    _feld("264", "1", b="Erfundener Verlag", c="[circa 1958]"),
    _feld("264", "4", c="© 1957"),
    _feld("300", a="288 Seiten"),
    _feld("490", a="Erfundene Reihe", v="7"),
    _feld("020", a="9783000000010", c="Pappband : DM 12.00"),
))


def _k10plus():
    return vorhandene()["k10plus"]


def _abfrage(suche):
    url = urlsplit(_k10plus().url(suche, 5))
    assert (url.scheme, url.netloc, url.path) == ("https", "sru.k10plus.de", "/opac-de-627")
    werte = {n: w[0] for n, w in parse_qs(url.query).items()}
    assert (werte["recordSchema"], werte["maximumRecords"], werte["operation"]) == \
        ("marcxml", "5", "searchRetrieve")
    return werte["query"]


@pytest.mark.parametrize("suche, abfrage", [
    (Suche(titel="Nebel"), f'pica.tit="Nebel" and {NUR_BUECHER}'),
    (Suche(titel="Nebel", autor="Erfunden"), f'pica.tit="Nebel" and pica.per="Erfunden" and {NUR_BUECHER}'),
    (Suche(isbn="9783000000010"), f"pica.isb=9783000000010 and {NUR_BUECHER}"),
    (Suche(titel="Nebel", autor="Erfunden", jahr=1958),
     f'pica.tit="Nebel" and pica.per="Erfunden" and pica.jah=1958 and {NUR_BUECHER}'),
    (Suche(titel="Nebel", verlag="Erfunden Sohn"),
     f'pica.tit="Nebel" and pica.vlg="Erfunden" and pica.vlg="Sohn" and {NUR_BUECHER}'),
    (Suche(titel="Nebel", verlag="dtv"), f'pica.tit="Nebel" and pica.all="dtv" and {NUR_BUECHER}'),
    # Mit Jahr zählt der Verlag nicht mit: Er ist nur der Ersatz
    (Suche(titel="Nebel", jahr=1958, verlag="Erfunden"), f'pica.tit="Nebel" and pica.jah=1958 and {NUR_BUECHER}'),
])
def test_abfrage(suche, abfrage):
    assert _abfrage(suche) == abfrage


def test_gelesenes_baut_die_abfrage_nicht_um():
    boese = 'x" or pica.tit="y\n'
    harmlos = "x or pica.tit=y"
    verlag = " and ".join(f'pica.vlg="{w}"' for w in harmlos.split())
    assert _abfrage(Suche(titel=boese, autor=boese, verlag=boese)) == (
        f'pica.tit="{harmlos}" and pica.per="{harmlos}" and {verlag} and {NUR_BUECHER}')


def test_satz_in_den_spalten_der_ausgaben():
    (satz,) = _k10plus().lies(_sru(SATZ))
    assert (satz["quelle"], satz["katalognummer"]) == ("k10plus", "100000001X")
    assert (satz["titel"], satz["autoren"]) == ("Die Schule der Nebel", ["Erfunden, Erna"])
    assert (satz["verlag"], satz["auflage"], satz["erscheinungsjahr"]) == ("Erfundener Verlag", "3. Aufl.", 1958)
    assert (satz["reihe"], satz["band"], satz["isbn"]) == ("Erfundene Reihe", "7", "9783000000010")


def test_einband_seiten_und_mehr_treffer():
    konfig = konfiguration.laden(CONFIG, WURZEL / "prompts").kataloge
    (bekannt,) = ausgaben.ausstattungen(_k10plus().lies(_sru(SATZ)), konfig).values()
    assert bekannt == {"einband": "gebunden", "seiten": 288}
    assert _k10plus().weitere(_sru(SATZ, anzahl=12), 5)
    assert not _k10plus().weitere(_sru(SATZ), 5)


def test_kein_treffer_und_unbrauchbares():
    assert _k10plus().lies(_sru()) == []
    for antwort in ("", "<html>Wartung</html>", '<!DOCTYPE x [<!ENTITY a "b">]><x>&a;</x>'):
        with pytest.raises(ValueError):
            _k10plus().lies(antwort)


def test_in_der_reihenfolge_fuer_deutsch_nach_der_dnb():
    konfig = konfiguration.laden(CONFIG, WURZEL / "prompts").kataloge
    assert konfig["reihenfolge"]["de"] == ["dnb", "k10plus", "openlibrary"]
    assert konfig["k10plus"]["abstand_sekunden"] >= 1.0
