"""Umgestellt oder doppelt, der ganze Weg (contracts/, Regeln 1 bis 14). Die Regeln selbst prüft
`core/tests/test_umstellen.py`."""
import io
import json
import uuid
from datetime import UTC, datetime
from urllib.parse import unquote_plus

import pytest
from PIL import Image, ImageDraw

import nachgestellt
from hilfen import lege_buch_ab, seite, seitenbild
from kolophon_pipeline import ids, regale, sichten, tabellen
from kolophon_pipeline.modell import ModellNichtErreichbar

ERSTER = "2026-11-01T10:00:00Z"
ZWEITER = "2026-11-02T10:00:00Z"
DRITTER = "2026-11-03T10:00:00Z"


def _standort(kasten, boden=None):
    return {"raum": None, "kasten": kasten, "boden": boden}


def _fotos(welt, *, behalten=lambda nummer: True, unlesbar=lambda nummer: False, qualitaet=55,
           versatz=0, verlesen=lambda titel: titel):
    """Die Fotos des Testkastens noch einmal: anders komprimiert, nur mit den Büchern, die
    `behalten` nennt (Nummern aus der Wahrheit), manche unlesbar, die Rahmen um `versatz` daneben.
    """
    variante = []
    for b in welt.kasten:
        bild = Image.open(io.BytesIO(b["inhalt"])).convert("RGB")
        stift = ImageDraw.Draw(bild)
        ruecken = []
        for r in b["ruecken"]:
            if not behalten(r["exemplar"]):
                stift.rectangle(r["rahmen"], fill=(90, 90, 90))
                continue
            links, oben, rechts, unten = r["rahmen"]
            r = r | {"rahmen": [max(0, links + versatz), oben, min(bild.width, rechts + versatz), unten]}
            if unlesbar(r["exemplar"]):
                r = r | {"titel": None, "autor": None}
            elif r["titel"]:
                r = r | {"titel": verlesen(r["titel"])}
            ruecken.append(r)
        inhalt = io.BytesIO()
        bild.save(inhalt, "JPEG", quality=qualitaet)
        variante.append(b | {"inhalt": inhalt.getvalue(), "ruecken": ruecken})
    modell = nachgestellt.Modell(variante, welt.konfig)
    welt.modell.finden |= modell.finden
    welt.modell.ruecken |= modell.ruecken
    return variante


def _aufnahme(welt, kasten, zeit, bilder=None, **angaben):
    return welt.lege_ab(bilder or welt.kasten, standort=_standort(kasten), zeit=zeit, **angaben)


def _regal(welt) -> dict[str, str]:
    """Der erste Durchgang in K01; je lesbarem Titel ein Exemplar."""
    _aufnahme(welt, "K01", ERSTER)
    welt.lauf()
    return {e["gelesen_titel"]: e["exemplar"] for e in welt.zeilen("exemplare") if e["gelesen_titel"]}


def _nummer(welt, titel) -> int:
    return next(r["exemplar"] for b in welt.kasten for r in b["ruecken"] if r["titel"] == titel)


def _einmalig(welt) -> str:
    """Ein Titel, den der Testkasten nur einmal hat."""
    je = {r["exemplar"]: r["titel"] for b in welt.kasten for r in b["ruecken"] if r["titel"]}
    return next(t for t in sorted(je.values()) if list(je.values()).count(t) == 1)


def _doppelt(welt) -> str:
    je = {r["exemplar"]: r["titel"] for b in welt.kasten for r in b["ruecken"] if r["titel"]}
    return next(t for t in sorted(je.values()) if list(je.values()).count(t) == 2)


def _nur(welt, titel, **anders):
    nummer = _nummer(welt, titel)
    return _fotos(welt, behalten=lambda n: n == nummer, **anders)[:1]


def _exemplare(welt) -> dict[str, dict]:
    return {e["exemplar"]: e for e in welt.zeilen("exemplare")}


def _kasten(welt, exemplar) -> str:
    (ort,) = [s for s in welt.zeilen("standorte")
              if s["exemplar"] == exemplar and s["gueltig_bis"] is None]
    return ort["kasten"]


def _verlauf(welt, exemplar) -> list[str]:
    orte = [s for s in welt.zeilen("standorte") if s["exemplar"] == exemplar]
    return [s["kasten"] for s in sorted(orte, key=lambda s: s["gueltig_von"])]


def _mit_titel(welt, titel) -> list[str]:
    return sorted(e["exemplar"] for e in welt.zeilen("exemplare") if e["gelesen_titel"] == titel)


def _rueckmeldungen(welt, art) -> dict[str, dict]:
    je: dict[str, dict] = {}
    for z in sorted(welt.zeilen("rueckmeldungen"), key=lambda z: z["nummer"]):
        if z["art"] == art:
            je[z["kennung"]] = None if z["geloescht"] else json.loads(z["daten"])
    return {k: v for k, v in je.items() if v is not None}


def _vergleiche(welt) -> int:
    return sum(a.aufgabe == "ruecken_vergleichen" for a in welt.modell.aufrufe)


def _verkauf(welt) -> dict[str, dict]:
    return {z["exemplar"]: z for z in welt.zeilen("verkauf")}


def _ereignis(welt, art, daten, zeit=ZWEITER, empfangen=None) -> str:
    kennung = str(uuid.uuid5(uuid.NAMESPACE_OID, f"{art}:{json.dumps(daten)}:{zeit}"))
    welt.ereignis(art, daten, kennung=kennung, zeit=zeit)
    if empfangen:  # Ohne Verbindung getroffen und später angekommen
        datei = welt.ablage.ordner(welt.sammlung) / "ereignisse" / f"{kennung}.json"
        inhalt = json.loads(datei.read_text()) | {"empfangen": empfangen}
        datei.write_text(ids.kanonisch(inhalt))
    return kennung


def _vormerken(welt, zeit=ZWEITER, **ziel):
    return _ereignis(welt, "vorgemerkt", ziel | {"art_des_werts": "persoenlich", "grund": None}, zeit)


def _doch_verkaufen(welt, exemplar, zeit, empfangen=None):
    return _ereignis(welt, "entscheidung_besonders", {
        "exemplar": exemplar, "entscheidung": "doch_verkaufen", "arten": ["persoenlich"],
        "notiz": None}, zeit, empfangen)


def _unveraendert(welt):
    """Ein zweiter Lauf ändert nichts und fragt weder Modell noch Katalog."""
    stand, aufrufe, abrufe = welt.abzug(), len(welt.modell.aufrufe), len(welt.kataloge.abrufe)
    welt.lauf()
    assert welt.abzug() == stand
    assert (len(welt.modell.aufrufe), len(welt.kataloge.abrufe)) == (aufrufe, abrufe)


# --- Umgestellt statt doppelt ---

