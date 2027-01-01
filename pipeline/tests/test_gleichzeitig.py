"""Mehrere Aufrufe zugleich: dasselbe Ergebnis wie nacheinander, und nichts wird zweimal bezahlt."""
import json
import threading
import time
from collections import Counter
from dataclasses import replace

import pytest

from hilfen import Speicher, Welt, lege_buch_ab, seite, seitenbild
from kolophon_pipeline import ids
from kolophon_pipeline.kataloge.netz import KatalogNichtErreichbar
from kolophon_pipeline.modell import ModellNichtErreichbar

WARTEN = 20  # Sekunden; nur ein Fehler lässt einen Test so lange stehen


def _stelle(welt, **werte):
    welt.konfig = replace(welt.konfig, ki={**welt.konfig.ki, **werte})


def _welt(ordner, kasten, gleichzeitig, **ki):
    w = Welt(ordner, kasten)
    _stelle(w, gleichzeitige_aufrufe=gleichzeitig, **ki)
    w.lege_ab()
    return w


def _verschieden_schnell(welt):
    """Spätere Aufrufe werden oft vor früheren fertig."""
    echtes = welt.modell.frage

    def frage(anfrage):
        schluessel = ids.sha256(anfrage.bild or anfrage.text.encode())
        time.sleep(int(schluessel[:2], 16) / 255 * 0.03)
        return echtes(anfrage)

    welt.modell.frage = frage


def _abzug(welt):
    """Ohne `stand.json`: Sie nennt einen Zufallswert je Sammlung."""
    abzug = welt.abzug()
    abzug["dateien"].pop("stand.json")
    return abzug


def _reihenfolge(welt, aufgabe):
    return [z["ki_antwort"] for z in welt.zeilen("ki_antworten") if z["aufgabe"] == aufgabe]


def _fragen(welt):
    return Counter((a.aufgabe, a.bild, a.text) for a in welt.modell.aufrufe)


def _gueltige(welt):
    return Counter((z["aufgabe"], z["eingabe"]) for z in welt.zeilen("ki_antworten") if z["gueltig"])


def _staende(welt):
    return {z["stand"] for z in welt.zeilen("auftraege")}


class Zaehlend:
    """Zählt, wie viele Aufrufe zugleich laufen; `warte(nummer)` hält einzelne auf."""

    def __init__(self, welt, warte=lambda nummer, anfrage: None):
        self.echtes, self.warte, self.sperre = welt.modell.frage, warte, threading.Lock()
        self.laufend = self.hoechstens = self.begonnen = 0
        welt.modell.frage = self.frage

    def frage(self, anfrage):
        with self.sperre:
            self.begonnen += 1
            nummer = self.begonnen
            self.laufend += 1
            self.hoechstens = max(self.hoechstens, self.laufend)
        try:
            self.warte(nummer, anfrage)
            return self.echtes(anfrage)
        finally:
            with self.sperre:
                self.laufend -= 1


def _seiten(welt, anzahl=3):
    for i in range(anzahl):
        bild = seitenbild(f"Seite {i}", farbe=(200 - i, 210, 220))
        lege_buch_ab(welt, [("vorderseite", bild, seite(titel=f"Erfundenes Buch {i}", sprache="de"))],
                     kasten=f"K1{i}", zeit=f"2026-11-01T11:0{i}:00Z")


def test_dasselbe_wie_nacheinander(tmp_path, kasten_vorlage):
    einzeln, zugleich = (_welt(tmp_path / str(n), kasten_vorlage, n) for n in (1, 5))
    for w in (einzeln, zugleich):
        _seiten(w)
    _verschieden_schnell(zugleich)
    zaehler = Zaehlend(zugleich)
    for w in (einzeln, zugleich):
        w.lauf()
    assert zaehler.hoechstens > 1
    assert _abzug(zugleich) == _abzug(einzeln)
    assert _fragen(zugleich) == _fragen(einzeln)
    assert zugleich.kataloge.abrufe == einzeln.kataloge.abrufe
    for aufgabe in ("buchruecken_finden", "seite_lesen", "ausgabe_waehlen", "buch_einordnen"):
        assert _reihenfolge(zugleich, aufgabe) == _reihenfolge(einzeln, aufgabe) != []

    vorher, aufrufe = zugleich.abzug(), zaehler.begonnen
    zugleich.lauf()
    assert zugleich.abzug() == vorher and zaehler.begonnen == aufrufe


