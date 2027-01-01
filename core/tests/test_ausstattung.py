"""Einband, Seitenzahl und Höhe aus den Angaben eines Katalogs. Geraten wird nichts."""
import unicodedata

import pytest

from kolophon_core.ausstattung import einband, hoehe_cm, seiten

WOERTER = {"gebunden": ["gebunden", "geb", "pp", "festeinband", "hardcover", "relié"],
           "broschiert": ["broschiert", "br", "kart", "paperback", "softback", "broché"]}


@pytest.mark.parametrize("stellen, erwartet", [
    (["Festeinband"], "gebunden"),
    (["geb."], "gebunden"),
    (["Pp."], "gebunden"),
    (["BB: Gebunden"], "gebunden"),
    (["br."], "broschiert"),
    (["Paperback / softback"], "broschiert"),
    (["relié"], "gebunden"),
    (["gebunden", "Hardcover"], "gebunden"),
    (["gebunden", "broschiert"], None),
    (["Hardcover, Softcover / Belletristik", "paperback"], None),
    (["Hardcover / Paperback"], None),
    (["Broschur mit Schutzumschlag"], None),  # kein Wort der Liste
    (["Brief", "Appendix", "Gebrauch"], None),  # nur ganze Wörter
    (["", "EUR 9.95"], None),
    ([], None),
])
def test_einband(stellen, erwartet):
    assert einband(stellen, WOERTER) == erwartet


def test_einband_auch_mit_zerlegten_zeichen():
    assert einband([unicodedata.normalize("NFD", "Broché")], WOERTER) == "broschiert"


@pytest.mark.parametrize("angaben, erwartet", [
    (["320 Seiten"], 320),
    (["320 S."], 320),
    (["384 Seiten : Illustrationen, 16 Karten"], 384),
    (["XII, 320 Seiten"], 320),
    (["[320] Seiten"], 320),
    (["319, [1] S."], 319),
    (["[8] Blätter, 250 S."], 250),
    (["1 vol. (320 p.) : ill. ; 21 cm"], 320),
    (["1 Band (320 Seiten)"], 320),
    (["320 pages"], 320),
    (["320 Seiten", "320 S."], 320),
    (["320 Seiten", "336 Seiten"], None),
    (["320, 16 S."], None),
    (["2 Bände (320, 340 Seiten)"], None),
    (["3 Bände"], None),
    (["ca. 300 Seiten"], None),
    (["1 Online-Ressource"], None),
    (["0 Seiten"], None),
    (["Seiten"], None),
    ([""], None),
    ([], None),
])
def test_seiten(angaben, erwartet):
    assert seiten(angaben) == erwartet


@pytest.mark.parametrize("angaben, erwartet", [
    (["21 cm"], 21),
    (["21 cm."], 21),
    (["19 x 12 cm"], 19),
    (["21 cm x 13 cm"], 21),
    (["21 cm x 13 cm, 450 g"], 21),
    (["20,5 cm"], 20.5),
    (["210 mm x 135 mm"], 21),
    (["18 cm + 1 Beiheft (12 cm)"], 18),
    (["21 cm", "21 cm x 13 cm"], 21),
    (["21 cm", "18 cm"], None),
    (["18-21 cm"], None),
    (["21"], None),
    (["8°"], None),
    (["450 g"], None),
    (["0 cm"], None),
    ([], None),
])
def test_hoehe(angaben, erwartet):
    assert hoehe_cm(angaben) == erwartet