def test_ein_umgestellter_kasten_ist_nicht_doppelt_und_der_alte_standort_steht_im_verlauf(welt):
    _regal(welt)
    vorher = set(_exemplare(welt))
    _aufnahme(welt, "K02", ZWEITER, _fotos(welt))
    welt.lauf()

    assert set(_exemplare(welt)) == vorher
    einmalig = _mit_titel(welt, _einmalig(welt))
    assert [_verlauf(welt, x) for x in einmalig] == [["K01", "K02"]]
    hinweis = _rueckmeldungen(welt, "buch")[einmalig[0]]["umgestellt"]
    assert (hinweis["von"]["kasten"], hinweis["nach"]["kasten"], hinweis["vergleich"]) == (
        "K01", "K02", "passt")
    assert hinweis["ruecken_bild_vorher"] != hinweis["ruecken_bild_nachher"]
    assert _vergleiche(welt) > 0
    _unveraendert(welt)


@pytest.mark.parametrize("zuerst", ["alt", "neu"])
def test_nach_dem_umstellen_einiger_buecher_ist_keines_doppelt(welt, zuerst):
    """Beide Kästen in einem Durchgang, in beiden Reihenfolgen."""
    _regal(welt)
    vorher = set(_exemplare(welt))
    umgestellt = range(13, 20)
    alt = _fotos(welt, behalten=lambda n: n not in umgestellt)
    neu = _fotos(welt, behalten=lambda n: n in umgestellt, qualitaet=60)[1:]
    aufnahmen = [("K01", alt), ("K02", neu)]
    for minute, (kasten, bilder) in enumerate(aufnahmen if zuerst == "alt" else reversed(aufnahmen)):
        _aufnahme(welt, kasten, f"2026-11-02T10:{5 * minute:02d}:00Z", bilder)
        welt.lauf()

    assert set(_exemplare(welt)) == vorher
    je_kasten = {x: _kasten(welt, x) for x in vorher}
    assert sorted(je_kasten.values()).count("K02") == len(umgestellt)
    _unveraendert(welt)


def test_zwischen_zwei_wohnungen_wird_nichts_zusammengelegt(welt):
    for nummer, (wohnung, kasten) in enumerate((("Nord", "K01"), ("Süd", "K02")), start=1):
        _ereignis(welt, "regal_beschrieben", {
            "regal": f"00000000-0000-4000-8000-00000000000{nummer}", "wohnung": wohnung,
            "zimmer": "Lesezimmer", "name": "Regal", "kaesten": [
                {"kasten": kasten, "buchstabe": "A", "spalte": 1, "ebene": 1, "aufsatz": False,
                 "faecher": [{"boden": "B1"}]}]}, "2026-11-01T09:00:00Z")
    _regal(welt)
    vorher = set(_exemplare(welt))
    _aufnahme(welt, "K02", ZWEITER, _fotos(welt))
    welt.lauf()

    assert len(_exemplare(welt)) == 2 * len(vorher)
    assert {_kasten(welt, x) for x in vorher} == {"K01"}
    assert not _rueckmeldungen(welt, "umstellfrage")
    _unveraendert(welt)


# --- Zwei bleiben zwei ---

def test_zwei_gleiche_im_selben_durchgang_bleiben_zwei(welt):
    titel = _einmalig(welt)
    erstes = _regal(welt)[titel]
    _aufnahme(welt, "K02", "2026-11-01T10:05:00Z", _nur(welt, titel))
    welt.lauf()

    zwei = _mit_titel(welt, titel)
    assert len(zwei) == 2 and erstes in zwei
    assert sorted(_kasten(welt, x) for x in zwei) == ["K01", "K02"]
    _unveraendert(welt)


def test_zeigt_der_alte_platz_das_buch_danach_noch_sind_es_zwei(welt):
    titel = _einmalig(welt)
    erstes = _regal(welt)[titel]
    vorher = set(_exemplare(welt))
    _aufnahme(welt, "K02", ZWEITER, _nur(welt, titel))
    welt.lauf()
    assert set(_exemplare(welt)) == vorher and _kasten(welt, erstes) == "K02"

    _aufnahme(welt, "K01", DRITTER, _fotos(welt, qualitaet=70))
    welt.lauf()
    zwei = _mit_titel(welt, titel)
    assert len(zwei) == 2 and len(_exemplare(welt)) == len(vorher) + 1
    assert _kasten(welt, erstes) == "K01"
    assert sorted(_kasten(welt, x) for x in zwei) == ["K01", "K02"]
    _unveraendert(welt)


def test_kommt_das_aeltere_foto_erst_spaeter_ergibt_ein_neues_foto_wieder_zwei(welt):
    titel = _einmalig(welt)
    # Das Foto von K02 kommt zuerst an, das ältere von K01 später
    _aufnahme(welt, "K02", ZWEITER, _nur(welt, titel))
    welt.lauf()
    (zuerst,) = _mit_titel(welt, titel)
    _aufnahme(welt, "K01", ERSTER)
    welt.lauf()
    assert _mit_titel(welt, titel) == [zuerst] and _kasten(welt, zuerst) == "K02"

    _aufnahme(welt, "K01", DRITTER, _fotos(welt, qualitaet=70))
    welt.lauf()
    zwei = _mit_titel(welt, titel)
    assert sorted(_kasten(welt, x) for x in zwei) == ["K01", "K02"]
    _unveraendert(welt)


def test_ein_auf_der_juengsten_aufnahme_unlesbares_exemplar_ergibt_ebenso_zwei(welt):
    titel = _einmalig(welt)
    erstes = _regal(welt)[titel]
    nummer = _nummer(welt, titel)
    _aufnahme(welt, "K01", "2026-11-01T10:05:00Z",
              _fotos(welt, unlesbar=lambda n: n == nummer, qualitaet=70))
    welt.lauf()
    _aufnahme(welt, "K02", "2026-11-01T10:10:00Z", _nur(welt, titel))
    welt.lauf()

    zwei = _mit_titel(welt, titel)
    assert len(zwei) == 2 and erstes in zwei
    _unveraendert(welt)


# --- Was mitgeht ---

def test_scan_ausgabe_korrekturen_vormerkung_und_status_gehen_mit(welt):
    titel = _einmalig(welt)
    x = _regal(welt)[titel]
    ausgabe = _exemplare(welt)[x]["ausgabe"]
    _ereignis(welt, "isbn_gescannt", {"exemplar": x, "isbn": nachgestellt.isbn_zu(titel)},
              "2026-11-01T12:00:00Z")
    _ereignis(welt, "ausgabe_bestaetigt", {"exemplar": x, "ausgabe": ausgabe}, "2026-11-01T12:01:00Z")
    _ereignis(welt, "angabe_korrigiert", {"exemplar": x, "feld": "verlag", "wert": "Eigener Verlag"},
              "2026-11-01T12:02:00Z")
    _vormerken(welt, "2026-11-01T12:03:00Z", exemplar=x)
    _ereignis(welt, "status_geaendert", {"exemplar": x, "status": "entnommen"}, "2026-11-01T12:04:00Z")
    welt.lauf()
    vorher = _exemplare(welt)[x]
    korrekturen = sorted(map(repr, (z for z in welt.zeilen("korrekturen") if z["exemplar"] == x)))
    assert vorher["status"] == "entnommen" and korrekturen

    _aufnahme(welt, "K02", ZWEITER, _nur(welt, titel))
    welt.lauf()

    assert _mit_titel(welt, titel) == [x] and _kasten(welt, x) == "K02"
    nachher = _exemplare(welt)[x]
    for feld in ("ausgabe", "isbn_gescannt", "bestaetigt", "status"):
        assert nachher[feld] == vorher[feld], feld
    assert sorted(map(repr, (z for z in welt.zeilen("korrekturen") if z["exemplar"] == x))) == korrekturen
    assert _verkauf(welt)[x]["zurueckgehalten"]
    _unveraendert(welt)


