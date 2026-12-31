"""Werte gehen als Daten an Spark, nie in den SQL-Text, und pyspark protokolliert sie nicht."""
import pytest

from kolophon_server.tabellen.spark import binde


def test_parameter_werden_zu_einer_wertetabelle():
    text, werte, hoechstens = binde(
        "SELECT * FROM t WHERE nummer > :nach AND nummer <= :bis ORDER BY nummer LIMIT :viele",
        {"nach": 3, "bis": 9, "viele": 2})
    assert text == ("SELECT * FROM t WHERE nummer > (SELECT `nach` FROM {werte}) "
                    "AND nummer <= (SELECT `bis` FROM {werte}) ORDER BY nummer")
    assert werte == {"nach": 3, "bis": 9} and hoechstens == 2


def test_wert_steht_nie_im_text():
    boese = "x' OR '1'='1"
    text, werte, _ = binde("SELECT * FROM t WHERE exemplar = :e", {"e": boese})
    assert boese not in text and werte == {"e": boese}


def test_ohne_parameter_bleibt_der_text():
    assert binde("SELECT * FROM t", None) == ("SELECT * FROM t", {}, None)


@pytest.mark.parametrize("sql, parameter", [
    ("SELECT * FROM t WHERE a = :a", {}),
    ("SELECT * FROM t", {"a": 1}),
    ("SELECT * FROM t LIMIT :n", {"n": "1"}),
])
def test_fehlende_und_unpassende_parameter(sql, parameter):
    with pytest.raises(ValueError):
        binde(sql, parameter)


def test_jede_abfrage_des_servers_laesst_sich_binden():
    from kolophon_server.tabellen import lesen, mit_namen

    class Merke:
        def lies(self, sammlung, sql, parameter=None):
            text, werte, _ = binde(mit_namen(sql, lambda t: t)[0], parameter)
            assert ":" not in text
            return []

    t = Merke()
    for ruf in (lesen.verarbeitet, lesen.verkauf, lesen.isbn_listen, lesen.besondere,
                lesen.kennzahlen):
        ruf(t, "probe-a")
    lesen.verkauf_bilder(t, "probe-a", "e")
    lesen.besondere_zu(t, "probe-a", "e")
    lesen.eintraege(t, "probe-a", "aenderungen", 0, 1, 2)
