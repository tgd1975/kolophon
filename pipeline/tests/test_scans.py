"""ISBN-Scans am Regal: welches Buch gemeint ist (contracts/, „Scan am Regal“)."""
import nachgestellt
from kolophon_pipeline import ids

KASTEN = {"raum": None, "kasten": "K01", "boden": None}


def _exemplare(welt) -> dict:
    return {e["exemplar"]: e for e in welt.zeilen("exemplare")}


def _regal(welt):
    welt.lege_ab()
    welt.lauf()
    return sorted((e for e in welt.zeilen("exemplare") if e["gelesen_titel"]),
                  key=lambda e: e["gelesen_titel"])


def _titel(welt) -> str:
    """Ein Titel, den der Testkasten nur einmal hat."""
    alle = [r["titel"] for b in welt.kasten for r in b["ruecken"] if r["titel"] and not r["rest"]]
    ganz = {(b["boden"], r["exemplar"]): r["titel"] for b in welt.kasten for r in b["ruecken"]
            if not r["rest"]}
    return next(t for t in sorted(alle) if list(ganz.values()).count(t) == 1)


def _scan(welt, titel, *, standort=KASTEN, **angaben) -> str:
    return welt.ereignis("isbn_gescannt", {"isbn": nachgestellt.isbn_zu(titel), "standort": standort},
                         **angaben)


def _gescannt(welt, titel) -> list[dict]:
    isbn = nachgestellt.isbn_zu(titel)
    return [e for e in welt.zeilen("exemplare") if e["isbn_gescannt"] == isbn]


def _zuordnung(welt) -> dict:
    return {z["ereignis"]: z["exemplar"] for z in welt.zeilen("korrekturen")
            if z["feld"] == "isbn_gescannt"}


def test_scan_vor_dem_gelesenen_foto_wartet_auf_das_buch(welt):
    titel = _titel(welt)
    welt.lege_ab()
    welt.lauf(modell=None)
    ereignis = _scan(welt, titel)
    welt.lauf(modell=None)
    assert not welt.zeilen("exemplare") and not _zuordnung(welt)
    welt.lauf()
    (e,) = _gescannt(welt, titel)
    assert e["gelesen_titel"] == titel and e["buchruecken"]
    assert _zuordnung(welt) == {ereignis: e["exemplar"]}


def test_scan_wartet_auch_auf_ein_bild_das_noch_fehlt(welt):
    welt.lege_ab()
    fehlt = welt.ablage.ordner(welt.sammlung) / "bilder" / f"{ids.sha256(welt.kasten[0]['inhalt'])}.jpg"
    fehlt.unlink()
    titel = _titel(welt)
    _scan(welt, titel)
    welt.lauf()
    assert not welt.zeilen("exemplare")
    fehlt.write_bytes(welt.kasten[0]["inhalt"])
    welt.lauf()
    (e,) = _gescannt(welt, titel)
    assert e["buchruecken"]


def test_scan_wartet_solange_der_katalog_nicht_antwortet(welt):
    titel = _titel(welt)
    welt.lege_ab()
    welt.lauf(abruf=None)
    vorher = set(_exemplare(welt))
    _scan(welt, titel)
    welt.lauf(abruf=None)
    assert set(_exemplare(welt)) == vorher and not _zuordnung(welt)
    welt.lauf()
    assert set(_exemplare(welt)) == vorher
    (e,) = _gescannt(welt, titel)
    assert e["gelesen_titel"] == titel


def test_vorher_von_hand_umgestellt(welt):
    ziel = next(e for e in _regal(welt) if e["gelesen_titel"] == _titel(welt))
    welt.ereignis("standort_geaendert", {"exemplar": ziel["exemplar"], "standort": {
        "raum": "Flur", "kasten": "K05", "boden": "B2"}}, zeit="2026-11-02T09:00:00Z")
    _scan(welt, ziel["gelesen_titel"], standort={"raum": None, "kasten": "K05", "boden": "B2"})
    welt.lauf()
    assert [e["exemplar"] for e in _gescannt(welt, ziel["gelesen_titel"])] == [ziel["exemplar"]]
    assert len(_exemplare(welt)) == len({s["exemplar"] for s in welt.zeilen("standorte")})


def test_eine_zuordnung_bleibt_auch_nach_dem_umstellen(welt):
    ziel = next(e for e in _regal(welt) if e["gelesen_titel"] == _titel(welt))
    vorher = set(_exemplare(welt))
    ereignis = _scan(welt, ziel["gelesen_titel"])
    welt.lauf()
    welt.ereignis("standort_geaendert", {"exemplar": ziel["exemplar"], "standort": {
        "raum": None, "kasten": "K07", "boden": None}}, zeit="2026-11-03T09:00:00Z")
    welt.lauf()
    assert set(_exemplare(welt)) == vorher and _zuordnung(welt) == {ereignis: ziel["exemplar"]}


def test_zweites_doppelexemplar_bekommt_den_zweiten_scan(welt):
    exemplare = _regal(welt)
    titel = next(e["gelesen_titel"] for e in exemplare
                 if sum(x["gelesen_titel"] == e["gelesen_titel"] for x in exemplare) == 2)
    vorher = set(_exemplare(welt))
    _scan(welt, titel, zeit="2026-11-02T10:00:00Z")
    _scan(welt, titel, zeit="2026-11-02T10:01:00Z")
    welt.lauf()
    assert set(_exemplare(welt)) == vorher
    assert len({e["exemplar"] for e in _gescannt(welt, titel)}) == 2


def test_scan_ohne_passendes_buch_legt_eines_an_und_es_bleibt(welt):
    _regal(welt)
    vorher = set(_exemplare(welt))
    # Diese ISBN hat kein Buch im Regal
    isbn = nachgestellt.isbn_zu("Nirgends")
    ereignis = welt.ereignis("isbn_gescannt", {
        "isbn": isbn, "standort": {"raum": "Keller", "kasten": "K09", "boden": "B3"}})
    welt.lauf()
    (neu,) = [e for e in welt.zeilen("exemplare") if e["isbn_gescannt"] == isbn]
    assert neu["aufnahme"] is None and neu["exemplar"] not in vorher
    (ort,) = [s for s in welt.zeilen("standorte") if s["exemplar"] == neu["exemplar"]]
    assert (ort["raum"], ort["kasten"], ort["boden"]) == ("Keller", "K09", "B3")
    # Das Foto kommt erst danach: Das gescannte bleibt, die Bücher darauf gelten als umgestellt
    welt.lege_ab(standort={"raum": "Keller", "kasten": "K09", "boden": "B3"},
                 aufnahme="00000000-0000-4000-8000-0000000000aa", zeit="2026-11-03T10:00:00Z")
    welt.lauf()
    assert neu["exemplar"] in _exemplare(welt) and _zuordnung(welt)[ereignis] == neu["exemplar"]
    # Keines ist ein zweites Mal angelegt
    assert set(_exemplare(welt)) == vorher | {neu["exemplar"]}
    stand = welt.abzug()
    welt.lauf()
    assert welt.abzug() == stand