def test_doch_zwei_buecher_trennt_und_bleibt_getrennt(welt):
    titel = _einmalig(welt)
    x = _regal(welt)[titel]
    erste_funde = set(_exemplare(welt)[x]["buchruecken"])
    _aufnahme(welt, "K02", ZWEITER, _nur(welt, titel))
    welt.lauf()
    hinweis = _rueckmeldungen(welt, "buch")[x]["umgestellt"]

    _ereignis(welt, "doch_zwei_buecher", {"umstellung": hinweis["umstellung"]},
              "2026-11-02T11:00:00Z")
    welt.lauf()

    neu, = set(_mit_titel(welt, titel)) - {x}
    assert (_kasten(welt, x), _kasten(welt, neu)) == ("K01", "K02")
    # `sichtungen` führt, `exemplare.buchruecken` folgt: Das alte bekommt nichts zurück
    alt, abgegeben = _exemplare(welt)[x], _exemplare(welt)[neu]
    assert set(alt["buchruecken"]) == erste_funde
    assert abgegeben["buchruecken"] and not set(abgegeben["buchruecken"]) & erste_funde
    assert "umgestellt" not in _rueckmeldungen(welt, "buch")[x]
    _unveraendert(welt)
    # Auch ein weiteres Foto legt sie nicht zusammen
    _aufnahme(welt, "K02", DRITTER, _nur(welt, titel, qualitaet=75))
    welt.lauf()
    assert set(_mit_titel(welt, titel)) == {x, neu}
    assert set(_exemplare(welt)[x]["buchruecken"]) == erste_funde


def test_ein_gesperrtes_buch_bleibt_auch_als_zweites_gesperrt_wenn_das_modell_irrt(welt):
    titel = _einmalig(welt)
    x = _regal(welt)[titel]
    _vormerken(welt, "2026-11-01T12:00:00Z", exemplar=x)
    welt.lauf()
    welt.modell.urteil = "verschieden"
    _aufnahme(welt, "K02", ZWEITER, _nur(welt, titel))
    welt.lauf()

    neu, = set(_mit_titel(welt, titel)) - {x}
    for kennung in (x, neu):
        assert _verkauf(welt)[kennung]["zurueckgehalten"], kennung
    _unveraendert(welt)


# --- Der Rückenvergleich ---

def _umstellen_eines_buchs(welt) -> tuple[str, str]:
    """`(Titel, Exemplar)`: in K01 erfasst, dann allein in K02 fotografiert."""
    titel = _einmalig(welt)
    x = _regal(welt)[titel]
    _aufnahme(welt, "K02", ZWEITER, _nur(welt, titel))
    return titel, x


def test_deutlich_verschiedene_ruecken_sind_zwei_buecher(welt):
    welt.modell.urteil = "verschieden"
    titel, x = _umstellen_eines_buchs(welt)
    welt.lauf()
    zwei = _mit_titel(welt, titel)
    assert len(zwei) == 2 and _kasten(welt, x) == "K01"
    assert not any(_verkauf(welt)[n]["zurueckgehalten"] for n in zwei)
    _unveraendert(welt)


@pytest.mark.parametrize("urteil, sicherheit, vergleich", [
    ("gleich", 0.89, "unklar"), ("gleich", 0.9, "passt"),
    ("verschieden", 0.94, "unklar"), ("verschieden", 0.95, None)])
def test_gleich_und_verschieden_haben_je_eine_eigene_schwelle(welt, urteil, sicherheit, vergleich):
    """Ein falsches „verschieden“ legt ein Buch doppelt an: Dafür braucht es mehr. `None`: zwei."""
    welt.modell.urteil, welt.modell.sicherheit = urteil, sicherheit
    titel, x = _umstellen_eines_buchs(welt)
    welt.lauf()
    if vergleich is None:
        assert len(_mit_titel(welt, titel)) == 2
    else:
        assert _mit_titel(welt, titel) == [x] and _kasten(welt, x) == "K02"
        assert _rueckmeldungen(welt, "buch")[x]["umgestellt"]["vergleich"] == vergleich


def test_ohne_antwort_des_modells_bleibt_die_sichtung_offen_bis_aufgegeben(welt):
    echt = welt.modell.frage

    def unerreichbar(anfrage):
        if anfrage.aufgabe == "ruecken_vergleichen":
            raise ModellNichtErreichbar("aus")
        return echt(anfrage)

    titel, x = _umstellen_eines_buchs(welt)
    welt.modell.frage = unerreichbar
    welt.lauf()
    assert _mit_titel(welt, titel) == [x] and _kasten(welt, x) == "K01"

    for _ in range(welt.konfig.ki["versuche_bis_aufgegeben"]):
        welt.uhr.weiter(days=1)
        welt.lauf()
    assert _mit_titel(welt, titel) == [x] and _kasten(welt, x) == "K02"
    assert _rueckmeldungen(welt, "buch")[x]["umgestellt"]["vergleich"] == "unklar"


# --- Scans und Bücher ohne Fach ---

def test_ein_buch_ohne_fach_bekommt_beim_ersten_foto_seinen_platz(welt):
    titel = _einmalig(welt)
    _ereignis(welt, "isbn_gescannt",
              {"isbn": nachgestellt.isbn_zu(titel), "standort": _standort("K09")}, "2026-11-01T09:00:00Z")
    welt.lauf()
    (gescannt,) = _exemplare(welt)
    _aufnahme(welt, "K01", ERSTER)
    welt.lauf()

    assert _mit_titel(welt, titel) == [gescannt]
    (ort,) = [s for s in welt.zeilen("standorte")
              if s["exemplar"] == gescannt and s["gueltig_bis"] is None]
    assert ort["kasten"] == "K01" and ort["boden"]
    _unveraendert(welt)