def test_neu_lesen_ergibt_dasselbe_wie_nacheinander(tmp_path, kleiner_kasten):
    welten = [_welt(tmp_path / str(n), kleiner_kasten, n) for n in (1, 5)]
    for w in welten:
        w.lauf()
        w.uhr.weiter(days=1)
        w.konfig = replace(w.konfig, prompts={
            n: replace(p, version="neu") for n, p in w.konfig.prompts.items()})
        _verschieden_schnell(w)
        w.lauf(neu=True)
    einzeln, zugleich = welten
    assert _abzug(zugleich) == _abzug(einzeln)
    assert _fragen(zugleich) == _fragen(einzeln)
    assert {z["prompt_version"] for z in zugleich.zeilen("ki_antworten")} > {"neu"}


@pytest.mark.parametrize("gleichzeitig", [1, 3])
def test_so_viele_zugleich_wie_eingestellt_und_nie_mehr(tmp_path, kasten_vorlage, gleichzeitig):
    welt = _welt(tmp_path, kasten_vorlage, gleichzeitig)
    alle_da = threading.Barrier(gleichzeitig)
    treffen = []

    def warte(nummer, anfrage):
        # Der erste einer Aufgabe läuft allein. Danach müssen sich so viele begegnen wie erlaubt
        if anfrage.aufgabe == "ruecken_lesen" and len(treffen) < gleichzeitig and nummer > erster():
            treffen.append(alle_da.wait(WARTEN))

    def erster():
        return next((i for i, a in enumerate(welt.modell.aufrufe, 1) if a.aufgabe == "ruecken_lesen"),
                    10**9)

    zaehler = Zaehlend(welt, warte)
    welt.lauf()
    assert treffen and zaehler.hoechstens == gleichzeitig
    assert _staende(welt) == {"verarbeitet"}


def test_ohne_brauchbare_antwort_geht_jeder_aufruf_allein_hinaus(tmp_path, kasten_vorlage):
    """Passt die Form der Anfrage nicht, soll das nicht gleich mehrere Aufrufe kosten."""
    welt = _welt(tmp_path, kasten_vorlage, 5)
    echtes, laufend, gesehen = welt.modell.frage, Counter(), {}
    sperre = threading.Lock()

    def frage(anfrage):
        with sperre:
            laufend[anfrage.aufgabe] += 1
        time.sleep(0.02)
        with sperre:
            gesehen.setdefault(anfrage.aufgabe, laufend[anfrage.aufgabe])
        return echtes(anfrage)

    welt.modell.frage = frage
    welt.lauf()
    assert len(gesehen) >= 4 and set(gesehen.values()) == {1}


def test_laufende_aufrufe_zaehlen_mit_ihrer_reserve(tmp_path, kasten_vorlage):
    limit = 0.25
    welt = _welt(tmp_path, kasten_vorlage, 5, tageslimit_usd=limit)
    grenzen, sperre = welt.konfig.ki["aufgaben"], threading.Lock()
    reserve = {a: (g["eingabe_token_hoechstens"] * 0.70 + g["ausgabe_token_hoechstens"] * 2.10) / 1e6
               for a, g in grenzen.items()}
    echtes, ausgegeben, laufend, zu_viel, zugleich = welt.modell.frage, [0.0], [], [], []

    def frage(anfrage):
        g = grenzen[anfrage.aufgabe]
        with sperre:
            laufend.append(reserve[anfrage.aufgabe])
            zugleich.append(len(laufend))
            if ausgegeben[0] + sum(laufend) > limit + 1e-9:
                zu_viel.append(anfrage.aufgabe)
        time.sleep(0.005)
        with sperre:
            laufend.remove(reserve[anfrage.aufgabe])
            ausgegeben[0] += reserve[anfrage.aufgabe]
        return replace(echtes(anfrage), eingabe_token=g["eingabe_token_hoechstens"],
                       ausgabe_token=g["ausgabe_token_hoechstens"])

    welt.modell.frage = frage
    for _ in range(60):
        welt.lauf()
        heute = [z["kosten_usd"] for z in welt.zeilen("ki_antworten")
                 if z["zeitpunkt"].date() == welt.uhr().date()]
        assert not zu_viel and sum(heute) <= limit + 1e-9
        if _staende(welt) == {"verarbeitet"} and not heute:
            break
        welt.uhr.weiter(days=1)
        ausgegeben[0] = 0.0
    assert _staende(welt) == {"verarbeitet"} and max(zugleich) > 1
    assert set(_gueltige(welt).values()) == {1}


