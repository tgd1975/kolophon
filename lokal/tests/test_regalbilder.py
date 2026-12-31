import json
import unicodedata
from dataclasses import asdict

import pytest
from PIL import Image, ImageChops, ImageDraw

from kolophon_lokal import buchtexte, regalbilder

WAND, KANTE = regalbilder.HINTERGRUND, regalbilder.BODENKANTE
SPRACHE = {titel: sprache for sprache, liste in buchtexte.BUECHER.items() for titel, _ in liste}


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
            assert r.angeschnitten == (x0 == 0 or x1 == b.bild.width)
        xs = sorted((r.rahmen[0], r.rahmen[2]) for r in b.ruecken)
        assert all(links[1] <= rechts[0] for links, rechts in zip(xs, xs[1:])), "Rücken überdecken sich nicht"


def _exemplare(kasten):
    return {r.exemplar: (b.boden, r) for b in kasten.bilder for r in b.ruecken if not r.rest}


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
    assert unlesbar[0].titel is None and unlesbar[0].autor is None and unlesbar[0].sprache is None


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


def test_rahmen_umschliessen_genau_die_gemalten_ruecken(kasten):
    for b in kasten.bilder:
        pixel = b.bild.load()
        gemalt = {x for x in range(b.bild.width) if pixel[x, KANTE - 3] != WAND}
        gemeldet = {x for r in b.ruecken for x in range(r.rahmen[0], r.rahmen[2])}
        assert gemalt == gemeldet, b.name
        for r in b.ruecken:
            x0, y0, x1, y1 = r.rahmen
            assert y1 == KANTE and pixel[x0, KANTE] != pixel[x0, KANTE - 1]
            for x in (x0, (x0 + x1) // 2, x1 - 1):
                assert pixel[x, y0] != WAND and pixel[x, y0 - 1] == WAND, (b.name, r.exemplar)


def _ganze(kasten):
    for b in kasten.bilder:
        for r in b.ruecken:
            if not r.angeschnitten:
                x0, y0, x1, y1 = r.rahmen
                yield r, b.bild.crop((x0 + 3, y0 + 40, x1 - 3, y1 - 40)).convert("L")


def _schaerfe(grau):
    """Größter Helligkeitssprung zwischen Nachbarpixeln."""
    w, h = grau.size
    return max(
        ImageChops.difference(grau.crop((1, 0, w, h)), grau.crop((0, 0, w - 1, h))).getextrema()[1],
        ImageChops.difference(grau.crop((0, 1, w, h)), grau.crop((0, 0, w, h - 1))).getextrema()[1],
    )


def test_lesbare_ruecken_tragen_scharfe_schrift_der_unlesbare_nicht(kasten):
    gesehen = set()
    for r, grau in _ganze(kasten):
        dunkel, hell = grau.getextrema()
        if r.lesbar:
            assert hell - dunkel > 80 and _schaerfe(grau) > 50, r.titel
        else:
            assert hell - dunkel < 30 and _schaerfe(grau) < 6
        gesehen.add(r.lesbar)
    assert gesehen == {True, False}


def test_auf_dem_ruecken_steht_was_die_wahrheit_sagt(monkeypatch):
    geschrieben = []
    echt = ImageDraw.ImageDraw.text

    def merke(self, stelle, text, *a, **k):
        geschrieben.append(text)
        return echt(self, stelle, text, *a, **k)

    monkeypatch.setattr(ImageDraw.ImageDraw, "text", merke)
    kasten = regalbilder.erzeuge_kasten(startwert=7)
    assert len(geschrieben) == max(_exemplare(kasten))
    for nummer, (_, r) in _exemplare(kasten).items():
        if r.lesbar:
            assert geschrieben[nummer - 1] == f"{r.autor}  ·  {r.titel}"


def test_sprache_passt_zum_titel(kasten):
    for _, r in _exemplare(kasten).values():
        if r.lesbar:
            assert r.sprache == SPRACHE[r.titel]
    assert any(not r.angeschnitten for _, r in _exemplare(kasten).values())


def test_schmale_reste_stehen_gekennzeichnet_in_der_wahrheit():
    reste = []
    for startwert in range(1, 13):
        for b in regalbilder.erzeuge_kasten(startwert).bilder:
            for r in b.ruecken:
                assert r.rest == (r.rahmen[2] - r.rahmen[0] < 20)
                if r.rest:
                    reste.append(r)
    assert reste, "in zwölf Kästen ist mindestens ein Rest unter 20 Pixeln"
    assert all(r.angeschnitten and not r.lesbar and r.titel is None and r.autor is None for r in reste)


def test_wahrheit_json_ist_vollstaendig(kasten, tmp_path):
    kasten.speichere(tmp_path)
    erwartet = {"startwert": 7, "bilder": [
        {"name": b.name, "boden": b.boden, "ruecken": [asdict(r) for r in b.ruecken]} for b in kasten.bilder
    ]}
    assert json.loads((tmp_path / "wahrheit.json").read_text()) == json.loads(json.dumps(erwartet))