def test_ein_buch_ohne_fach_bekommt_beim_ersten_scan_am_regal_seinen_platz(welt):
    isbn = nachgestellt.isbn_zu("Nirgends")
    lege_buch_ab(welt, [("rueckseite", seitenbild("Rueckseite"), seite(titel="Ein einzelnes Buch"))],
                 barcode=isbn)
    welt.lauf()
    (buch,) = _exemplare(welt)
    _ereignis(welt, "isbn_gescannt", {"isbn": isbn, "standort": _standort("K01", "B1")})
    welt.lauf()

    assert list(_exemplare(welt)) == [buch]
    (ort,) = [s for s in welt.zeilen("standorte") if s["gueltig_bis"] is None]
    assert (ort["kasten"], ort["boden"]) == ("K01", "B1")
    _unveraendert(welt)


def test_ein_scan_am_regal_stellt_um_und_mit_eigenes_buch_nicht(welt):
    titel = _einmalig(welt)
    x = _regal(welt)[titel]
    vorher = set(_exemplare(welt))
    isbn = nachgestellt.isbn_zu(titel)
    _ereignis(welt, "isbn_gescannt", {"isbn": isbn, "standort": _standort("K09", "B1")})
    welt.lauf()
    assert set(_exemplare(welt)) == vorher and _kasten(welt, x) == "K09"

    _ereignis(welt, "isbn_gescannt",
              {"isbn": isbn, "standort": _standort("K10", "B1"), "eigenes_buch": True}, DRITTER)
    welt.lauf()
    neu, = set(_exemplare(welt)) - vorher
    assert (_kasten(welt, x), _kasten(welt, neu)) == ("K09", "K10")
    _unveraendert(welt)


# --- Noch einmal fotografiert ---

# Wird jeder Titel anders gelesen als beim ersten Mal, findet weder die Lage der Bilder noch die
# Suche ein Buch: Dann zählt nur die Reihe im Fach
ANDERS = pytest.mark.parametrize("verlesen", [lambda t: t, lambda t: t + "e"], ids=["gleich", "anders"])


@ANDERS
def test_derselbe_kasten_noch_einmal_bringt_kein_neues_buch(welt, verlesen):
    """Anders komprimiert, die Hälfte unlesbar, die Rahmen daneben."""
    _regal(welt)
    vorher = set(_exemplare(welt))
    for zeit, versatz in ((ZWEITER, 9), (DRITTER, -9)):
        bilder = _fotos(welt, unlesbar=lambda n: n % 2 == 0, qualitaet=40 + abs(versatz),
                        versatz=versatz, verlesen=verlesen)
        _aufnahme(welt, "K01", zeit, bilder, zeichen=True)
        welt.lauf()
        assert set(_exemplare(welt)) == vorher, zeit
    assert not _vergleiche(welt)
    _unveraendert(welt)


@ANDERS
def test_mit_weniger_ruecken_und_anderen_rahmen_kommt_keines_dazu(welt, verlesen):
    _regal(welt)
    vorher = set(_exemplare(welt))
    bilder = _fotos(welt, behalten=lambda n: n % 3 != 0, unlesbar=lambda n: n % 4 == 1, versatz=21,
                    verlesen=verlesen)
    _aufnahme(welt, "K01", ZWEITER, bilder, zeichen=True)
    welt.lauf()
    assert set(_exemplare(welt)) == vorher and not _vergleiche(welt)
    _unveraendert(welt)


def test_was_vor_der_tabelle_sichtungen_schon_ein_exemplar_hat_wird_uebernommen(welt):
    titel = _einmalig(welt)
    _regal(welt)
    _ereignis(welt, "isbn_gescannt",
              {"isbn": nachgestellt.isbn_zu("Nirgends"), "standort": _standort("K09")})
    welt.lauf()
    vorher = welt.abzug()["tabellen"]
    anzahl = len(welt.zeilen("sichtungen"))
    welt.speicher.daten.pop((welt.sammlung, "sichtungen"))
    vorher.pop("sichtungen")
    aufrufe = len(welt.modell.aufrufe)
    welt.lauf()

    nachher = welt.abzug()["tabellen"]
    nachher.pop("sichtungen")
    assert nachher == vorher
    zeilen = welt.zeilen("sichtungen")
    assert len(zeilen) == anzahl
    assert {(z["entscheidung"], z["zugeordnet_um"]) for z in zeilen} == {("platz", None)}
    assert len(welt.modell.aufrufe) == aufrufe and _mit_titel(welt, titel)
    _unveraendert(welt)


# --- Warten und Fragen ---

def _gestoert(welt, betroffen):
    """Der Katalog antwortet mit einem Fehler auf alles, was `betroffen` nennt."""
    echt = welt.kataloge
    return lambda url: (500, "") if betroffen(unquote_plus(url)) else echt(url)


def _tage(welt) -> int:
    """So viele, bis eine Abfrage aufgegeben ist."""
    regeln = welt.konfig.kataloge
    return regeln["versuche_bis_aufgegeben"] // regeln["versuche_je_tag"] + 1


def test_ein_nur_gescanntes_buch_mit_gestoertem_katalog_haelt_die_fotos_nicht_auf(welt):
    titel = _einmalig(welt)
    isbn = nachgestellt.isbn_zu("Nirgends")
    abruf = _gestoert(welt, lambda url: isbn in url)
    _ereignis(welt, "isbn_gescannt", {"isbn": isbn, "standort": _standort("K09"), "eigenes_buch": True},
              "2026-11-01T09:00:00Z")
    welt.lauf(abruf=abruf)
    _aufnahme(welt, "K01", ERSTER)
    welt.lauf(abruf=abruf)
    # Solange die Abfrage aussteht, wartet das Foto
    assert not _mit_titel(welt, titel)

    for _ in range(_tage(welt)):
        welt.uhr.weiter(days=1)
        welt.lauf(abruf=abruf)
    assert _mit_titel(welt, titel)
    assert len(_exemplare(welt)) == 20


def test_ein_buch_mit_gestoertem_katalog_haelt_einen_scan_nicht_fuer_immer_auf(welt):
    titel = _einmalig(welt)
    abruf = _gestoert(welt, lambda url: titel in url or nachgestellt.isbn_zu(titel) in url)
    _aufnahme(welt, "K01", ERSTER)
    welt.lauf(abruf=abruf)
    anzahl = len(_exemplare(welt))
    isbn = nachgestellt.isbn_zu("Nirgends")
    _ereignis(welt, "isbn_gescannt", {"isbn": isbn, "standort": _standort("K01")})
    welt.lauf(abruf=abruf)
    assert len(_exemplare(welt)) == anzahl  # Er wartet auf das Buch im selben Kasten

    for _ in range(_tage(welt)):
        welt.uhr.weiter(days=1)
        welt.lauf(abruf=abruf)
    assert len(_exemplare(welt)) == anzahl + 1