def test_am_limit_zaehlt_was_die_laufenden_wirklich_kosten(tmp_path, kasten_vorlage):
    """Passt eine Frage nur neben den Reserven nicht, wartet sie auf die Antworten statt auf morgen."""
    welt = _welt(tmp_path, kasten_vorlage, 5)
    reserve = welt.kontext().ki.teuerster_aufruf("buchruecken_finden")
    _stelle(welt, tageslimit_usd=2.5 * reserve)  # jeder Aufruf kostet hier weit weniger
    _verschieden_schnell(welt)
    zaehler = Zaehlend(welt)
    welt.lauf()
    assert _staende(welt) == {"verarbeitet"} and zaehler.hoechstens > 1


@pytest.mark.parametrize("ausfall", [
    ModellNichtErreichbar("HTTP 402"),
    ModellNichtErreichbar("HTTP 429"),
    ModellNichtErreichbar("Zeitlimit", abgerechnet=True),
], ids=["402", "429", "zeitlimit"])
def test_ausfall_beendet_das_fragen_und_was_unterwegs_war_zaehlt(tmp_path, kasten_vorlage, ausfall, caplog):
    gleichzeitig = 4
    welt = _welt(tmp_path, kasten_vorlage, gleichzeitig)
    gescheitert, beantwortet, echtes = threading.Event(), [], welt.modell.frage
    zaehler = Zaehlend(welt)
    funde = len(kasten_vorlage)
    scheitert = funde + 7  # mitten in `lesen`

    def frage(anfrage):
        nummer = zaehler.begonnen
        if nummer == scheitert:
            gescheitert.set()
            raise ausfall
        if nummer > scheitert - gleichzeitig and nummer > funde + 1:
            # Die gerade laufenden antworten erst nach dem Ausfall
            gescheitert.wait(0.5)
        antwort = echtes(anfrage)
        beantwortet.append(anfrage)
        return antwort

    zaehler.echtes = frage
    welt.lauf()
    assert gescheitert.is_set()
    assert zaehler.begonnen < scheitert + gleichzeitig, "Danach beginnt kein Aufruf mehr"
    assert sum(_gueltige(welt).values()) == len(beantwortet), "Jede bezahlte Antwort steht da"
    (offen,) = [z for z in welt.zeilen("ki_antworten") if not z["gueltig"]]
    assert offen["rohantwort"] is None and bool(offen["kosten_usd"]) is ausfall.abgerechnet
    assert [r.getMessage() for r in caplog.records if r.levelname == "WARNING"] == [
        f"KI nicht erreichbar, der Rest wartet: {ausfall}"]

    zaehler.echtes = echtes
    welt.lauf()
    assert _staende(welt) == {"verarbeitet"}
    assert set(_gueltige(welt).values()) == {1}, "Nichts wird zweimal bezahlt"


def test_fallen_alle_laufenden_aus_steht_es_einmal_im_protokoll(tmp_path, kasten_vorlage, caplog):
    welt = _welt(tmp_path, kasten_vorlage, 4)
    funde = len(kasten_vorlage)

    def alle_scheitern(nummer, anfrage):
        if nummer > funde + 1:
            raise ModellNichtErreichbar("HTTP 429")

    zaehler = Zaehlend(welt, alle_scheitern)
    welt.lauf()
    assert funde + 2 <= zaehler.begonnen <= funde + 1 + 4
    assert len([r for r in caplog.records if r.levelname == "WARNING"]) == 1
    offene = [z for z in welt.zeilen("ki_antworten") if not z["gueltig"]]
    assert len(offene) == zaehler.begonnen - funde - 1


class Scheiternd(Speicher):
    """Das Schreiben von `tabelle` scheitert einmal, mit `fehler`."""

    def __init__(self, tabelle, fehler):
        super().__init__()
        self.tabelle, self.fehler, self.vorher = tabelle, fehler, lambda: None

    def einfuegen(self, schema, tabelle, zeilen):
        if tabelle == self.tabelle and self.fehler:
            self.vorher()
            fehler, self.fehler = self.fehler, None
            raise fehler
        super().einfuegen(schema, tabelle, zeilen)


