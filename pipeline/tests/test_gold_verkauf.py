"""Gold Verkauf: Listen, Pakete, besondere Bücher und was davon gesperrt ist."""
import json
import uuid
from dataclasses import replace
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import kolophon_contracts as vertrag
import pytest
from kolophon_core.hinweise import TITEL_FEHLT, VON_HAND
from kolophon_core.sperre import PRUEFUNG_AUSSTEHT

import nachgestellt
from hilfen import CONFIG, WURZEL, Speicher, Welt, lege_buch_ab, seite, seitenbild
from kolophon_pipeline import bestand, ids, konfiguration, lauf
from kolophon_pipeline.modell import ModellNichtErreichbar
from kolophon_pipeline.schritte import gold_verkauf
from kolophon_pipeline.vorbereiten import fuer_modell

GOLD = ("verkauf", "isbn_listen", "pakete", "besondere", "kennzahlen")
HINWEIS = {"art": "persoenlich", "grund": "Zettel im Buch", "beleg": "am Rücken sichtbar",
           "sicherheit": 0.6}


def _antwort(*hinweise, gattung=None, merkmale=()):
    return {"gattung": gattung, "merkmale": list(merkmale), "hinweise": list(hinweise)}


def _regal(welt) -> dict[str, str]:
    """Ein erster Lauf; je lesbarem Titel das Exemplar."""
    welt.lege_ab()
    welt.lauf()
    return _titel(welt)


def _titel(welt) -> dict[str, str]:
    return {e["gelesen_titel"]: e["exemplar"] for e in welt.zeilen("exemplare") if e["gelesen_titel"]}


def _ereignis(welt, art, daten, minute=0):
    # Feste Kennungen, damit sich Welten vergleichen lassen
    kennung = str(uuid.uuid5(uuid.NAMESPACE_OID, f"{art}:{json.dumps(daten)}:{minute}"))
    return welt.ereignis(art, daten, kennung=kennung, zeit=f"2026-11-02T10:{minute:02d}:00Z")


def _scannen(welt, buecher: dict, titel=None, minute=0):
    for t in titel or buecher:
        _ereignis(welt, "isbn_gescannt",
                  {"exemplar": buecher[t], "isbn": nachgestellt.isbn_zu(t)}, minute)


def _verkauf(welt) -> dict[str, dict]:
    return {z["exemplar"]: z for z in welt.zeilen("verkauf")}


def _gelistet(welt) -> set[str]:
    return {z["exemplar"] for z in welt.zeilen("isbn_listen")}


def _verpackt(welt) -> set[str]:
    return {z["exemplar"] for z in welt.zeilen("pakete")}


def _besondere(welt, exemplar) -> list[dict]:
    return sorted((z for z in welt.zeilen("besondere") if z["exemplar"] == exemplar),
                  key=lambda z: (z["quelle"], z["art_des_werts"], z["ausloeser"]))


def _fuer_app(welt, exemplar) -> dict:
    zeilen = [z for z in welt.zeilen("aenderungen") if (z["art"], z["kennung"]) == ("exemplar", exemplar)]
    return json.loads(max(zeilen, key=lambda z: z["nummer"])["daten"])


def _korrigieren(welt, exemplar, feld, wert, minute):
    _ereignis(welt, "angabe_korrigiert", {"exemplar": exemplar, "feld": feld, "wert": wert}, minute)


def _zu_teuer(konfig, aufgabe):
    """Schon der teuerste Fall eines Aufrufs übersteigt das Tageslimit."""
    grenzen = konfig.ki["aufgaben"][aufgabe] | {"eingabe_token_hoechstens": 10**9}
    return replace(konfig, ki=dict(konfig.ki, tageslimit_usd=2.0, aufgaben=konfig.ki["aufgaben"] | {aufgabe: grenzen}))


def _fragen(welt, aufgabe="buch_einordnen"):
    return [a for a in welt.modell.aufrufe if a.aufgabe == aufgabe]


# --- Listen und Pakete ---

def test_ein_gepruefter_scan_steht_in_liste_und_paket(welt):
    buecher = _regal(welt)
    a, b, c = sorted(buecher)[:3]
    _scannen(welt, buecher, [a, b])
    _ereignis(welt, "paket_zugeordnet", {"exemplar": buecher[a], "paket": "P1"}, 1)
    welt.lauf()

    assert _gelistet(welt) == {buecher[a], buecher[b]}
    eintrag = next(z for z in welt.zeilen("isbn_listen") if z["exemplar"] == buecher[a])
    assert (eintrag["liste"], eintrag["weg"], eintrag["isbn"], eintrag["titel"], eintrag["paket"],
            eintrag["kasten"]) == (1, "verkaufen", nachgestellt.isbn_zu(a), a, "P1", "K01")
    zeile = _verkauf(welt)[buecher[a]]
    assert (zeile["status"], zeile["weg"], zeile["zurueckgehalten"], zeile["paket"],
            zeile["isbn_aus_scan"], zeile["gruppe"]) == (
        "verkaufen", "verkaufen", False, "P1", True, "unbekannt")
    assert zeile["bilder"] and zeile["ruecken_sha256"] and zeile["begruendung"] and zeile["hinweis"]
    # ohne Scan folgt der Status dem Weg, in die Liste kommt die ISBN aus dem Katalog nicht
    ohne = _verkauf(welt)[buecher[c]]
    assert (ohne["status"], ohne["isbn"], ohne["isbn_aus_scan"]) == (
        "verkaufen", nachgestellt.isbn_zu(c), False)
    paket, = welt.zeilen("pakete")
    assert (paket["exemplar"], paket["paket"]) == (buecher[a], "P1") and paket["ereignis"]
    assert _fuer_app(welt, buecher[a])["paket"] == "P1"
    assert len(_verkauf(welt)) == len(welt.zeilen("exemplare"))


def test_jedes_buch_wird_einmal_mit_bild_und_angaben_eingeordnet(welt):
    buecher = _regal(welt)
    fragen = _fragen(welt)
    assert len(fragen) == len(welt.zeilen("exemplare"))
    gesehen = [json.loads(f.text).get("titel") for f in fragen]
    assert set(buecher) <= set(gesehen)
    assert all(f.bild for f in fragen)
    assert not {"widmung", "gattung", "merkmale", "isbn"} & set().union(
        *(json.loads(f.text) for f in fragen))


def test_die_gattung_der_einordnung_steht_in_silber_und_bestimmt_die_gruppe(welt):
    welt.lege_ab()
    titel = sorted(r["titel"] for b in welt.kasten for r in b["ruecken"] if r["titel"])[0]
    welt.modell.einordnungen[titel] = _antwort(gattung="sachbuch", merkmale=["beschaedigt"])
    welt.lauf()
    exemplar = _titel(welt)[titel]
    silber = next(e for e in welt.zeilen("exemplare") if e["exemplar"] == exemplar)
    assert (silber["gattung"], silber["merkmale"]) == ("sachbuch", ["beschaedigt"])
    zeile = _verkauf(welt)[exemplar]
    assert (zeile["gruppe"], zeile["weg"], zeile["status"]) == ("sachbuch", "spenden", "spenden")


@pytest.mark.parametrize("sperre", ["hand", "regel", "ki", "katalog_offen", "ki_unbrauchbar"])
def test_gesperrt_oder_ungeprueft_steht_in_keiner_liste_und_keinem_paket(welt, sperre):
    welt.lege_ab()
    titel = sorted({r["titel"] for b in welt.kasten for r in b["ruecken"] if r["titel"]})[0]
    if sperre == "regel":
        welt.modell.einordnungen[titel] = _antwort(merkmale=["erstausgabe_moeglich"])
    elif sperre == "ki":
        welt.modell.einordnungen[titel] = _antwort(HINWEIS)
    elif sperre == "ki_unbrauchbar":
        welt.modell.einordnungen[titel] = {"unsinn": True}
    elif sperre == "katalog_offen":
        welt.kataloge = _Gestoert(welt.kataloge, titel)
    welt.lauf()
    buecher = _titel(welt)
    exemplar = buecher[titel]
    _scannen(welt, buecher)
    for nummer, x in enumerate(sorted(buecher.values())):
        _ereignis(welt, "paket_zugeordnet", {"exemplar": x, "paket": "P1"}, 1 + nummer)
    if sperre == "hand":
        _ereignis(welt, "vorgemerkt", {"exemplar": exemplar, "art_des_werts": "persoenlich",
                                       "grund": "Zettel"}, 59)
    welt.lauf()

    frei = set(buecher.values()) - {exemplar}
    assert _gelistet(welt) == frei and _verpackt(welt) == frei
    zeile = _verkauf(welt)[exemplar]
    assert (zeile["paket"], zeile["weg"]) == (None, None)
    assert _fuer_app(welt, exemplar)["paket"] is None
    if sperre in ("katalog_offen", "ki_unbrauchbar"):
        erwartet = VON_HAND if sperre == "ki_unbrauchbar" else PRUEFUNG_AUSSTEHT
        assert (zeile["hinweis"], zeile["zurueckgehalten"]) == (erwartet, False)
        assert not _besondere(welt, exemplar)
    else:
        assert (zeile["zurueckgehalten"], zeile["status"]) == (True, "zurueckgehalten")
        quelle = {"hand": "hand", "regel": "regel", "ki": "ki"}[sperre]
        grund, = _besondere(welt, exemplar)
        assert (grund["quelle"], grund["entscheidung"], grund["titel"], grund["kasten"]) == (
            quelle, None, titel, "K01")
        assert grund["art_des_werts"] == ("bibliophil" if sperre == "regel" else "persoenlich")
        assert grund["grund"] and (grund["beleg"] or sperre == "hand")