def test_passen_zwei_wird_gefragt_und_die_antwort_ordnet_zu(welt):
    titel = _einmalig(welt)
    erstes = _regal(welt)[titel]
    _aufnahme(welt, "K02", "2026-11-01T10:05:00Z", _nur(welt, titel))
    welt.lauf()
    zweites, = set(_mit_titel(welt, titel)) - {erstes}
    anzahl = len(_exemplare(welt))

    _aufnahme(welt, "K03", DRITTER, _nur(welt, titel, qualitaet=75))
    welt.lauf()
    (frage, daten), = _rueckmeldungen(welt, "umstellfrage").items()
    assert daten["grund"] == "mehrere_passen" and daten["standort"]["kasten"] == "K03"
    assert {k["exemplar"] for k in daten["kandidaten"]} == {erstes, zweites}
    assert len(_exemplare(welt)) == anzahl
    _unveraendert(welt)

    _ereignis(welt, "umstellung_geklaert", {"frage": frage, "gemeint": zweites},
              "2026-11-03T11:00:00Z")
    welt.lauf()
    assert not _rueckmeldungen(welt, "umstellfrage")
    assert len(_exemplare(welt)) == anzahl
    assert (_kasten(welt, erstes), _kasten(welt, zweites)) == ("K01", "K03")
    _unveraendert(welt)


def test_eine_vormerkung_zur_offenen_frage_haelt_alle_kandidaten_zurueck(welt):
    titel = _einmalig(welt)
    erstes = _regal(welt)[titel]
    _aufnahme(welt, "K02", "2026-11-01T10:05:00Z", _nur(welt, titel))
    welt.lauf()
    zweites, = set(_mit_titel(welt, titel)) - {erstes}

    aufnahme = _aufnahme(welt, "K03", DRITTER, _nur(welt, titel, qualitaet=75))
    bild = str(uuid.uuid5(uuid.NAMESPACE_OID, f"{aufnahme}:0"))
    _vormerken(welt, DRITTER, bild=bild)
    welt.lauf()

    for kennung in (erstes, zweites):
        assert _verkauf(welt)[kennung]["zurueckgehalten"], kennung
        assert bild in _verkauf(welt)[kennung]["bilder"]
    _unveraendert(welt)


# --- Sperre ---

def _neu_vorgemerkt_beim_umstellen(welt) -> str:
    """Ein freigegebenes Buch wird umgestellt, und mit dem neuen Foto kommt eine Vormerkung."""
    titel = _einmalig(welt)
    x = _regal(welt)[titel]
    _vormerken(welt, "2026-11-01T12:00:00Z", exemplar=x)
    _doch_verkaufen(welt, x, "2026-11-01T13:00:00Z")
    welt.lauf()
    assert not _verkauf(welt)[x]["zurueckgehalten"]

    aufnahme = _aufnahme(welt, "K02", ZWEITER, _nur(welt, titel))
    bild = str(uuid.uuid5(uuid.NAMESPACE_OID, f"{aufnahme}:0"))
    _vormerken(welt, ZWEITER, bild=bild)
    # Entschieden, bevor das Foto verarbeitet war
    _doch_verkaufen(welt, x, "2026-11-02T10:30:00Z")
    welt.uhr.jetzt = datetime(2026, 11, 2, 11, 0, tzinfo=UTC)  # dieser Lauf ordnet zu
    welt.lauf()
    assert _kasten(welt, x) == "K02"
    return x


def test_eine_vormerkung_beim_umstellen_sperrt_bis_ein_mensch_danach_entscheidet(welt):
    x = _neu_vorgemerkt_beim_umstellen(welt)
    assert _verkauf(welt)[x]["zurueckgehalten"]
    _unveraendert(welt)

    _doch_verkaufen(welt, x, "2026-11-02T12:00:00Z")
    welt.lauf()
    assert not _verkauf(welt)[x]["zurueckgehalten"]
    _unveraendert(welt)


def test_ohne_verbindung_entschieden_und_spaeter_angekommen_hebt_die_sperre_nicht_auf(welt):
    x = _neu_vorgemerkt_beim_umstellen(welt)
    _doch_verkaufen(welt, x, "2026-11-02T09:00:00Z", empfangen="2026-11-03T09:00:00Z")
    welt.lauf()
    assert _verkauf(welt)[x]["zurueckgehalten"]
    _unveraendert(welt)


# --- Trennen ---

@pytest.mark.parametrize("genannt", [False, True], ids=["gesucht", "mit exemplar"])
@pytest.mark.parametrize("weg", ["doch_zwei_buecher", "foto_alter_platz"])
def test_das_beim_trennen_nach_einem_scan_entstandene_buch_wird_angelegt(welt, weg, genannt):
    titel = _einmalig(welt)
    x = _regal(welt)[titel]
    anzahl = len(_exemplare(welt))
    isbn = nachgestellt.isbn_zu(titel)
    _ereignis(welt, "isbn_gescannt", {"isbn": isbn, "standort": _standort("K09", "B1")}
              | ({"exemplar": x} if genannt else {}))
    welt.lauf()
    assert len(_exemplare(welt)) == anzahl and _kasten(welt, x) == "K09"

    if weg == "doch_zwei_buecher":
        (umstellung,) = [z["umstellung"] for z in welt.zeilen("sichtungen") if z["umstellung"]]
        _ereignis(welt, "doch_zwei_buecher", {"umstellung": umstellung}, "2026-11-02T11:00:00Z")
    else:
        _aufnahme(welt, "K01", DRITTER, _fotos(welt, qualitaet=70))
    welt.lauf()

    (neu,) = {z["exemplar"] for z in welt.zeilen("sichtungen")
              if z["umgestelltes_exemplar"] and z["exemplar"] != z["umgestelltes_exemplar"]}
    assert len(_exemplare(welt)) == anzahl + 1 and neu in _exemplare(welt)
    assert (_kasten(welt, x), _kasten(welt, neu)) == ("K01", "K09")
    assert _exemplare(welt)[neu]["isbn_gescannt"] == isbn
    assert _exemplare(welt)[x]["isbn_gescannt"] is None
    _unveraendert(welt)


def test_die_abgetrennte_haelfte_eines_freigegebenen_buchs_ist_gesperrt(welt):
    titel = _einmalig(welt)
    x = _regal(welt)[titel]
    _vormerken(welt, "2026-11-01T12:00:00Z", exemplar=x)
    _doch_verkaufen(welt, x, "2026-11-01T13:00:00Z")
    _aufnahme(welt, "K02", ZWEITER, _nur(welt, titel))
    welt.lauf()
    (umstellung,) = [z["umstellung"] for z in welt.zeilen("sichtungen") if z["umstellung"]]
    _ereignis(welt, "doch_zwei_buecher", {"umstellung": umstellung}, "2026-11-02T11:00:00Z")
    _doch_verkaufen(welt, x, "2026-11-02T11:30:00Z")
    welt.lauf()

    neu, = set(_mit_titel(welt, titel)) - {x}
    assert _verkauf(welt)[neu]["zurueckgehalten"]
    assert not _verkauf(welt)[x]["zurueckgehalten"]
    _unveraendert(welt)