def _abgebrochen(tmp_path, kasten, fehler, warte, vorher):
    """Der Lauf endet beim ersten Speichern von Ausschnitten, während weitere Fotos gefragt sind."""
    speicher = Scheiternd("buchruecken", None)
    welt = Welt(tmp_path, kasten, speicher=speicher)
    _stelle(welt, gleichzeitige_aufrufe=3)
    welt.lege_ab(kasten[:1])
    welt.lauf()  # damit es schon eine brauchbare Antwort gibt
    bisher = len(welt.modell.aufrufe)
    welt.lege_ab(kasten[1:], zeit="2026-11-01T12:00:00Z")
    speicher.fehler, speicher.vorher = fehler, vorher
    zaehler = Zaehlend(welt, warte)
    with pytest.raises(type(fehler)):
        welt.lauf()
    return welt, zaehler, bisher


def test_nach_einem_fehler_bleibt_was_unterwegs_war(tmp_path, kasten_vorlage):
    weiter = threading.Event()

    def warte(nummer, anfrage):
        if nummer > 1:
            weiter.wait(WARTEN)
            time.sleep(0.05)  # Beim Fehler ist noch keine da

    welt, zaehler, bisher = _abgebrochen(
        tmp_path, kasten_vorlage, RuntimeError("Abbruch"), warte, weiter.set)
    assert zaehler.begonnen == 3
    assert sum(_gueltige(welt).values()) == bisher + 3
    welt.lauf()
    assert _staende(welt) == {"verarbeitet"} and set(_gueltige(welt).values()) == {1}


def test_strg_c_wartet_nicht_auf_offene_aufrufe(tmp_path, kasten_vorlage):
    nie, zweite_da = threading.Event(), threading.Event()

    def warte(nummer, anfrage):
        if nummer == 3:
            nie.wait(WARTEN)
        elif nummer == 2:
            zweite_da.set()

    def vorher():
        zweite_da.wait(WARTEN)
        time.sleep(0.2)  # bis auch ihre Antwort da ist

    beginn = time.monotonic()
    try:
        welt, zaehler, bisher = _abgebrochen(
            tmp_path, kasten_vorlage, KeyboardInterrupt(), warte, vorher)
        assert time.monotonic() - beginn < WARTEN
        assert zaehler.begonnen == 3
        assert sum(_gueltige(welt).values()) == bisher + 2, "Was schon da war, bleibt"
    finally:
        nie.set()
    welt.lauf()
    assert _staende(welt) == {"verarbeitet"} and set(_gueltige(welt).values()) == {1}


def test_unbrauchbare_antwort_wird_auch_nebenher_einmal_wiederholt(tmp_path, kasten_vorlage):
    welten = [_welt(tmp_path / str(n), kasten_vorlage, n) for n in (1, 4)]
    for w in welten:
        echtes, schlecht, sperre = w.modell.frage, Counter(), threading.Lock()
        opfer = {s for s in w.modell.ruecken if int(s[:2], 16) % 3 == 0}

        def frage(anfrage, echtes=echtes, schlecht=schlecht, sperre=sperre, opfer=opfer):
            antwort = echtes(anfrage)
            sha = ids.sha256(anfrage.bild) if anfrage.bild else None
            with sperre:
                schlecht[sha] += 1
                einmal = schlecht[sha] == 1
            unbrauchbar = anfrage.aufgabe == "ruecken_lesen" and sha in opfer and einmal
            return replace(antwort, inhalt="kein JSON") if unbrauchbar else antwort

        w.modell.frage = frage
        w.lauf()
        assert any(z["versuch"] == 2 for z in w.zeilen("ki_antworten"))
    assert _abzug(welten[1]) == _abzug(welten[0])


def test_ein_gestoerter_katalog_wird_nicht_oefter_gefragt(tmp_path, kleiner_kasten):
    abrufe = []
    for n in (1, 4):
        welt = _welt(tmp_path / str(n), kleiner_kasten, n)
        echter, gesehen = welt.kataloge, []

        def abruf(url, echter=echter, gesehen=gesehen):
            gesehen.append(url)
            if "openlibrary" in url:
                return echter(url)
            if "dnb" in url:
                return 500, ""
            raise KatalogNichtErreichbar("TimeoutError")

        welt.lauf(abruf=abruf)
        assert any(a.aufgabe == "ausgabe_waehlen" for a in welt.modell.aufrufe)
        abrufe.append((gesehen, _abzug(welt)))
    assert abrufe[0] == abrufe[1]
    assert json.dumps(abrufe[0][0]).count("dnb.de") > 1