class _Gestoert:
    """Open Library antwortet zu einem Buch nicht."""

    def __init__(self, kataloge, titel):
        self.kataloge, self.titel, self.abrufe = kataloge, titel, kataloge.abrufe

    def __call__(self, url):
        werte = {n: w[0] for n, w in parse_qs(urlsplit(url).query).items()}
        if werte.get("title") == self.titel or werte.get("isbn") == nachgestellt.isbn_zu(self.titel):
            return 500, ""
        return self.kataloge(url)


def test_ohne_einordnung_wegen_tageslimit_steht_nichts_in_listen(welt):
    konfig = welt.konfig
    welt.konfig = _zu_teuer(konfig, "buch_einordnen")
    buecher = _regal(welt)
    _scannen(welt, buecher)
    welt.lauf()
    assert not _gelistet(welt) and not _fragen(welt)
    assert {_verkauf(welt)[x]["hinweis"] for x in buecher.values()} == {PRUEFUNG_AUSSTEHT}

    welt.konfig = konfig
    welt.lauf()
    assert _gelistet(welt) == set(buecher.values())


def test_bloecke_reihenfolge_und_leere_listen(welt):
    assert welt.konfig.verkauf.blockgroesse == 100
    welt.konfig = replace(welt.konfig, verkauf=replace(welt.konfig.verkauf, blockgroesse=2))
    buecher = _regal(welt)
    _scannen(welt, buecher)
    welt.lauf()

    zeilen = sorted(welt.zeilen("isbn_listen"), key=lambda z: (z["liste"], z["platz"]))
    assert [(z["liste"], z["platz"]) for z in zeilen] == [
        (n // 2 + 1, n % 2 + 1) for n in range(len(buecher))]
    lage = [(z["kasten"], z["boden"] or "", z["reihe"] or 0, z["position"] or 0, z["exemplar"])
            for z in zeilen]
    assert lage == sorted(lage) and len(lage) > 3

    for nummer, x in enumerate(sorted(buecher.values())):
        _ereignis(welt, "ankauf_gemeldet", {"exemplar": x, "angenommen": nummer % 2 == 0}, 1 + nummer)
    welt.lauf()
    assert welt.zeilen("isbn_listen") == []
    assert {z["angenommen"] for z in _verkauf(welt).values() if z["exemplar"] in buecher.values()} == {
        True, False}


# --- Besondere Bücher ---

def test_ein_grund_bleibt_auch_wenn_ihn_niemand_mehr_liefert(welt):
    welt.lege_ab()
    titel = sorted({r["titel"] for b in welt.kasten for r in b["ruecken"] if r["titel"]})[0]
    welt.modell.einordnungen[titel] = _antwort(HINWEIS)
    welt.lauf()
    buecher = _titel(welt)
    exemplar = buecher[titel]
    _scannen(welt, buecher, [titel])
    _korrigieren(welt, exemplar, "druckjahr", 1890, 1)  # Regel: alt
    welt.modell.einordnungen.clear()  # die KI findet beim neuen Fragen nichts mehr
    welt.lauf()
    arten = [(g["quelle"], g["art_des_werts"]) for g in _besondere(welt, exemplar)]
    assert arten == [("ki", "persoenlich"), ("regel", "historisch")]

    _korrigieren(welt, exemplar, "druckjahr", 2000, 2)
    welt.lauf()
    assert [(g["quelle"], g["art_des_werts"]) for g in _besondere(welt, exemplar)] == arten
    assert _verkauf(welt)[exemplar]["zurueckgehalten"] and exemplar not in _gelistet(welt)


def test_ein_grund_aus_einer_regel_sperrt_auch_wenn_die_regel_nicht_mehr_greift(welt):
    buecher = _regal(welt)
    titel = sorted(buecher)[0]
    exemplar = buecher[titel]
    _scannen(welt, buecher, [titel])
    _korrigieren(welt, exemplar, "druckjahr", 1890, 1)
    welt.lauf()
    _korrigieren(welt, exemplar, "druckjahr", 2000, 2)
    welt.lauf()
    zeile = _verkauf(welt)[exemplar]
    assert (zeile["zurueckgehalten"], zeile["status"], zeile["weg"]) == (True, "zurueckgehalten", None)
    assert exemplar not in _gelistet(welt)


class _Abbruch(Exception):
    pass


def _titel_nach_dem_abbruch(welt, titel) -> str:
    """Silber steht noch nicht: Das Exemplar kommt aus der Zusammensetzung."""
    b = bestand.zusammensetzen(welt.kontext())
    exemplar, = (n for n, e in b.exemplare.items() if e.gelesen.get("titel") == titel)
    return exemplar


def test_ein_grund_der_ki_bleibt_auch_wenn_der_lauf_danach_abbrach(welt):
    """Die Antwort steht schon in Bronze, `besondere` noch nicht; dann ändern sich die Angaben."""
    welt.lege_ab()
    titel = sorted({r["titel"] for b in welt.kasten for r in b["ruecken"] if r["titel"]})[0]
    welt.modell.einordnungen[titel] = _antwort(HINWEIS, merkmale=["sammlung"])

    def abbrechen(schritt):
        if schritt == "einordnen":
            raise _Abbruch

    with pytest.raises(_Abbruch):
        welt.lauf(abbrechen)
    assert not welt.zeilen("besondere") and _fragen(welt)  # gefragt ist schon
    welt.modell.einordnungen.clear()
    # Die Angaben ändern sich, die neue Antwort findet nichts
    exemplar = _titel_nach_dem_abbruch(welt, titel)
    _korrigieren(welt, exemplar, "verlag", "Ein anderer Verlag", 1)
    welt.lauf()
    exemplar = _titel(welt)[titel]
    assert ("ki", "persoenlich") in [(g["quelle"], g["art_des_werts"])
                                     for g in _besondere(welt, exemplar)]


def test_solange_die_wahl_der_ausgabe_aussteht_ist_nichts_geprueft(welt):
    konfig = welt.konfig
    welt.konfig = _zu_teuer(konfig, "ausgabe_waehlen")
    buecher = _regal(welt)
    assert not _fragen(welt, "ausgabe_waehlen")
    assert {_verkauf(welt)[x]["hinweis"] for x in buecher.values()} == {PRUEFUNG_AUSSTEHT}
    # erst wenn feststeht, was über das Buch bekannt ist, wird es eingeordnet
    assert not {json.loads(f.text).get("titel") for f in _fragen(welt)} & set(buecher)

    welt.konfig = konfig
    welt.lauf()
    assert {_verkauf(welt)[x]["hinweis"] for x in buecher.values()} != {PRUEFUNG_AUSSTEHT}
    assert set(buecher) <= {json.loads(f.text).get("titel") for f in _fragen(welt)}


def test_verkauf_wird_vor_listen_und_paketen_geschrieben(tmp_path, kleiner_kasten):
    """So liest der Server: umgekehrt, `verkauf` zuletzt (contracts/)."""
    welt = Welt(tmp_path / "ablage", kleiner_kasten, speicher=_Reihenfolge())
    buecher = _regal(welt)
    _scannen(welt, buecher)
    _ereignis(welt, "paket_zugeordnet", {"exemplar": sorted(buecher.values())[0], "paket": "P1"}, 1)
    welt.speicher.geschrieben.clear()
    welt.lauf()
    gold = [t for t in welt.speicher.geschrieben if t in (*GOLD, "verarbeitet")]
    erste = {t: gold.index(t) for t in set(gold)}
    assert erste["verkauf"] < erste["isbn_listen"] < erste["verarbeitet"]
    assert erste["verkauf"] < erste["pakete"] < erste["verarbeitet"]
    assert gold[-1] == "verarbeitet"


class _Reihenfolge(Speicher):
    def __init__(self):
        super().__init__()
        self.geschrieben: list[str] = []

    def einfuegen(self, schema, tabelle, zeilen):
        self.geschrieben.append(tabelle)
        super().einfuegen(schema, tabelle, zeilen)

    def aendern(self, schema, tabelle, zeilen):
        self.geschrieben.append(tabelle)
        super().aendern(schema, tabelle, zeilen)


def test_nur_eine_entscheidung_hebt_auf_und_eine_neue_art_sperrt_wieder(welt):
    welt.lege_ab()
    titel = sorted({r["titel"] for b in welt.kasten for r in b["ruecken"] if r["titel"]})[0]
    welt.modell.einordnungen[titel] = _antwort(HINWEIS)
    welt.lauf()
    buecher = _titel(welt)
    exemplar = buecher[titel]
    _scannen(welt, buecher, [titel])
    welt.lauf()
    assert exemplar not in _gelistet(welt)

    _ereignis(welt, "entscheidung_besonders", {
        "exemplar": exemplar, "entscheidung": "doch_verkaufen", "arten": ["persoenlich"],
        "notiz": "nur ein Kassazettel"}, 1)
    welt.lauf()
    grund, = _besondere(welt, exemplar)
    assert (grund["entscheidung"], grund["notiz"]) == ("doch_verkaufen", "nur ein Kassazettel")
    assert grund["entschieden"].minute == 1
    assert exemplar in _gelistet(welt) and not _verkauf(welt)[exemplar]["zurueckgehalten"]

    welt.modell.einordnungen[titel] = _antwort({**HINWEIS, "art": "bibliophil"})
    _korrigieren(welt, exemplar, "verlag", "Ein anderer Verlag", 2)
    welt.lauf()
    je = {g["art_des_werts"]: g["entscheidung"] for g in _besondere(welt, exemplar)}
    assert je == {"persoenlich": "doch_verkaufen", "bibliophil": None}
    assert exemplar not in _gelistet(welt) and _verkauf(welt)[exemplar]["zurueckgehalten"]


def test_behalten_nimmt_das_buch_heraus(welt):
    buecher = _regal(welt)
    titel = sorted(buecher)[0]
    exemplar = buecher[titel]
    _scannen(welt, buecher, [titel])
    _ereignis(welt, "vorgemerkt", {"exemplar": exemplar, "art_des_werts": "geld", "grund": None}, 1)
    _ereignis(welt, "entscheidung_besonders", {"exemplar": exemplar, "entscheidung": "behalten"}, 2)
    welt.lauf()
    zeile = _verkauf(welt)[exemplar]
    assert (zeile["status"], zeile["weg"], zeile["zurueckgehalten"]) == ("entnommen", None, True)
    grund, = _besondere(welt, exemplar)
    assert (grund["entscheidung"], grund["notiz"], grund["grund"], grund["sicherheit"]) == (
        "behalten", None, None, None)
    assert exemplar not in _gelistet(welt)


def test_kein_geldwert_in_besondere(welt):
    welt.lege_ab()
    titel = sorted({r["titel"] for b in welt.kasten for r in b["ruecken"] if r["titel"]})[0]
    welt.modell.einordnungen[titel] = _antwort(
        {**HINWEIS, "grund": "Sammler zahlen 40 Euro", "beleg": "Preis: € 12,50"})
    welt.lauf()
    grund, = _besondere(welt, _titel(welt)[titel])
    assert "40" not in grund["grund"] and "12" not in grund["beleg"]


def test_ein_katalogtreffer_beim_titel_heisst_selten_ein_treffer_zur_isbn_nicht(tmp_path, kleiner_kasten):
    """Mit den Schwellen aus config/: Der nachgestellte Katalog kennt je Titel eine Ausgabe."""
    welt = Welt(tmp_path / "ablage", kleiner_kasten)
    echt = konfiguration.laden(CONFIG, WURZEL / "prompts")
    welt.konfig = replace(welt.konfig, schwellen=echt.schwellen)
    buecher = _regal(welt)
    exemplar = buecher[sorted(buecher)[0]]
    assert ("regel", "selten") in [(g["quelle"], g["art_des_werts"])
                                   for g in _besondere(welt, exemplar)]
    # Freigegeben, sonst hielte die gleiche ISBN auch das zweite Buch (contracts/, „Zweites Exemplar“)
    for e in welt.zeilen("exemplare"):
        if e["gelesen_titel"] == sorted(buecher)[0]:
            _ereignis(welt, "entscheidung_besonders", {
                "exemplar": e["exemplar"], "entscheidung": "doch_verkaufen", "arten": ["selten"],
                "notiz": None})

    buch = {"titel": "Ein Buch", "autoren": ["A. Muster"], "verlag": None, "sprache": "de"}
    lege_buch_ab(welt, [
        ("vorderseite", seitenbild("Ein Buch"), seite(**buch)),
        ("rueckseite", seitenbild("Rueckseite"), seite()),
    ], barcode=nachgestellt.isbn_zu(sorted(buecher)[0]))
    welt.lauf()
    neu, = (e for e in welt.zeilen("exemplare") if e["aufnahme"] and not e["buchruecken"])
    assert neu["katalogtreffer"] is None
    assert not _besondere(welt, neu["exemplar"])
    assert neu["exemplar"] in _gelistet(welt)


def test_die_bibliothek_bekommt_keine_verkaufszeilen(welt):
    welt.lege_ab()
    welt.lauf(zweck="bibliothek")
    buecher = _titel(welt)
    _scannen(welt, buecher)
    _ereignis(welt, "vorgemerkt", {"exemplar": sorted(buecher.values())[0],
                                   "art_des_werts": "persoenlich", "grund": None}, 1)
    welt.lauf(zweck="bibliothek")
    assert [welt.zeilen(t) for t in (*GOLD, "verarbeitet")] == [[]] * 6
    assert not _fragen(welt)
    assert all(_fuer_app(welt, x)["paket"] is None for x in buecher.values())


def test_verarbeitet_nennt_was_gold_beruecksichtigt(welt):
    buecher = _regal(welt)
    exemplar = buecher[sorted(buecher)[0]]
    vorgemerkt = _ereignis(welt, "vorgemerkt", {"exemplar": exemplar, "art_des_werts": "geld",
                                                "grund": None}, 1)
    abgewiesen = _ereignis(welt, "status_geaendert", {"exemplar": exemplar, "status": "spenden"}, 2)
    unbekannt = _ereignis(welt, "ankauf_gemeldet", {
        "exemplar": "00000000-0000-4000-8000-00000000dead", "angenommen": True}, 3)
    welt.lauf()
    verarbeitet = {z["ereignis"] for z in welt.zeilen("verarbeitet")}
    assert {vorgemerkt, abgewiesen} <= verarbeitet and unbekannt not in verarbeitet


def test_der_zweite_lauf_aendert_nichts(welt):
    welt.lege_ab()
    titel = sorted({r["titel"] for b in welt.kasten for r in b["ruecken"] if r["titel"]})[0]
    welt.modell.einordnungen[titel] = _antwort(HINWEIS)
    welt.lauf()
    buecher = _titel(welt)
    _scannen(welt, buecher)
    _ereignis(welt, "paket_zugeordnet", {"exemplar": sorted(buecher.values())[1], "paket": "P1"}, 1)
    welt.lauf()
    davor, aufrufe = welt.abzug(), len(welt.modell.aufrufe)
    welt.uhr.weiter(days=1)
    welt.lauf()
    danach = welt.abzug()
    davor["dateien"].pop("stand.json"), danach["dateien"].pop("stand.json")
    assert danach == davor
    assert len(welt.modell.aufrufe) == aufrufe
    for tabelle in GOLD:
        for zeile in welt.zeilen(tabelle):
            assert vertrag.ist_gueltig(f"tabellen/{tabelle}", _als_json(zeile)), tabelle


def _als_json(zeile: dict) -> dict:
    return {n: w.isoformat().replace("+00:00", "Z") if hasattr(w, "isoformat") else w
            for n, w in zeile.items()}


# --- Abbruch und Lesen mitten im Lauf ---

class Beobachtet(Speicher):
    """Prüft nach jedem Schreiben, was der Server sähe, und bricht auf Wunsch beim `bei`-ten ab."""

    def __init__(self):
        super().__init__()
        self.bei, self.zaehler, self.pruefen = 0, 0, lambda: None

    def _schreiben(self, methode, schema, tabelle, zeilen):
        self.zaehler += 1
        if self.zaehler == self.bei:
            raise RuntimeError(f"Abbruch bei {tabelle}")
        getattr(super(), methode)(schema, tabelle, zeilen)
        self.pruefen()

    def einfuegen(self, schema, tabelle, zeilen):
        self._schreiben("einfuegen", schema, tabelle, zeilen)

    def aendern(self, schema, tabelle, zeilen):
        self._schreiben("aendern", schema, tabelle, zeilen)

    def loeschen(self, schema, tabelle, zeilen):
        self._schreiben("loeschen", schema, tabelle, zeilen)


def _vor_dem_sperren(ordner, kasten):
    """Alles geprüft, gescannt und verpackt; danach kommen fünf Gründe, nichts mehr zu verkaufen.

    Das Buch mit dem offenen Katalog wird erst dann gescannt: Sein Scan bringt die Abfrage.
    """
    welt = Welt(ordner, kasten, speicher=Beobachtet())
    buecher = _regal(welt)
    katalog = sorted(buecher)[4]
    _scannen(welt, buecher, [t for t in buecher if t != katalog])
    for nummer, x in enumerate(sorted(buecher.values())):
        _ereignis(welt, "paket_zugeordnet", {"exemplar": x, "paket": "P1"}, 1 + nummer)
    welt.lauf()
    hand, ki, offen, regel = sorted(buecher)[:4]
    _ereignis(welt, "vorgemerkt", {"exemplar": buecher[hand], "art_des_werts": "persoenlich",
                                   "grund": None}, 50)
    welt.modell.einordnungen[ki] = _antwort(HINWEIS)
    welt.modell.einordnungen[offen] = {"unsinn": True}
    _korrigieren(welt, buecher[ki], "verlag", "Neu", 51)
    _korrigieren(welt, buecher[offen], "verlag", "Neu", 52)
    welt.modell.einordnungen[regel] = _antwort(merkmale=["erstausgabe_moeglich"])
    _korrigieren(welt, buecher[regel], "verlag", "Neu", 53)
    welt.kataloge = _Gestoert(welt.kataloge, katalog)
    _scannen(welt, buecher, [katalog], 54)
    return welt, buecher, [buecher[t] for t in (hand, ki, offen, regel, katalog)]


def _gueltig_fuer_den_server(welt):
    """Wie der Server liest: Listen und Pakete nur mit freier Zeile in `verkauf`.

    Was in `verkauf` oder `besondere` schon gesperrt oder ungeprüft ist, ist nirgends zu sehen.
    """
    verkauf = _verkauf(welt)
    sichtbar = {x for x in _gelistet(welt) | _verpackt(welt)
                if x in verkauf and not verkauf[x]["zurueckgehalten"]}
    gesperrt = {z["exemplar"] for z in welt.zeilen("besondere") if z["entscheidung"] is None}
    assert gesperrt <= {x for x, z in verkauf.items() if z["zurueckgehalten"]}
    gesperrt |= {x for x, z in verkauf.items() if z["zurueckgehalten"]}
    gesperrt |= {x for x, z in verkauf.items() if z["hinweis"] in (PRUEFUNG_AUSSTEHT, VON_HAND, TITEL_FEHLT)}
    assert not gesperrt & sichtbar


def test_abbruch_bei_jedem_schreiben_laesst_kein_gesperrtes_buch_in_einer_liste(tmp_path, kleiner_kasten):
    welt, buecher, betroffen = _vor_dem_sperren(tmp_path / "ganz", kleiner_kasten)
    frei = set(buecher.values()) - set(betroffen)
    assert _verpackt(welt) == set(buecher.values())
    assert _gelistet(welt) == set(buecher.values()) - {betroffen[-1]}
    welt.speicher.zaehler = 0
    welt.speicher.pruefen = lambda: _gueltig_fuer_den_server(welt)
    welt.lauf()
    assert _gelistet(welt) == frei == _verpackt(welt)
    schreibzugriffe, soll = welt.speicher.zaehler, _tabellen(welt)

    for bei in range(1, schreibzugriffe + 1):
        welt, _, _ = _vor_dem_sperren(tmp_path / str(bei), kleiner_kasten)
        welt.speicher.zaehler, welt.speicher.bei = 0, bei
        welt.speicher.pruefen = lambda: _gueltig_fuer_den_server(welt)
        with pytest.raises(RuntimeError):
            welt.lauf()
        _gueltig_fuer_den_server(welt)
        welt.lauf()
        assert _tabellen(welt) == soll, f"Abbruch beim {bei}. Schreiben"


def _tabellen(welt) -> dict:
    """Ohne die Zeiten, die vom Lauf selbst stammen."""
    return {t: sorted(repr(z) for z in welt.zeilen(t)) for t in (*GOLD, "verarbeitet", "exemplare")}


# --- Ohne Bild wird nicht gefragt ---

@pytest.mark.parametrize("schaden", [b"kein Bild", None])
def test_ohne_lesbares_rueckenbild_wird_nicht_gefragt(welt, caplog, schaden):
    """S1: Nur mit dem Text gefragt, gälte das Buch als geprüft, ohne dass jemand den Rücken sah."""
    welt.lege_ab()
    titel = sorted({r["titel"] for b in welt.kasten for r in b["ruecken"] if r["titel"]})[0]
    k = welt.kontext()
    betroffen = []

    def beschaedigen(schritt):
        if schritt != "bestimmen":
            return
        e, = (e for e in k.bestand.exemplare.values() if e.gelesen.get("titel") == titel)
        betroffen.append(e.kennung)
        datei = welt.ablage.ordner(welt.sammlung) / "bilder" / f"{e.ruecken_sha256}.jpg"
        datei.unlink() if schaden is None else datei.write_bytes(schaden)

    with caplog.at_level("INFO", logger="kolophon_pipeline"):
        lauf.lauf(k, beschaedigen)
    exemplar, = betroffen
    assert titel not in {json.loads(f.text).get("titel") for f in _fragen(welt)}
    # Fehlt die Datei, kann sie noch kommen; eine kaputte bleibt kaputt (G3)
    assert _verkauf(welt)[exemplar]["hinweis"] == (PRUEFUNG_AUSSTEHT if schaden is None else VON_HAND)
    meldungen = [r.getMessage() for r in caplog.records if exemplar in r.getMessage()]
    assert meldungen and all(titel not in r.getMessage() for r in caplog.records)
    assert len(_fragen(welt)) == len(welt.zeilen("exemplare")) - 1


def test_ein_dauerhaft_unlesbares_rueckenbild_gibt_ein_mensch_frei(welt):
    """G3"""
    welt.lege_ab()
    titel = sorted({r["titel"] for b in welt.kasten for r in b["ruecken"] if r["titel"]})[0]
    k = welt.kontext()

    def beschaedigen(schritt):
        if schritt == "bestimmen":
            e, = (e for e in k.bestand.exemplare.values() if e.gelesen.get("titel") == titel)
            (welt.ablage.ordner(welt.sammlung) / "bilder" / f"{e.ruecken_sha256}.jpg").write_bytes(b"kein Bild")

    lauf.lauf(k, beschaedigen)
    x = _titel(welt)[titel]
    _scannen(welt, _titel(welt), [titel])
    welt.lauf()
    assert x not in _gelistet(welt) and _verkauf(welt)[x]["hinweis"] == VON_HAND
    _doch(welt, x, 1)
    welt.lauf()
    assert x in _gelistet(welt) and _verkauf(welt)[x]["weg"] == "verkaufen"


@pytest.mark.parametrize("schaden", ["ki_antwort_ungueltig", "bild_unlesbar", "abgelegt"])
def test_ein_endgueltig_gescheitertes_nachfoto_entscheidet_ein_mensch(welt, schaden):
    """G4: Was auf ihm zu sehen war, hat niemand gesehen."""
    buecher = _regal(welt)
    x = buecher[sorted(buecher)[0]]
    _scannen(welt, buecher)
    _ereignis(welt, "paket_zugeordnet", {"exemplar": x, "paket": "P1"}, 1)
    welt.lauf()
    assert x in _gelistet(welt) and x in _verpackt(welt)
    _doch(welt, x, 5)  # vor dem Nachfoto: galt nicht für das, was darauf ist

    bild = b"kein Bild" if schaden == "bild_unlesbar" else seitenbild("Nachfoto")
    antwort = {"ki_antwort_ungueltig": {"unsinn": True}, "bild_unlesbar": None, "abgelegt": seite()}[schaden]
    aufnahme = lege_buch_ab(welt, [("vorderseite", bild, antwort)], exemplar=x, zeit="2026-11-02T10:20:00Z")
    if schaden == "abgelegt":  # Prüfsumme falsch: Die Aufnahme wandert nach abgelegt/
        (welt.ablage.ordner(welt.sammlung) / "bilder" / f"{ids.sha256(bild)}.jpg").write_bytes(b"anders")
    welt.lauf()
    zeile = _verkauf(welt)[x]
    assert x not in _gelistet(welt) and x not in _verpackt(welt)
    assert (zeile["hinweis"], zeile["weg"], zeile["zurueckgehalten"]) == (VON_HAND, None, False)
    assert aufnahme in {z["ereignis"] for z in welt.zeilen("verarbeitet")}  # G5: nicht weiter verstecken

    _doch(welt, x, 40)
    welt.lauf()
    assert x in _gelistet(welt) and x in _verpackt(welt)
    davor = welt.abzug()
    welt.lauf()
    assert welt.abzug() == davor


# --- Grenzen der Frage ---

def test_die_frage_zur_einordnung_bleibt_auch_kyrillisch_unter_der_grenze(welt):
    """S6, B5: Kyrillisch braucht bis zu einem Token je Zeichen; die Grenzen stehen in config/."""
    buecher = _regal(welt)
    titel = sorted(buecher)[0]
    lang = "Щ" * 200
    listen = [f"{n} {lang}"[:200] for n in range(100)]
    for minute, (feld, wert) in enumerate([
            ("autoren", listen), ("uebersetzer", listen), ("illustratoren", listen), ("originaltitel", lang),
            ("reihe", lang), ("verlag", lang), ("auflage", lang)], start=1):
        _korrigieren(welt, buecher[titel], feld, wert, minute)
    welt.lauf()

    grenzen = welt.konfig.ki["aufgaben"]["buch_einordnen"]
    frage, = (f.text for f in _fragen(welt) if json.loads(f.text).get("titel") == titel
              and "Щ" in f.text)
    assert len(frage) <= grenzen["text_zeichen_hoechstens"] <= grenzen["eingabe_token_hoechstens"] // 2
    gefragt = json.loads(frage)
    # Was kurz ist und viel sagt, bleibt
    assert {"titel", "autoren", "erscheinungsjahr", "sprache"} <= gefragt.keys()

    welt.konfig = replace(welt.konfig, ki=dict(welt.konfig.ki, aufgaben=dict(
        welt.konfig.ki["aufgaben"], buch_einordnen=grenzen | {"text_zeichen_hoechstens": 300})))
    davor = len(_fragen(welt))
    welt.lauf()
    assert len(_fragen(welt)) > davor and all(len(f.text) <= 300 for f in _fragen(welt)[davor:])


# --- Noch nicht geprüft ---

@pytest.mark.parametrize("korrigiert", [False, True])
@pytest.mark.parametrize("warum", ["tageslimit", "bild_fehlt"])
def test_mit_unverarbeiteten_nachfotos_steht_ein_buch_in_keiner_liste(welt, warum, korrigiert):
    """GR1: Auf den neuen Fotos kann stehen, was es besonders macht."""
    buecher = _regal(welt)
    titel = sorted(buecher)[0]
    x = buecher[titel]
    _scannen(welt, buecher)
    for nummer, y in enumerate(sorted(buecher.values())):
        _ereignis(welt, "paket_zugeordnet", {"exemplar": y, "paket": "P1"}, 1 + nummer)
    welt.lauf()
    alle = set(buecher.values())
    assert _gelistet(welt) == alle == _verpackt(welt)

    konfig, gefragt = welt.konfig, len(_fragen(welt))
    if warum == "tageslimit":
        welt.konfig = _zu_teuer(konfig, "seite_lesen")
    bild = seitenbild("Nachfoto")
    aufnahme = lege_buch_ab(welt, [("vorderseite", bild, seite(titel=titel))], exemplar=x,
                            zeit="2026-11-02T12:00:00Z")
    datei = welt.ablage.ordner(welt.sammlung) / "bilder" / f"{ids.sha256(bild)}.jpg"
    if warum == "bild_fehlt":
        datei.unlink()
    if korrigiert:  # auch dann wird noch nicht gefragt
        _korrigieren(welt, x, "verlag", "Ein anderer Verlag", 40)
    welt.lauf()
    assert _gelistet(welt) == alle - {x} == _verpackt(welt)
    zeile = _verkauf(welt)[x]
    assert (zeile["hinweis"], zeile["paket"], zeile["weg"], zeile["zurueckgehalten"]) == (
        PRUEFUNG_AUSSTEHT, None, None, False)
    assert _fuer_app(welt, x)["paket"] is None
    assert len(_fragen(welt)) == gefragt  # erst wenn alles gelesen ist
    assert aufnahme not in {z["ereignis"] for z in welt.zeilen("verarbeitet")}  # G5

    welt.konfig = konfig
    datei.write_bytes(bild)
    welt.lauf()
    assert _gelistet(welt) == alle == _verpackt(welt)
    assert aufnahme in {z["ereignis"] for z in welt.zeilen("verarbeitet")}


def _ohne_titel(welt) -> str:
    """Nur ein Barcode, den kein Katalog kennt."""
    lege_buch_ab(welt, [("rueckseite", seitenbild("Rueckseite ohne alles"), seite())],
                 barcode=nachgestellt.isbn_zu("Gibt es nirgends"))
    welt.lauf()
    exemplar, = (e["exemplar"] for e in welt.zeilen("exemplare") if not e["buchruecken"])
    return exemplar


@pytest.mark.parametrize("ausweg", ["titel", "entscheidung"])
def test_ohne_titel_wartet_ein_buch_auf_einen_menschen(welt, ausweg):
    """B1: Listen, Reihen und Alter lassen sich nicht prüfen, und gesucht wurde nie nach Titel."""
    x = _ohne_titel(welt)
    zeile = _verkauf(welt)[x]
    assert (zeile["hinweis"], zeile["zurueckgehalten"], zeile["weg"]) == (TITEL_FEHLT, False, None)
    assert x not in _gelistet(welt) and not _besondere(welt, x)  # auch nicht „selten“
    welt.lauf()
    assert x not in _gelistet(welt)

    if ausweg == "titel":
        _korrigieren(welt, x, "titel", "Von Hand nachgetragen", 1)
    else:
        _ereignis(welt, "entscheidung_besonders",
                  {"exemplar": x, "entscheidung": "doch_verkaufen", "arten": []}, 1)
    welt.lauf()
    assert x in _gelistet(welt) and _verkauf(welt)[x]["hinweis"] != TITEL_FEHLT


def test_solange_die_ki_noch_antwortet_gibt_auch_ein_mensch_nichts_frei(welt):
    """G1: Ohne Titel, aber mit Rücken: Das Modell wird gefragt, nur heute nicht mehr."""
    konfig = welt.konfig
    welt.konfig = _zu_teuer(konfig, "buch_einordnen")
    lege_buch_ab(welt, [("ruecken", seitenbild("Rücken ohne Schrift"), seite()),
                        ("rueckseite", seitenbild("Rueckseite ohne alles"), seite())],
                 barcode=nachgestellt.isbn_zu("Gibt es nirgends"))
    welt.lauf()
    x, = (e["exemplar"] for e in welt.zeilen("exemplare") if not e["buchruecken"])
    _doch(welt, x, 1)
    welt.lauf()
    # Kein Hindernis, solange die Antwort aussteht: Die App böte sonst die Freigabe an
    assert x not in _gelistet(welt) and _verkauf(welt)[x]["hinweis"] == PRUEFUNG_AUSSTEHT

    welt.konfig = konfig  # Die Antwort ist da: Jetzt entscheidet der Mensch
    welt.lauf()
    assert x in _gelistet(welt)


def test_nach_ungueltigen_antworten_entscheidet_ein_mensch(welt):
    welt.lege_ab()
    titel = sorted({r["titel"] for b in welt.kasten for r in b["ruecken"] if r["titel"]})[0]
    welt.modell.einordnungen[titel] = {"unsinn": True}
    welt.lauf()
    x = _titel(welt)[titel]
    _scannen(welt, _titel(welt), [titel])
    welt.lauf()
    assert _verkauf(welt)[x]["hinweis"] == VON_HAND and x not in _gelistet(welt)

    _ereignis(welt, "entscheidung_besonders",
              {"exemplar": x, "entscheidung": "doch_verkaufen", "arten": []}, 1)
    welt.lauf()
    assert x in _gelistet(welt) and _verkauf(welt)[x]["weg"] == "verkaufen"


def _doch(welt, exemplar, minute, *arten):
    _ereignis(welt, "entscheidung_besonders",
              {"exemplar": exemplar, "entscheidung": "doch_verkaufen", "arten": list(arten)}, minute)


def test_eine_alte_entscheidung_ersetzt_keine_neue_pruefung(welt):
    """G1: KI-Grund entschieden, dann eine Korrektur, und die neue Einordnung ist unbrauchbar."""
    welt.lege_ab()
    titel = sorted({r["titel"] for b in welt.kasten for r in b["ruecken"] if r["titel"]})[0]
    welt.modell.einordnungen[titel] = _antwort(HINWEIS)
    welt.lauf()
    x = _titel(welt)[titel]
    _scannen(welt, _titel(welt), [titel])
    _doch(welt, x, 1, "persoenlich")
    welt.lauf()
    assert x in _gelistet(welt)

    welt.modell.einordnungen[titel] = {"unsinn": True}
    _korrigieren(welt, x, "verlag", "Ein anderer Verlag", 5)
    welt.lauf()
    zeile = _verkauf(welt)[x]
    assert x not in _gelistet(welt) and (zeile["hinweis"], zeile["weg"]) == (VON_HAND, None)

    _doch(welt, x, 9, "persoenlich")
    welt.lauf()
    assert x in _gelistet(welt)

    # Auch ein neues Foto ist eine Änderung, selbst wenn die Frage dieselbe bleibt
    lege_buch_ab(welt, [("vorderseite", seitenbild("Nachfoto"), seite(titel=titel))], exemplar=x,
                 zeit="2026-11-02T10:30:00Z")
    welt.lauf()
    assert x not in _gelistet(welt) and _verkauf(welt)[x]["hinweis"] == VON_HAND
    _doch(welt, x, 40, "persoenlich")
    welt.lauf()
    assert x in _gelistet(welt)


def test_warum_ein_buch_nicht_eingeordnet_wurde_steht_im_protokoll(welt, caplog):
    """P6: nur Kennung und Code."""
    welt.konfig = _zu_teuer(welt.konfig, "buch_einordnen")
    with caplog.at_level("INFO", logger="kolophon_pipeline"):
        buecher = _regal(welt)
    meldungen = [r.getMessage() for r in caplog.records if "eingeordnet" in r.getMessage()]
    assert all(any(x in m and "kostenlimit" in m for m in meldungen) for x in buecher.values())
    assert not any(titel in m for titel in buecher for m in meldungen)


def test_ein_grund_behaelt_seinen_zeitpunkt(welt):
    welt.lege_ab()
    titel = sorted({r["titel"] for b in welt.kasten for r in b["ruecken"] if r["titel"]})[0]
    welt.modell.einordnungen[titel] = _antwort(merkmale=["erstausgabe_moeglich"])
    welt.lauf()
    exemplar = _titel(welt)[titel]
    davor, = _besondere(welt, exemplar)
    _korrigieren(welt, exemplar, "verlag", "Ein anderer Verlag", 5)
    welt.lauf()
    danach, = _besondere(welt, exemplar)
    assert danach["zeitpunkt"] == davor["zeitpunkt"]


# --- Katalog, Reihenfolge, Ausfälle ---

def test_offener_katalog_nach_fertiger_einordnung_nimmt_das_buch_heraus(welt):
    """T1: Ein Scan bringt eine neue Abfrage; bis sie beantwortet ist, ist nichts geprüft."""
    ruecken = next(r for b in welt.kasten for r in b["ruecken"] if r["titel"])
    titel = ruecken["titel"]
    lege_buch_ab(welt, [("impressum", seitenbild("Impressum"), seite(
        titel=titel, autoren=[ruecken["autor"]], verlag="Erfundener Verlag",
        sprache=ruecken["sprache"], erscheinungsjahr=1998))])
    welt.lauf()
    exemplar, = (e["exemplar"] for e in welt.zeilen("exemplare"))
    assert _verkauf(welt)[exemplar]["hinweis"] != PRUEFUNG_AUSSTEHT and not _besondere(welt, exemplar)
    gefragt = len(_fragen(welt))

    welt.kataloge = _Gestoert(welt.kataloge, titel)
    _scannen(welt, {titel: exemplar})
    welt.lauf()
    zeile = _verkauf(welt)[exemplar]
    assert exemplar not in _gelistet(welt)
    assert (zeile["hinweis"], zeile["zurueckgehalten"]) == (PRUEFUNG_AUSSTEHT, False)
    assert len(_fragen(welt)) == gefragt


def test_die_listen_folgen_dem_standort(welt):
    """T3: Kasten, Boden (ohne zuerst), Reihe, Platz."""
    buecher = _regal(welt)
    orte = [("K02", None, 2, 1), ("K02", "B1", 1, 9), ("K02", "B1", 2, 1), ("K02", "B2", 1, 1),
            ("K03", None, None, None)]
    titel = sorted(buecher)[:len(orte)]
    _scannen(welt, buecher, titel)
    # In anderer Folge umgeräumt, als die Liste sie nennen muss
    for minute, i in enumerate((3, 0, 4, 2, 1), start=1):
        kasten, boden, reihe, position = orte[i]
        _ereignis(welt, "standort_geaendert", {"exemplar": buecher[titel[i]], "standort": {
            "kasten": kasten, "boden": boden, "reihe": reihe, "position": position}}, minute)
    welt.lauf()
    zeilen = sorted(welt.zeilen("isbn_listen"), key=lambda z: (z["liste"], z["platz"]))
    assert [(z["exemplar"], z["kasten"], z["boden"], z["reihe"], z["position"]) for z in zeilen] == [
        (buecher[t], *ort) for t, ort in zip(titel, orte)]


def test_fruehere_merkmale_bleiben_wenn_die_neue_antwort_sie_nicht_nennt(welt):
    welt.lege_ab()
    titel = sorted({r["titel"] for b in welt.kasten for r in b["ruecken"] if r["titel"]})[0]
    welt.modell.einordnungen[titel] = _antwort(merkmale=["sammlung", "buchclub"])
    welt.lauf()
    exemplar = _titel(welt)[titel]
    welt.modell.einordnungen.clear()
    _korrigieren(welt, exemplar, "verlag", "Ein anderer Verlag", 1)
    welt.lauf()
    silber, = (e for e in welt.zeilen("exemplare") if e["exemplar"] == exemplar)
    assert silber["merkmale"] == ["sammlung"]


def _neuer_prompt(welt):
    prompts = dict(welt.konfig.prompts)
    prompts["buch_einordnen"] = replace(prompts["buch_einordnen"], version="neu")
    welt.konfig = replace(welt.konfig, prompts=prompts)


class _Aus:
    """Das Modell ist nur für die Einordnung nicht erreichbar, auf Wunsch erst ab dem n-ten Mal."""

    def __init__(self, modell, erst_ab=1):
        self.modell, self.erst_ab, self.einordnungen = modell, erst_ab, []

    def frage(self, anfrage):
        if anfrage.aufgabe == "buch_einordnen":
            self.einordnungen.append(anfrage.text)
            if len(self.einordnungen) >= self.erst_ab:
                raise ModellNichtErreichbar("aus", abgerechnet=False)
        return self.modell.frage(anfrage)


def test_neu_lesen_fragt_neu_und_was_ohne_antwort_blieb_zuletzt(welt):
    buecher = _regal(welt)
    erste = len(_fragen(welt))
    welt.lauf(neu=True)
    assert len(_fragen(welt)) == erste  # nichts Neues: kein Geld
    _neuer_prompt(welt)
    welt.lauf()
    assert len(_fragen(welt)) == erste  # ein neuer Prompt kostet erst mit --neu-lesen

    aus = _Aus(welt.modell)
    welt.lauf(neu=True, modell=aus)
    ohne_antwort, = aus.einordnungen
    davor = len(_fragen(welt))
    welt.lauf(neu=True)
    neu = [f.text for f in _fragen(welt)[davor:]]
    assert len(neu) == erste and neu[-1] == ohne_antwort and buecher


def test_ausfall_nur_beim_einordnen_listet_nichts(welt):
    aus = _Aus(welt.modell)
    welt.lege_ab()
    welt.lauf(modell=aus)
    buecher = _titel(welt)
    _scannen(welt, buecher)
    welt.lauf(modell=aus)
    assert buecher and not _gelistet(welt)
    assert {_verkauf(welt)[x]["hinweis"] for x in buecher.values()} == {PRUEFUNG_AUSSTEHT}
    welt.lauf()
    assert _gelistet(welt) == set(buecher.values())


def test_offene_und_fehlerhafte_ereignisse_gelten_nicht_als_verarbeitet():
    def x(kennung):
        return SimpleNamespace(kennung=kennung)

    b = SimpleNamespace(
        ereignisse=[x("gut"), x("offen"), x("fehlerhaft"), x("halb"), x("ohne-ziel")],
        offene=[x("offen")], abgelehnt=frozenset({"fehlerhaft"}), exemplare={"e1": None},
        ziele={"gut": {"e1"}, "fehlerhaft": {"e1"}, "halb": {"e1", "e2"}})
    assert gold_verkauf._beruecksichtigt(b) == {"gut", "ohne-ziel"}


# --- Was eine Freigabe aufhebt ---

def _freigegeben_ohne_brauchbare_antwort(welt) -> tuple[str, str]:
    """Ein Buch, zu dem nie eine brauchbare Einordnung kommt, von Hand freigegeben."""
    welt.lege_ab()
    titel = sorted({r["titel"] for b in welt.kasten for r in b["ruecken"] if r["titel"]})[0]
    welt.modell.einordnungen[titel] = {"unsinn": True}
    welt.lauf()
    x = _titel(welt)[titel]
    _doch(welt, x, 1)
    welt.lauf()
    assert _verkauf(welt)[x]["hinweis"] != VON_HAND
    return x, titel


def test_der_erste_scan_nach_der_freigabe_bringt_das_buch_in_die_liste(welt):
    """N5"""
    x, titel = _freigegeben_ohne_brauchbare_antwort(welt)
    _scannen(welt, _titel(welt), [titel], minute=2)
    welt.lauf()
    assert x in _gelistet(welt)
    _ereignis(welt, "isbn_gescannt", {"exemplar": x, "isbn": nachgestellt.isbn_zu("Gibt es nirgends")}, 3)
    welt.lauf()
    assert x not in _gelistet(welt) and _verkauf(welt)[x]["hinweis"] == VON_HAND


def test_die_erste_bestaetigte_ausgabe_hebt_die_freigabe_nicht_auf(welt):
    """N5"""
    x, titel = _freigegeben_ohne_brauchbare_antwort(welt)
    _scannen(welt, _titel(welt), [titel], minute=2)
    welt.lauf()
    zweiter = sorted(t for t in _titel(welt) if t != titel)[0]
    welt.modell.einordnungen[zweiter] = {"unsinn": True}
    je = {z["titel"]: z["ausgabe"] for z in welt.zeilen("ausgaben")}
    for minute, ausgabe in ((3, je[titel]), (4, je[titel])):
        _ereignis(welt, "ausgabe_bestaetigt", {"exemplar": x, "ausgabe": ausgabe}, minute)
        welt.lauf()
        assert x in _gelistet(welt), minute
    _ereignis(welt, "ausgabe_bestaetigt", {"exemplar": x, "ausgabe": je[zweiter]}, 5)
    welt.lauf()
    assert x not in _gelistet(welt) and _verkauf(welt)[x]["hinweis"] == VON_HAND


# --- Fotos zu einem Buch ---

def _verarbeitet(welt) -> set[str]:
    return {z["ereignis"] for z in welt.zeilen("verarbeitet")}


def _regal_mit_scans(welt) -> str:
    buecher = _regal(welt)
    _scannen(welt, buecher)
    welt.lauf()
    return buecher[sorted(buecher)[0]]


def _zwei_bilder(welt, x, *antworten):
    return lege_buch_ab(welt, [("vorderseite", seitenbild("Vorne"), antworten[0]),
                               ("impressum", seitenbild("Hinten"), antworten[1])],
                        exemplar=x, zeit="2026-11-02T10:20:00Z")


def _bilddatei(welt, bild: bytes):
    return welt.ablage.ordner(welt.sammlung) / "bilder" / f"{ids.sha256(bild)}.jpg"


def test_ein_gescheitertes_von_zwei_bildern_genuegt(welt):
    x = _regal_mit_scans(welt)
    aufnahme = _zwei_bilder(welt, x, seite(), {"unsinn": True})
    welt.lauf()
    assert x not in _gelistet(welt) and _verkauf(welt)[x]["hinweis"] == VON_HAND
    assert aufnahme in _verarbeitet(welt)


class _EinBildFehlt:
    """Das Modell ist nur für dieses Bild nicht erreichbar."""

    def __init__(self, modell, sha256):
        self.modell, self.sha256 = modell, sha256

    def __getattr__(self, name):
        return getattr(self.modell, name)

    def frage(self, anfrage):
        if anfrage.aufgabe == "seite_lesen" and ids.sha256(anfrage.bild) == self.sha256:
            raise ModellNichtErreichbar("aus", abgerechnet=False)
        return self.modell.frage(anfrage)


@pytest.mark.parametrize("fehlt", ["Vorne", "Hinten"])
def test_ein_halb_gelesenes_nachfoto_ist_nicht_verarbeitet(welt, fehlt):
    x = _regal_mit_scans(welt)
    aufnahme = _zwei_bilder(welt, x, seite(), seite())
    echt = welt.modell
    welt.modell = _EinBildFehlt(echt, ids.sha256(fuer_modell(seitenbild(fehlt), welt.konfig)))
    welt.lauf()
    assert x not in _gelistet(welt) and _verkauf(welt)[x]["hinweis"] == PRUEFUNG_AUSSTEHT
    assert aufnahme not in _verarbeitet(welt)
    welt.modell = echt
    welt.lauf()
    assert x in _gelistet(welt) and aufnahme in _verarbeitet(welt)


def test_ein_abgelegtes_nachfoto_das_noch_einmal_kommt_wird_gelesen(welt):
    x = _regal_mit_scans(welt)
    bild = seitenbild("Nachfoto")

    def hochladen():
        return lege_buch_ab(welt, [("vorderseite", bild, seite())], exemplar=x, zeit="2026-11-02T10:20:00Z")

    hochladen()
    _bilddatei(welt, bild).write_bytes(b"anders")
    welt.lauf()
    assert x not in _gelistet(welt)
    _bilddatei(welt, bild).unlink()
    hochladen()
    welt.lauf()
    assert x in _gelistet(welt)


def test_ein_abgelegtes_nachfoto_zu_einem_unbekannten_buch_bleibt_offen(welt):
    _regal_mit_scans(welt)
    bild = seitenbild("Nachfoto")
    aufnahme = lege_buch_ab(welt, [("vorderseite", bild, seite())], exemplar=str(uuid.uuid4()),
                            zeit="2026-11-02T10:20:00Z")
    _bilddatei(welt, bild).write_bytes(b"anders")
    welt.lauf()
    assert aufnahme not in _verarbeitet(welt)


def _nur_gescannt(welt) -> str:
    """Ein Buch, das es nur durch einen Scan am Regal gibt."""
    titel = sorted({r["titel"] for b in welt.kasten for r in b["ruecken"] if r["titel"]})[0]
    _ereignis(welt, "isbn_gescannt", {"isbn": nachgestellt.isbn_zu(titel),
                                      "standort": {"raum": None, "kasten": "K01", "boden": None}})
    welt.lauf()
    exemplar, = (e["exemplar"] for e in welt.zeilen("exemplare"))
    return exemplar


@pytest.mark.parametrize("abgelegt", [False, True], ids=["gelesen", "abgelegt"])
def test_ein_nachfoto_zu_einem_nur_gescannten_buch_wird_verarbeitet(welt, abgelegt):
    """A-B1: Sonst blendet der Server das Buch für immer aus."""
    x = _nur_gescannt(welt)
    bild = seitenbild("Nachfoto")
    aufnahme = lege_buch_ab(welt, [("vorderseite", bild, seite())], exemplar=x, zeit="2026-11-02T10:20:00Z")
    if abgelegt:
        _bilddatei(welt, bild).write_bytes(b"anders")
    welt.lauf()
    assert aufnahme in _verarbeitet(welt)
    assert [e["exemplar"] for e in welt.zeilen("exemplare")] == [x]
    hinweis = _verkauf(welt)[x]["hinweis"]
    assert hinweis == VON_HAND if abgelegt else hinweis not in (VON_HAND, PRUEFUNG_AUSSTEHT)
    davor = welt.abzug()
    welt.lauf()
    assert welt.abzug() == davor


def test_eine_gescheiterte_seite_der_ersten_einzelaufnahme_entscheidet_ein_mensch(welt):
    """N1: Was auf ihr zu sehen war, hat niemand gesehen."""
    titel = sorted({r["titel"] for b in welt.kasten for r in b["ruecken"] if r["titel"]})[0]
    aufnahme = lege_buch_ab(welt, [("vorderseite", seitenbild("Vorne"), seite(titel=titel)),
                                   ("rueckseite", seitenbild("Hinten"), {"unsinn": True})],
                            barcode=nachgestellt.isbn_zu(titel))
    welt.lauf()
    x, = (e["exemplar"] for e in welt.zeilen("exemplare"))
    assert x not in _gelistet(welt) and _verkauf(welt)[x]["hinweis"] == VON_HAND
    assert aufnahme not in _verarbeitet(welt)  # dort stehen nur Nachfotos
    _doch(welt, x, 1)
    welt.lauf()
    assert x in _gelistet(welt)


# --- Abgelegte Aufnahmen ---

def _abgelegtes_nachfoto(welt, x, aendern):
    aufnahme = lege_buch_ab(welt, [("vorderseite", seitenbild("Nachfoto"), seite())], exemplar=x,
                            zeit="2026-11-02T10:20:00Z")
    datei = welt.ablage.ordner(welt.sammlung) / "eingang" / f"{aufnahme}.json"
    inhalt = json.loads(datei.read_text())
    aendern(inhalt)
    datei.write_text(json.dumps(inhalt))
    return datei


def test_ohne_lesbaren_abschluss_zaehlt_die_zeit_der_aufnahme(welt):
    x = _regal_mit_scans(welt)
    _doch(welt, x, 5)  # vor dem Nachfoto
    _abgelegtes_nachfoto(welt, x, lambda a: a.update(abgeschlossen="unlesbar"))
    welt.lauf()
    assert x not in _gelistet(welt) and _verkauf(welt)[x]["hinweis"] == VON_HAND
    _doch(welt, x, 40)
    welt.lauf()
    assert x in _gelistet(welt)


@pytest.mark.parametrize("vermerkt", [True, False], ids=["vermerkt", "ohne_vermerk"])
def test_ohne_jede_lesbare_zeit_braucht_es_eine_entscheidung_nach_dem_ablegen(welt, vermerkt):
    """`ohne_vermerk`: Die Datei lag schon in abgelegt/, ohne dass jemand notiert hat, seit wann."""
    x = _regal_mit_scans(welt)
    _doch(welt, x, 5)

    def alle_zeiten_kaputt(a):
        a.update(abgeschlossen=None, begonnen="unlesbar")
        for bild in a["bilder"]:
            bild["aufgenommen"] = 7

    datei = _abgelegtes_nachfoto(welt, x, alle_zeiten_kaputt)
    if not vermerkt:
        ziel = welt.ablage.ordner(welt.sammlung) / "abgelegt" / datei.name
        ziel.parent.mkdir(exist_ok=True)
        datei.rename(ziel)
    welt.lauf()
    assert x not in _gelistet(welt)
    welt.uhr.weiter(days=1)  # Es zählt, wann abgelegt wurde, nicht die Uhr dieses Laufs
    _ereignis(welt, "entscheidung_besonders",
              {"exemplar": x, "entscheidung": "doch_verkaufen", "arten": []}, 40)
    welt.lauf()
    assert x not in _gelistet(welt)  # getroffen, bevor abgelegt wurde
    welt.ereignis("entscheidung_besonders", {"exemplar": x, "entscheidung": "doch_verkaufen", "arten": []},
                  zeit="2026-11-03T13:00:00Z")
    welt.lauf()
    assert x in _gelistet(welt)


@pytest.mark.parametrize("inhalt", [b"\x00kaputt", b"{}", b"[1]"])
def test_eine_ganz_unlesbare_aufnahme_blendet_ihr_buch_nicht_fuer_immer_aus(welt, inhalt):
    """N4: Welches Buch es war, weiß nur der Server; die Kennung steht im Dateinamen."""
    aufnahme, ereignis = str(uuid.uuid4()), str(uuid.uuid4())
    welt.ablage.speichern(welt.sammlung, f"eingang/{aufnahme}.json", inhalt)
    welt.ablage.speichern(welt.sammlung, f"ereignisse/{ereignis}.json", inhalt)
    welt.lauf()
    welt.lauf()
    # Ein unlesbares Ereignis bleibt offen: Es könnte eine Vormerkung sein
    assert aufnahme in _verarbeitet(welt) and ereignis not in _verarbeitet(welt)
    davor = welt.abzug()
    welt.lauf()
    assert welt.abzug() == davor


def test_ohne_lesbaren_abschluss_zaehlt_die_spaeteste_zeit(welt):
    x = _regal_mit_scans(welt)
    _doch(welt, x, 15)  # nach dem Beginn, vor dem letzten Bild

    def aendern(a):
        a.update(abgeschlossen="unlesbar", begonnen="2026-11-02T10:10:00Z")
        a["bilder"][0]["aufgenommen"] = "2026-11-02T10:20:00Z"

    _abgelegtes_nachfoto(welt, x, aendern)
    welt.lauf()
    assert x not in _gelistet(welt)


def test_ein_lesbarer_abschluss_geht_jeder_anderen_zeit_vor(welt):
    x = _regal_mit_scans(welt)

    def aendern(a):  # Abschluss lesbar, sonst unbrauchbar
        a.update(anzahl=7, begonnen="2026-11-02T10:10:00Z", abgeschlossen="2026-11-02T10:20:00Z")
        a["bilder"][0]["aufgenommen"] = "2026-11-02T10:15:00Z"

    _abgelegtes_nachfoto(welt, x, aendern)
    _doch(welt, x, 17)
    welt.lauf()
    assert x not in _gelistet(welt)
    _doch(welt, x, 25)  # vor dem Ablegen (Uhr des Laufs), nach dem Abschluss
    welt.lauf()
    assert x in _gelistet(welt)


def test_auch_eine_zweite_abgelegte_datei_nennt_ihre_aufnahme(welt):
    """Liegt in abgelegt/ schon eine andere Datei des Namens, bekommt die zweite eine Vorsilbe."""
    x = _regal_mit_scans(welt)
    datei = _abgelegtes_nachfoto(welt, x, lambda a: a.update(anzahl=7))
    ordner = welt.ablage.ordner(welt.sammlung) / "abgelegt"
    ordner.mkdir(exist_ok=True)
    (ordner / datei.name).write_bytes(b"kaputt")
    welt.lauf()
    assert len(list(ordner.glob(f"*-{datei.name}"))) == 2  # Vermerk und zweite Datei
    assert datei.stem in _verarbeitet(welt)
    assert _verkauf(welt)[x]["hinweis"] == VON_HAND and x not in _gelistet(welt)


@pytest.mark.parametrize("aufnahme", [None, "00000000-0000-4000-8000-0000000000aa"], ids=["fehlt", "fremd"])
def test_die_kennung_einer_abgelegten_aufnahme_kommt_aus_dem_dateinamen(welt, aufnahme):
    x = _regal_mit_scans(welt)
    datei = _abgelegtes_nachfoto(welt, x, lambda a: a.update(aufnahme=aufnahme))
    welt.lauf()
    assert datei.stem in _verarbeitet(welt) and aufnahme not in _verarbeitet(welt)
    assert _verkauf(welt)[x]["hinweis"] == VON_HAND and x not in _gelistet(welt)