# --- Die Zuordnungszeit ---

def test_zugeordnet_um_ist_die_startzeit_des_laufs_und_aendert_sich_nie(welt):
    _regal(welt)
    erste = {z["sichtung"]: z["zugeordnet_um"] for z in welt.zeilen("sichtungen")}
    assert set(erste.values()) == {welt.uhr.jetzt}
    welt.uhr.weiter(days=1)
    _aufnahme(welt, "K02", ZWEITER, _fotos(welt))
    welt.lauf()
    alle = {z["sichtung"]: z["zugeordnet_um"] for z in welt.zeilen("sichtungen")}
    assert {s: alle[s] for s in erste} == erste
    assert {alle[s] for s in set(alle) - set(erste)} == {welt.uhr.jetzt}


def test_entschieden_wird_nach_dem_eintreffen_der_vormerkung(welt):
    """Die Vormerkung entstand ohne Verbindung und kommt erst nach dem Zuordnen an."""
    titel = _einmalig(welt)
    x = _regal(welt)[titel]
    aufnahme = _aufnahme(welt, "K02", ZWEITER, _nur(welt, titel))
    welt.uhr.jetzt = datetime(2026, 11, 2, 11, 0, tzinfo=UTC)
    welt.lauf()
    # Nach dem Zuordnen entschieden, aber bevor die Vormerkung da war
    _doch_verkaufen(welt, x, "2026-11-02T12:00:00Z")
    bild = str(uuid.uuid5(uuid.NAMESPACE_OID, f"{aufnahme}:0"))
    _ereignis(welt, "vorgemerkt", {"bild": bild, "art_des_werts": "persoenlich", "grund": None},
              "2026-11-02T10:05:00Z", empfangen="2026-11-02T13:00:00Z")
    welt.uhr.jetzt = datetime(2026, 11, 3, 12, 0, tzinfo=UTC)
    welt.lauf()
    assert _verkauf(welt)[x]["zurueckgehalten"]

    _doch_verkaufen(welt, x, "2026-11-02T14:00:00Z")
    welt.lauf()
    assert not _verkauf(welt)[x]["zurueckgehalten"]
    _unveraendert(welt)


# --- Warten ---

def test_auf_die_wahl_der_ausgabe_wartet_kein_foto(welt):
    """Regel 12: Ein Fund wartet nur auf die Katalogabfrage."""
    titel = _einmalig(welt)
    isbn = nachgestellt.isbn_zu("Nirgends")

    def zwei_ausgaben(url):
        if "openlibrary.org" in url and isbn in unquote_plus(url):
            return 200, json.dumps({"docs": [{"title": "Nirgendsbuch", "author_name": ["A. B."], "editions": {
                "docs": [{"key": f"/books/OL{i}M", "title": "Nirgendsbuch", "publisher": [f"Verlag {i}"],
                          "publish_date": [str(1990 + i)], "isbn": [nummer], "language": ["ger"]}]}}
                for i, nummer in enumerate((isbn, nachgestellt.isbn_zu("Nirgends anders")), 1)]})
        return welt.kataloge(url)

    echt, gefragt = welt.modell.frage, []

    def unerreichbar(anfrage):
        if anfrage.aufgabe == "ausgabe_waehlen" and "Nirgendsbuch" in anfrage.text:
            gefragt.append(1)
            raise ModellNichtErreichbar("aus")
        return echt(anfrage)

    welt.modell.frage = unerreichbar
    _ereignis(welt, "isbn_gescannt", {"isbn": isbn, "standort": _standort("K09"), "eigenes_buch": True},
              "2026-11-01T09:00:00Z")
    welt.lauf(abruf=zwei_ausgaben)
    _aufnahme(welt, "K01", ERSTER)
    welt.lauf(abruf=zwei_ausgaben)
    assert gefragt and _mit_titel(welt, titel)


# --- Aufwand ---

def _gelesen(monkeypatch, tabelle) -> list:
    echt, aufrufe = tabellen.Tabellen.lesen, []

    def lesen(self, name):
        if name == tabelle:
            aufrufe.append(1)
        return echt(self, name)

    monkeypatch.setattr(tabellen.Tabellen, "lesen", lesen)
    return aufrufe


def test_die_ruecken_der_einzelaufnahmen_werden_nicht_je_aufnahme_gesucht(welt, monkeypatch):
    """Jedes Mal alle Seiten durchzugehen, wächst mit dem Quadrat der Bücher."""
    je_anzahl = []
    for nummer in range(3):
        lege_buch_ab(welt, [("ruecken", seitenbild(f"Buch {nummer}"), seite())],
                     zeit=f"2026-11-01T1{nummer}:00:00Z", kasten=f"K1{nummer}")
        welt.lauf()
        _aufnahme(welt, f"K2{nummer}", f"2026-11-02T1{nummer}:00:00Z", _nur(welt, _einmalig(welt)))
        aufrufe = _gelesen(monkeypatch, "buchseiten")
        welt.lauf()
        je_anzahl.append(len(aufrufe))
        monkeypatch.undo()
    assert len(set(je_anzahl)) == 1, je_anzahl


def test_ohne_offenes_wird_keine_aufnahme_neu_ausgerichtet(welt, monkeypatch):
    _regal(welt)
    aufrufe = []
    for modul in (regale, sichten):
        echt = modul.lies_boden
        monkeypatch.setattr(modul, "lies_boden", lambda *a, _echt=echt: aufrufe.append(1) or _echt(*a))
    k = welt.lauf()
    assert len(aufrufe) == len(k.bestand.regale.boeden)


# --- Sperre bei Trennen, Fragen und ohne ISBN ---

def test_nach_doch_zwei_buecher_sind_beide_haelften_eines_vorgemerkten_zurueckgehalten(welt):
    titel = _einmalig(welt)
    x = _regal(welt)[titel]
    _vormerken(welt, "2026-11-01T12:00:00Z", exemplar=x)
    _aufnahme(welt, "K02", ZWEITER, _nur(welt, titel))
    welt.lauf()
    umstellung = _rueckmeldungen(welt, "buch")[x]["umgestellt"]["umstellung"]
    _ereignis(welt, "doch_zwei_buecher", {"umstellung": umstellung}, "2026-11-02T11:00:00Z")
    welt.lauf()

    neu, = set(_mit_titel(welt, titel)) - {x}
    assert _verkauf(welt)[x]["zurueckgehalten"] and _verkauf(welt)[neu]["zurueckgehalten"]


