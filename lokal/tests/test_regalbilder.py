import json
import unicodedata

import pytest
from PIL import Image

from kolophon_lokal import regalbilder


@pytest.fixture(scope="module")
def kasten():
    return regalbilder.erzeuge_kasten(startwert=7)


def test_gleicher_startwert_gleiche_bilder(kasten):
    zweiter = regalbilder.erzeuge_kasten(startwert=7)
    assert [b.name for b in zweiter.bilder] == [b.name for b in kasten.bilder]
    for a, b in zip(kasten.bilder, zweiter.bilder):
        assert a.bild.tobytes() == b.bild.tobytes()
        assert a.ruecken == b.ruecken
    anderer = regalbilder.erzeuge_kasten(startwert=8)
    assert anderer.bilder[0].bild.tobytes() != kasten.bilder[0].bild.tobytes()


def test_boeden_und_ueberlappende_bilder(kasten):
    assert {b.boden for b in kasten.bilder} == {1, 2}
    for boden in (1, 2):
        bilder = [b for b in kasten.bilder if b.boden == boden]
        assert len(bilder) >= 2
        for links, rechts in zip(bilder, bilder[1:]):
            gemeinsam = {r.exemplar for r in links.ruecken} & {r.exemplar for r in rechts.ruecken}
            assert len(gemeinsam) >= 2, "Nachbarbilder überlappen"


def test_rahmen_liegen_im_bild(kasten):
    for b in kasten.bilder:
        assert b.ruecken
        for r in b.ruecken:
            x0, y0, x1, y1 = r.rahmen
            assert 0 <= x0 < x1 <= b.bild.width and 0 <= y0 < y1 <= b.bild.height
            assert r.angeschnitten or (x0 > 0 and x1 < b.bild.width)
        xs = sorted((r.rahmen[0], r.rahmen[2]) for r in b.ruecken)
        assert all(links[1] <= rechts[0] for links, rechts in zip(xs, xs[1:])), "Rücken überdecken sich nicht"


def _exemplare(kasten):
    return {r.exemplar: (b.boden, r) for b in kasten.bilder for r in b.ruecken}


def test_genau_zwei_gleiche_buecher_nebeneinander(kasten):
    paare = {}
    for nummer, (boden, r) in _exemplare(kasten).items():
        if r.lesbar:
            paare.setdefault((r.titel, r.autor), []).append(nummer)
    doppelt = [sorted(n) for n in paare.values() if len(n) > 1]
    assert len(doppelt) == 1 and len(doppelt[0]) == 2
    a, b = doppelt[0]
    assert b == a + 1
    zusammen = [bild for bild in kasten.bilder if {a, b} <= {r.exemplar for r in bild.ruecken}]
    assert len(zusammen) >= 2, "das Paar liegt im überlappenden Bereich"
    r = {r.exemplar: r for r in zusammen[0].ruecken}
    assert 0 <= r[b].rahmen[0] - r[a].rahmen[2] <= 4


def test_genau_ein_unlesbarer_ruecken_ohne_titel(kasten):
    unlesbar = [r for _, r in _exemplare(kasten).values() if not r.lesbar]
    assert len(unlesbar) == 1
    assert unlesbar[0].titel is None and unlesbar[0].autor is None


def test_mehrere_sprachen_auch_kyrillisch(kasten):
    ruecken = [r for _, r in _exemplare(kasten).values() if r.lesbar]
    assert {"de", "en", "fr", "ru"} <= {r.sprache for r in ruecken}
    russisch = next(r for r in ruecken if r.sprache == "ru")
    assert any("CYRILLIC" in unicodedata.name(z, "") for z in russisch.titel)


def test_speichern_ohne_metadaten(kasten, tmp_path):
    pfade = kasten.speichere(tmp_path / "kasten")
    assert [p.suffix for p in pfade] == [".jpg"] * len(kasten.bilder)
    for pfad in pfade:
        inhalt = pfad.read_bytes()
        assert b"Exif" not in inhalt and b"ns.adobe.com" not in inhalt and b"ICC_PROFILE" not in inhalt
        with Image.open(pfad) as bild:
            assert not bild.getexif() and set(bild.info) <= {"jfif", "jfif_version", "jfif_unit", "jfif_density"}
    wahrheit = json.loads((tmp_path / "kasten" / "wahrheit.json").read_text())
    assert [b["name"] for b in wahrheit["bilder"]] == [b.name for b in kasten.bilder]


def test_fehlende_schrift_wird_erklaert(monkeypatch, tmp_path):
    monkeypatch.setenv("KOLOPHON_SCHRIFT", str(tmp_path / "keine.ttf"))
    with pytest.raises(regalbilder.SchriftFehlt, match="fonts-dejavu-core"):
        regalbilder.erzeuge_kasten(startwert=1)