def _frage_neben_gesperrtem(welt) -> tuple[str, str]:
    """`(Frage, gesperrtes Buch)`: Das Gesperrte ist unlesbar und keiner der Kandidaten."""
    titel = _einmalig(welt)
    nummer = _nummer(welt, titel)
    _regal(welt)
    _aufnahme(welt, "K02", "2026-11-01T10:05:00Z", _nur(welt, titel))
    andere = next(r["exemplar"] for r in welt.kasten[0]["ruecken"]
                  if r["exemplar"] != nummer and r["titel"])
    _aufnahme(welt, "K03", "2026-11-01T10:10:00Z", _fotos(
        welt, behalten=lambda n: n == andere, unlesbar=lambda n: True, qualitaet=65)[:1])
    welt.lauf()
    (x,) = [n for n in _exemplare(welt) if _kasten(welt, n) == "K03"]
    _vormerken(welt, "2026-11-01T12:00:00Z", exemplar=x)
    welt.lauf()
    _aufnahme(welt, "K03", DRITTER, _nur(welt, titel, qualitaet=75))
    welt.lauf()
    (frage, _), = _rueckmeldungen(welt, "umstellfrage").items()
    (z,) = [z for z in welt.zeilen("sichtungen") if z["frage"] == frage]
    assert z["gleich_fuer_sperre"] == [x]
    return frage, x


def test_eine_frage_neben_einem_gesperrten_bleibt_im_zweiten_lauf_unveraendert(welt):
    _frage_neben_gesperrtem(welt)
    _unveraendert(welt)


def test_auch_keines_davon_haelt_das_neue_buch_neben_dem_gesperrten_zurueck(welt):
    frage, x = _frage_neben_gesperrtem(welt)
    vorher = set(_exemplare(welt))
    _ereignis(welt, "umstellung_geklaert", {"frage": frage, "gemeint": None}, "2026-11-03T11:00:00Z")
    welt.lauf()

    (neu,) = set(_exemplare(welt)) - vorher
    assert _verkauf(welt)[x]["zurueckgehalten"]
    assert _verkauf(welt)[neu]["zurueckgehalten"]


def _ohne_treffer(welt):
    def abruf(url):
        status, text = welt.kataloge(url)
        return (status, json.dumps({"docs": []})) if '"docs"' in text else (status, text)
    return abruf


@pytest.mark.parametrize("weg", ["ruecken", "trennen"])
def test_ohne_katalogtreffer_haelt_das_paar_aus_sichtungen_das_zweite_zurueck(welt, weg):
    abruf = _ohne_treffer(welt)
    titel = _einmalig(welt)
    _aufnahme(welt, "K01", ERSTER)
    welt.lauf(abruf=abruf)
    (x,) = _mit_titel(welt, titel)
    _vormerken(welt, "2026-11-01T12:00:00Z", exemplar=x)
    welt.lauf(abruf=abruf)
    if weg == "ruecken":
        welt.modell.urteil = "verschieden"
    _aufnahme(welt, "K02", ZWEITER, _nur(welt, titel))
    welt.lauf(abruf=abruf)
    if weg == "trennen":
        umstellung = _rueckmeldungen(welt, "buch")[x]["umgestellt"]["umstellung"]
        _ereignis(welt, "doch_zwei_buecher", {"umstellung": umstellung}, "2026-11-02T11:00:00Z")
        welt.lauf(abruf=abruf)

    neu, = set(_mit_titel(welt, titel)) - {x}
    assert _verkauf(welt)[neu]["zurueckgehalten"]


def test_ein_abgegebenes_buch_anderswo_ist_ein_neues(welt):
    titel = _einmalig(welt)
    x = _regal(welt)[titel]
    _ereignis(welt, "status_geaendert", {"exemplar": x, "status": "abgegeben"}, "2026-11-01T12:00:00Z")
    _aufnahme(welt, "K02", ZWEITER, _nur(welt, titel))
    welt.lauf()
    assert len(_mit_titel(welt, titel)) == 2


# --- Übernahme ---

def test_die_uebernahme_einer_einzelaufnahme_hat_keine_zuordnungszeit(welt):
    lege_buch_ab(welt, [("rueckseite", seitenbild("R"), seite(titel="Ein einzelnes Buch"))])
    welt.lauf()
    vorher = set(_exemplare(welt))
    welt.speicher.daten.pop((welt.sammlung, "sichtungen"))
    welt.lauf()
    assert set(_exemplare(welt)) == vorher
    (z,) = welt.zeilen("sichtungen")
    assert (z["entscheidung"], z["zugeordnet_um"]) == ("platz", None)


def test_die_uebernahme_eines_scans_am_buch_hat_keine_zuordnungszeit(welt):
    titel = _einmalig(welt)
    x = _regal(welt)[titel]
    scan = _ereignis(welt, "isbn_gescannt",
                     {"isbn": nachgestellt.isbn_zu(titel), "standort": _standort("K01")})
    welt.lauf()
    welt.speicher.daten.pop((welt.sammlung, "sichtungen"))
    welt.lauf()
    (z,) = [z for z in welt.zeilen("sichtungen") if z["sichtung"] == scan]
    assert (z["exemplar"], z["entscheidung"], z["zugeordnet_um"]) == (x, "platz", None)


# --- Was die Pipeline an `core` gibt ---

@pytest.mark.parametrize("unlesbar, zwei", [(False, False), (True, True)], ids=["leer", "unlesbar"])
def test_ein_foto_mit_unlesbarem_belegt_nicht_dass_das_buch_weg_war(welt, unlesbar, zwei):
    """Regel 6: Zeigt der alte Platz das Buch wieder, war es nur dann weg, wenn ein Foto das belegt."""
    titel = _einmalig(welt)
    x = _regal(welt)[titel]
    nummer = _nummer(welt, titel)
    andere = next(r["exemplar"] for r in welt.kasten[0]["ruecken"]
                  if r["exemplar"] != nummer and r["titel"])
    _aufnahme(welt, "K02", ZWEITER, _nur(welt, titel))
    welt.lauf()
    _aufnahme(welt, "K01", "2026-11-03T08:00:00Z", _fotos(
        welt, behalten=lambda n: n != nummer, unlesbar=lambda n: unlesbar and n == andere,
        qualitaet=65))
    welt.lauf()
    _aufnahme(welt, "K01", "2026-11-04T10:00:00Z", _fotos(welt, qualitaet=75))
    welt.lauf()

    assert len(_mit_titel(welt, titel)) == (2 if zwei else 1)
    assert _kasten(welt, x) == "K01"


def test_passt_am_platz_nur_der_titel_eines_gesperrten_nicht_ist_das_neue_auch_zurueck(welt):
    titel = _einmalig(welt)
    x = _regal(welt)[titel]
    _vormerken(welt, "2026-11-01T12:00:00Z", exemplar=x)
    welt.lauf()
    vorher = set(_exemplare(welt))
    _aufnahme(welt, "K01", ZWEITER, _fotos(
        welt, qualitaet=65, verlesen=lambda t: "Ganz anderes Werk" if t == titel else t))
    welt.lauf()

    (neu,) = set(_exemplare(welt)) - vorher
    assert _verkauf(welt)[neu]["zurueckgehalten"]


def test_ueber_den_titel_nie_mit_anderer_von_hand_genannter_isbn(welt):
    titel = _einmalig(welt)
    x = _regal(welt)[titel]
    _ereignis(welt, "angabe_korrigiert",
              {"exemplar": x, "feld": "isbn", "wert": nachgestellt.isbn_zu("Andere Ausgabe")},
              "2026-11-01T12:00:00Z")
    welt.lauf()
    vorher = set(_exemplare(welt))
    _ereignis(welt, "isbn_gescannt",
              {"isbn": nachgestellt.isbn_zu(titel), "standort": _standort("K09", "B1")})
    welt.lauf()

    assert len(set(_exemplare(welt)) - vorher) == 1 and _kasten(welt, x) == "K01"


def _regal_beschreiben(welt, nummer, wohnung, kasten):
    regal = f"00000000-0000-4000-8000-00000000000{nummer}"
    _ereignis(welt, "regal_beschrieben", {
        "regal": regal, "wohnung": wohnung, "zimmer": "Lesezimmer", "name": "Regal", "kaesten": [
            {"kasten": kasten, "buchstabe": "A", "spalte": 1, "ebene": 1, "aufsatz": False,
             "faecher": [{"boden": "B1"}]}]}, "2026-11-01T09:00:00Z")
    return regal


def test_ein_entferntes_regal_zaehlt_nicht_mehr_als_zweite_wohnung(welt):
    _regal_beschreiben(welt, 1, "Nord", "K01")
    sued = _regal_beschreiben(welt, 2, "Süd", "K02")
    _ereignis(welt, "regal_entfernt", {"regal": sued}, "2026-11-01T09:30:00Z")
    titel = _einmalig(welt)
    x = _regal(welt)[titel]
    _aufnahme(welt, "K02", ZWEITER, _nur(welt, titel))
    welt.lauf()
    assert _mit_titel(welt, titel) == [x] and _kasten(welt, x) == "K02"


def test_von_mehreren_antworten_gilt_die_erste_wirksame(welt):
    titel = _einmalig(welt)
    erstes = _regal(welt)[titel]
    _aufnahme(welt, "K02", "2026-11-01T10:05:00Z", _nur(welt, titel))
    welt.lauf()
    zweites, = set(_mit_titel(welt, titel)) - {erstes}
    _aufnahme(welt, "K03", DRITTER, _nur(welt, titel, qualitaet=75))
    welt.lauf()
    (frage, _), = _rueckmeldungen(welt, "umstellfrage").items()

    unbekannt = "00000000-0000-4000-8000-0000000000ff"
    for minute, gemeint in enumerate((unbekannt, zweites, erstes)):
        _ereignis(welt, "umstellung_geklaert", {"frage": frage, "gemeint": gemeint},
                  f"2026-11-03T11:0{minute}:00Z")
    welt.lauf()
    assert (_kasten(welt, erstes), _kasten(welt, zweites)) == ("K01", "K03")


def test_ein_scan_am_platz_aendert_den_standort_nicht(welt):
    titel = _einmalig(welt)
    x = _regal(welt)[titel]
    vorher = [s for s in welt.zeilen("standorte") if s["exemplar"] == x]
    _ereignis(welt, "isbn_gescannt", {
        "isbn": nachgestellt.isbn_zu(titel),
        "standort": {"raum": "Keller", "kasten": "K01", "boden": None}})
    welt.lauf()
    assert _exemplare(welt)[x]["isbn_gescannt"] == nachgestellt.isbn_zu(titel)
    assert [s for s in welt.zeilen("standorte") if s["exemplar"] == x] == vorher


def test_ein_scan_mit_exemplar_in_einer_anderen_wohnung_zaehlt_ohne_den_platz_zu_aendern(welt):
    _regal_beschreiben(welt, 1, "Nord", "K01")
    _regal_beschreiben(welt, 2, "Süd", "K02")
    titel = _einmalig(welt)
    x = _regal(welt)[titel]
    isbn = nachgestellt.isbn_zu(titel)
    _ereignis(welt, "isbn_gescannt", {"exemplar": x, "isbn": isbn, "standort": _standort("K02", "B1")})
    welt.lauf()
    assert _exemplare(welt)[x]["isbn_gescannt"] == isbn and _kasten(welt, x) == "K01"
    _unveraendert(welt)


# --- Regel 9 bei Einzelaufnahmen und mehreren Sichtungen ---

def _freigegeben(welt) -> tuple[str, str]:
    """`(Titel, Exemplar)`: im Regal erfasst, vorgemerkt und doch freigegeben."""
    titel = _einmalig(welt)
    x = _regal(welt)[titel]
    _vormerken(welt, "2026-11-01T12:00:00Z", exemplar=x)
    _doch_verkaufen(welt, x, "2026-11-01T13:00:00Z")
    welt.lauf()
    assert not _verkauf(welt)[x]["zurueckgehalten"]
    return titel, x


def test_regel_9_gilt_auch_fuer_eine_einzelaufnahme(welt):
    titel, x = _freigegeben(welt)
    autor = next(r["autor"] for b in welt.kasten for r in b["ruecken"] if r["titel"] == titel)
    aufnahme = lege_buch_ab(welt, [("rueckseite", seitenbild("R"), seite(titel=titel, autoren=[autor]))],
                            zeit=ZWEITER, kasten="K02")
    _vormerken(welt, ZWEITER, bild=str(uuid.uuid5(uuid.NAMESPACE_OID, f"{aufnahme}:0")))
    _doch_verkaufen(welt, x, "2026-11-02T10:30:00Z")  # bevor das Foto verarbeitet war
    welt.uhr.jetzt = datetime(2026, 11, 2, 11, 0, tzinfo=UTC)
    welt.lauf()
    assert _kasten(welt, x) == "K02" and _verkauf(welt)[x]["zurueckgehalten"]


def test_regel_9_gilt_je_vormerkung_und_ihrer_sichtung(welt):
    """Die Entscheidung nach der ersten Zuordnung kannte die zweite Vormerkung nicht."""
    titel, x = _freigegeben(welt)
    for tag, kasten in ((2, "K02"), (3, "K03")):
        aufnahme = _aufnahme(welt, kasten, f"2026-11-0{tag}T10:00:00Z",
                             _nur(welt, titel, qualitaet=55 + 10 * tag))
        _vormerken(welt, f"2026-11-0{tag}T10:00:00Z",
                   bild=str(uuid.uuid5(uuid.NAMESPACE_OID, f"{aufnahme}:0")))
        _doch_verkaufen(welt, x, f"2026-11-0{tag}T10:30:00Z")
        welt.uhr.jetzt = datetime(2026, 11, tag, 11, 0, tzinfo=UTC)
        welt.lauf()
        assert _kasten(welt, x) == kasten and _verkauf(welt)[x]["zurueckgehalten"]

    _doch_verkaufen(welt, x, "2026-11-03T12:00:00Z")
    welt.lauf()
    assert not _verkauf(welt)[x]["zurueckgehalten"]
