"""Mehrere Aufrufe zugleich: dasselbe Ergebnis wie nacheinander, und nichts wird zweimal bezahlt."""
import json
import shutil
import threading
import time
from collections import Counter, deque
from concurrent.futures import wait
from dataclasses import replace

import pytest

from hilfen import CONFIG, WURZEL, Speicher, Welt, lege_buch_ab, seite, seitenbild
from kolophon_pipeline import cli, ids, ki, konfiguration
from kolophon_pipeline.kataloge.netz import KatalogNichtErreichbar
from kolophon_pipeline.modell import Antwort, ModellNichtErreichbar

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
    """Zählt, wie viele Aufrufe zugleich laufen; `warte(nummer, anfrage)` hält einzelne auf.

    Die Nummern folgen der Reihe, in der die Aufrufe beginnen, auch wenn der Rechner ausgelastet ist.
    """

    def __init__(self, welt, warte=lambda nummer, anfrage: None):
        self.echtes, self.warte, self.sperre = welt.modell.frage, warte, threading.Condition()
        self.laufend = self.hoechstens = self.begonnen = 0
        welt.modell.frage = self.frage
        kontext = welt.kontext

        def geordnet(**anders):
            k = kontext(**anders)
            k.ki._beginne = self._erst_wenn_gezaehlt(k.ki._beginne)
            return k

        welt.kontext = geordnet

    def _erst_wenn_gezaehlt(self, beginne):
        def beginne_und_warte(frage):
            soll = self.begonnen + 1
            beginne(frage)
            with self.sperre:
                assert self.sperre.wait_for(lambda: self.begonnen >= soll, WARTEN)

        return beginne_und_warte

    def frage(self, anfrage):
        with self.sperre:
            self.begonnen += 1
            nummer = self.begonnen
            self.laufend += 1
            self.hoechstens = max(self.hoechstens, self.laufend)
            self.sperre.notify_all()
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
    # Gedreht gefragt wird erst, wenn die aufrechte Lesung da ist: nach denen, die schon laufen.
    # Die Reihenfolge ist deshalb eine andere, aber immer dieselbe, egal wie schnell das Modell ist
    sofort = _welt(tmp_path / "sofort", kasten_vorlage, 5)
    _seiten(sofort)
    sofort.lauf()
    assert _reihenfolge(zugleich, "ruecken_lesen") == _reihenfolge(sofort, "ruecken_lesen")
    assert sorted(_reihenfolge(sofort, "ruecken_lesen")) == sorted(_reihenfolge(einzeln, "ruecken_lesen"))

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
    erster = len(kasten_vorlage) + 1  # Aufruf von `lesen`, er läuft allein
    treffen = []

    def warte(nummer, anfrage):
        # Danach müssen sich so viele begegnen wie erlaubt
        if erster < nummer <= erster + gleichzeitig:
            treffen.append((anfrage.aufgabe, alle_da.wait(WARTEN)))

    zaehler = Zaehlend(welt, warte)
    welt.lauf()
    assert sorted(treffen) == [("ruecken_lesen", i) for i in range(gleichzeitig)]
    assert zaehler.hoechstens == gleichzeitig
    assert _staende(welt) == {"verarbeitet"}


def test_eine_langsame_antwort_haelt_die_anderen_nicht_auf(tmp_path, kasten_vorlage):
    """Früher behielt auch eine fertige Antwort ihren Platz, bis die langsame vor ihr da war."""
    gleichzeitig = 3
    welt = _welt(tmp_path, kasten_vorlage, gleichzeitig)
    langsam = len(kasten_vorlage) + 2  # in `lesen`, gleich nach dem ersten, der allein läuft
    genug_dahinter = []

    def warte(nummer, anfrage):
        if nummer == langsam:
            with zaehler.sperre:
                genug_dahinter.append(zaehler.sperre.wait_for(
                    lambda: zaehler.begonnen >= langsam + 3 * gleichzeitig, WARTEN))

    zaehler = Zaehlend(welt, warte)
    welt.lauf()
    assert genug_dahinter == [True] and zaehler.hoechstens <= gleichzeitig
    assert _staende(welt) == {"verarbeitet"}


class Schlange:
    """Nur `der_reihe_nach`, mit erfundenen Dingen und immer brauchbaren Antworten."""

    def __init__(self, ordner, kasten, gleichzeitig, warte=lambda nummer, anfrage: None):
        antwort = (WURZEL / "contracts/beispiele/gueltig/ki/ruecken_lesen.json").read_text()
        welt = Welt(ordner, kasten)
        _stelle(welt, gleichzeitige_aufrufe=gleichzeitig)
        welt.modell.frage = lambda anfrage: Antwort(antwort, 10, 10)
        self.zaehler = Zaehlend(welt, warte)
        self.ki, self.vorbereitet = welt.kontext().ki, 0

    def frage(self, ding):
        self.vorbereitet += 1
        return ki.Frage("ruecken_lesen", ids.sha256(str(ding).encode()), ids.kennung("probe"), bild=b"x")


def test_wann_nachgelegtes_drankommt_haengt_nicht_vom_tempo_ab(tmp_path, kleiner_kasten):
    folgen = []
    for dauer in (0, 0.02):
        s = Schlange(tmp_path / str(dauer), kleiner_kasten, 2, lambda nummer, _: time.sleep(nummer % 3 * dauer))
        reihe, folge = deque(range(30)), []
        for ding, _ in s.ki.der_reihe_nach(reihe, s.frage):
            folge.append(ding)
            assert s.vorbereitet - len(folge) < 2 * ki.VORLAUF_JE_AUFRUF, "Jede Frage hält ein Bild im Speicher"
            if type(ding) is int and ding % 3 == 0:
                reihe.appendleft(f"noch einmal {ding}")
        folgen.append(folge)
    assert folgen[0] == folgen[1] and len(set(folgen[0])) == 40


def test_was_keine_frage_hat_haelt_die_uebrigen_nicht_auf(tmp_path, kleiner_kasten):
    """`lesen` legt jeden Fund nach der Antwort noch einmal vor, und meist ist nichts mehr zu fragen."""
    vorlauf, da, fertig = 3 * ki.VORLAUF_JE_AUFRUF, [], set()

    def warte(nummer, anfrage):
        if nummer == 2 * vorlauf - 1:
            with s.zaehler.sperre:
                da.append(s.zaehler.sperre.wait_for(lambda: s.zaehler.begonnen >= nummer + 4, WARTEN))

    s = Schlange(tmp_path, kleiner_kasten, 3, warte)
    reihe = deque(range(40))
    for ding, ergebnis in s.ki.der_reihe_nach(reihe, lambda d: None if d in fertig else s.frage(d)):
        if ergebnis is not None:
            fertig.add(ding)
            reihe.appendleft(ding)
    assert da == [True] and fertig == set(range(40)) and s.zaehler.hoechstens <= 3


def test_hinter_einer_langsamen_antwort_bleibt_kein_platz_leer(tmp_path, kleiner_kasten, monkeypatch):
    """Zwei von drei Aufrufen hängen, einer davon steht vorne: Über den dritten Platz kommt der ganze Vorlauf.

    Jeder andere wird erst fertig, wenn der Lauf schon wartet: Antwortet er sofort, sind die Plätze nie
    voll, und alles geht hinaus, bevor es etwas nachzurücken gibt.
    """
    letzter, da, frei, echt = 1 + 3 * ki.VORLAUF_JE_AUFRUF, [], [0], ki.wait

    def warten(*args, **kwargs):
        with s.zaehler.sperre:
            frei[0] = s.zaehler.begonnen  # wer bis jetzt begonnen hat, darf fertig werden
            s.zaehler.sperre.notify_all()
        return echt(*args, **kwargs)

    def warte(nummer, anfrage):
        with s.zaehler.sperre:
            if nummer in (2, 3):
                da.append(s.zaehler.sperre.wait_for(lambda: s.zaehler.begonnen == letzter, WARTEN))
            else:
                assert s.zaehler.sperre.wait_for(lambda: frei[0] >= nummer, WARTEN)

    monkeypatch.setattr(ki, "wait", warten)
    s = Schlange(tmp_path, kleiner_kasten, 3, warte)
    for _ in s.ki.der_reihe_nach(deque(range(30)), s.frage):
        pass
    assert da == [True, True] and s.zaehler.hoechstens == 3


def test_ein_platz_der_gleich_nach_dem_nachruecken_frei_wird_bleibt_nicht_leer(tmp_path, kleiner_kasten, monkeypatch):
    da, darf = [], threading.Event()

    def warte(nummer, anfrage):
        if nummer == 2:
            with s.zaehler.sperre:
                da.append(s.zaehler.sperre.wait_for(lambda: s.zaehler.begonnen == 4, WARTEN))
        elif nummer == 3:
            assert darf.wait(WARTEN)

    s = Schlange(tmp_path, kleiner_kasten, 2, warte)
    erste, langsame, schnelle, naechste = map(s.frage, range(4))
    s.ki.frage(erste.aufgabe, erste.eingabe, erste.aufnahme, bild=erste.bild)
    s.ki._beginne(langsame)
    s.ki._beginne(schnelle)
    nachruecken = s.ki._nachruecken

    def nachruecken_und_einer_wird_fertig(zu_beginnen):
        nachruecken(zu_beginnen)
        if not darf.is_set():
            darf.set()
            wait([s.ki._laufend[schnelle.schluessel].antwort], WARTEN)

    monkeypatch.setattr(s.ki, "_nachruecken", nachruecken_und_einer_wird_fertig)
    s.ki._beantworte(langsame, deque([naechste]))
    assert da == [True]


def test_mit_einem_aufruf_zugleich_kommt_nachgelegtes_sofort_dran(tmp_path, kleiner_kasten):
    s = Schlange(tmp_path, kleiner_kasten, 1)
    reihe, folge = deque(range(6)), []
    for ding, _ in s.ki.der_reihe_nach(reihe, s.frage):
        folge.append(ding)
        if type(ding) is int:
            reihe.appendleft(str(ding))
    assert folge == [0, "0", 1, "1", 2, "2", 3, "3", 4, "4", 5, "5"]


def test_bis_zur_ersten_brauchbaren_antwort_laeuft_einer_allein(tmp_path, kleiner_kasten):
    """Nicht nur der allererste: Die ersten beiden Antworten sind unbrauchbar, auch der dritte geht allein."""
    daneben = {}

    def warte(nummer, anfrage):
        if nummer <= 3:
            time.sleep(0.05)  # Zeit für einen Aufruf, der nicht beginnen darf
            daneben[nummer] = s.zaehler.begonnen - nummer

    s = Schlange(tmp_path, kleiner_kasten, 5, warte)
    brauchbar = s.zaehler.echtes
    s.zaehler.echtes = lambda a: brauchbar(a) if s.zaehler.begonnen > 2 else Antwort("kein JSON", 10, 10)
    for _ in s.ki.der_reihe_nach(deque(range(12)), s.frage):
        pass
    assert daneben == {1: 0, 2: 0, 3: 0}


def test_eine_aufgegebene_frage_haelt_die_hinter_ihr_nicht_auf(tmp_path, kleiner_kasten):
    vorher, da = 99, []

    def warte(nummer, anfrage):
        if nummer == vorher + 2:  # steht vorne; Ding 3 wurde früher aufgegeben
            with s.zaehler.sperre:
                da.append(s.zaehler.sperre.wait_for(lambda: s.zaehler.begonnen >= vorher + 6, WARTEN))

    s = Schlange(tmp_path, kleiner_kasten, 3, warte)
    brauchbar, s.zaehler.echtes = s.zaehler.echtes, lambda a: Antwort("kein JSON", 10, 10)
    f = s.frage(3)
    assert s.ki.frage(f.aufgabe, f.eingabe, f.aufnahme, bild=f.bild).endgueltig
    s.zaehler.echtes, vorher = brauchbar, s.zaehler.begonnen
    ergebnisse = dict(s.ki.der_reihe_nach(deque(range(12)), s.frage))
    assert da == [True] and [d for d, e in ergebnisse.items() if isinstance(e, ki.Offen)] == [3]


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


def test_am_limit_wartet_eine_wiederholung_auf_die_laufenden(tmp_path, kasten_vorlage):
    """Die unbrauchbare Antwort war so teuer, dass die Wiederholung neben einer Reserve nicht mehr passt."""
    welt = _welt(tmp_path, kasten_vorlage, 5)
    k = welt.kontext().ki
    _stelle(welt, tageslimit_usd=2.5 * k.teuerster_aufruf("buchruecken_finden"))
    grenzen = welt.konfig.ki["aufgaben"]["buchruecken_finden"]
    echtes, zweites = welt.modell.frage, []

    def warte(nummer, anfrage):
        if nummer == 2:
            zweites.append(anfrage)
        elif nummer == 3:
            time.sleep(0.5)  # läuft noch, wenn die zweite Antwort ausgewertet ist

    def frage(anfrage):
        if zweites and anfrage is zweites[0]:
            return Antwort("kein JSON", grenzen["eingabe_token_hoechstens"], grenzen["ausgabe_token_hoechstens"])
        return replace(echtes(anfrage), eingabe_token=10, ausgabe_token=10)

    welt.modell.frage = frage
    Zaehlend(welt, warte)
    welt.lauf()
    assert _staende(welt) == {"verarbeitet"}
    assert [z["versuch"] for z in welt.zeilen("ki_antworten") if not z["gueltig"]] == [1]


@pytest.mark.parametrize("ausfall", [
    ModellNichtErreichbar("HTTP 402"),
    ModellNichtErreichbar("HTTP 429"),
    ModellNichtErreichbar("Zeitlimit", abgerechnet=True),
], ids=["402", "429", "zeitlimit"])
def test_ausfall_beendet_das_fragen_und_was_unterwegs_war_zaehlt(tmp_path, kasten_vorlage, ausfall, caplog):
    gleichzeitig = 4
    welt = _welt(tmp_path, kasten_vorlage, gleichzeitig)
    gescheitert, beantwortet = threading.Event(), []
    funde = len(kasten_vorlage)
    scheitert = funde + 7  # mitten in `lesen`

    gescheiterter = []

    def warte(nummer, anfrage):
        if nummer == scheitert:
            gescheiterter.append(threading.current_thread())
            gescheitert.set()
            raise ausfall
        if scheitert - gleichzeitig < nummer < scheitert:
            # Die gerade laufenden antworten erst, wenn der Ausfall feststeht
            assert gescheitert.wait(WARTEN)
            gescheiterter[0].join(WARTEN)
        beantwortet.append(anfrage)

    zaehler = Zaehlend(welt, warte)
    welt.lauf()
    assert zaehler.begonnen == scheitert, "Danach beginnt kein Aufruf mehr"
    assert sum(_gueltige(welt).values()) == len(beantwortet), "Jede bezahlte Antwort steht da"
    (offen,) = [z for z in welt.zeilen("ki_antworten") if not z["gueltig"]]
    assert offen["rohantwort"] is None and bool(offen["kosten_usd"]) is ausfall.abgerechnet
    assert [r.getMessage() for r in caplog.records if r.levelname == "WARNING"] == [
        f"KI nicht erreichbar, der Rest wartet: {ausfall}"]

    zaehler.warte = lambda nummer, anfrage: None
    welt.lauf()
    assert _staende(welt) == {"verarbeitet"}
    assert set(_gueltige(welt).values()) == {1}, "Nichts wird zweimal bezahlt"


def test_fallen_alle_laufenden_aus_steht_es_einmal_im_protokoll(tmp_path, kasten_vorlage, caplog):
    welt = _welt(tmp_path, kasten_vorlage, 4)
    funde = len(kasten_vorlage)

    def alle_scheitern(nummer, anfrage):
        if nummer > funde + 1:
            with zaehler.sperre:  # erst, wenn alle vier unterwegs sind
                assert zaehler.sperre.wait_for(lambda: zaehler.begonnen == funde + 5, WARTEN)
            raise ModellNichtErreichbar("HTTP 429")

    zaehler = Zaehlend(welt, alle_scheitern)
    welt.lauf()
    assert zaehler.begonnen == funde + 5
    assert len([r for r in caplog.records if r.levelname == "WARNING"]) == 1
    offene = [z for z in welt.zeilen("ki_antworten") if not z["gueltig"]]
    assert len(offene) == 4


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
    zaehler, beim_abbruch = Zaehlend(welt, warte), []
    speicher.fehler, speicher.vorher = fehler, lambda: (vorher(), beim_abbruch.append(zaehler.begonnen))
    with pytest.raises(type(fehler)):
        welt.lauf()
    assert beim_abbruch == [zaehler.begonnen], "Danach beginnt kein Aufruf mehr"
    return welt, zaehler, bisher


def test_nach_einem_fehler_bleibt_was_unterwegs_war(tmp_path, kasten_vorlage):
    weiter = threading.Event()

    def warte(nummer, anfrage):
        if nummer > 1:
            weiter.wait(WARTEN)
            time.sleep(0.05)  # Beim Fehler ist noch keine da

    welt, zaehler, bisher = _abgebrochen(
        tmp_path, kasten_vorlage, RuntimeError("Abbruch"), warte, weiter.set)
    assert zaehler.begonnen >= 3
    assert sum(_gueltige(welt).values()) == bisher + zaehler.begonnen
    welt.lauf()
    assert _staende(welt) == {"verarbeitet"} and set(_gueltige(welt).values()) == {1}


def test_strg_c_wartet_nicht_auf_offene_aufrufe(tmp_path, kasten_vorlage):
    nie, zweite_da, abbruch = threading.Event(), threading.Event(), []

    def warte(nummer, anfrage):
        if nummer == 3:
            nie.wait(WARTEN)
        elif nummer == 2:
            zweite_da.set()

    def vorher():
        zweite_da.wait(WARTEN)
        ende = time.monotonic() + WARTEN
        # Endet ihr Thread, ist auch ihre Antwort da; der dritte hängt noch
        while sum(t.name.startswith("ki-") for t in threading.enumerate()) > 1 and time.monotonic() < ende:
            time.sleep(0.01)
        abbruch.append(time.monotonic())

    try:
        welt, zaehler, bisher = _abgebrochen(
            tmp_path, kasten_vorlage, KeyboardInterrupt(), warte, vorher)
        assert time.monotonic() - abbruch[0] < WARTEN / 2
        assert zaehler.begonnen >= 3
        assert sum(_gueltige(welt).values()) == bisher + zaehler.begonnen - 1, "Was schon da war, bleibt"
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
            time.sleep(0 if unbrauchbar else 0.02)  # die Plätze sind belegt, wenn sie wiederholt wird
            return replace(antwort, inhalt="kein JSON") if unbrauchbar else antwort

        w.modell.frage = frage
        zaehler = Zaehlend(w)
        w.lauf()
        assert any(z["versuch"] == 2 for z in w.zeilen("ki_antworten"))
        assert zaehler.hoechstens == w.konfig.ki["gleichzeitige_aufrufe"], "Auch eine Wiederholung braucht einen Platz"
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


@pytest.mark.parametrize("name, wert, gilt", [
    *(("gleichzeitige_aufrufe", wert, gilt) for wert, gilt in [
        ("1", True), ("32", True), ("0", False), ("-1", False), ("33", False), ("inf", False),
        ("2.0", False), ("true", False)]),
    *(("zu_viele_anfragen_geduld_sekunden", wert, gilt) for wert, gilt in [
        ("0", True), ("0.5", True), ("900", True), ("-1", False), ("901", False), ("inf", False),
        ("nan", False), ("true", False)]),
])
def test_unbrauchbare_werte_fallen_beim_lesen_auf(tmp_path, name, wert, gilt):
    """Mit 0 Aufrufen fragte der Lauf nichts und ließe auch Gespeichertes weg, ohne es zu sagen; ohne
    Ende der Geduld hörte er nie auf."""
    config = tmp_path / "config"
    shutil.copytree(CONFIG, config)
    datei = config / "ki.toml"
    zeilen = datei.read_text().splitlines()
    (platz,) = [i for i, z in enumerate(zeilen) if z.startswith(f"{name} = ")]
    zeilen[platz] = f"{name} = {wert}"
    datei.write_text("\n".join(zeilen))
    if gilt:
        assert konfiguration.laden(config, WURZEL / "prompts").ki[name] == float(wert)
    else:
        with pytest.raises(ValueError, match=name):
            konfiguration.laden(config, WURZEL / "prompts")


def test_startet_kein_thread_endet_der_lauf_mit_dem_fehler(tmp_path, kleiner_kasten, monkeypatch):
    welt = _welt(tmp_path, kleiner_kasten, 4)

    def kein_thread(self):
        raise RuntimeError("can't start new thread")

    monkeypatch.setattr(threading.Thread, "start", kein_thread)
    with pytest.raises(RuntimeError, match="new thread"):
        welt.lauf()
    monkeypatch.undo()
    welt.lauf()
    assert _staende(welt) == {"verarbeitet"}


def test_antworten_werden_laufend_geschrieben_aber_nicht_einzeln(tmp_path, kasten_vorlage):
    """Fällt der Strom aus, soll wenig fehlen. Mit Spark dauert jedes Schreiben aber etwa eine Sekunde."""
    geschrieben, je_schritt = [], {}

    class Mitschreibend(Speicher):
        def einfuegen(self, schema, tabelle, zeilen):
            if tabelle == "ki_antworten":
                geschrieben.append(len(zeilen))
            super().einfuegen(schema, tabelle, zeilen)

    def nach_schritt(name):
        je_schritt[name] = geschrieben.copy()
        geschrieben.clear()

    welt = Welt(tmp_path, kasten_vorlage, speicher=Mitschreibend())
    _stelle(welt, gleichzeitige_aufrufe=4)
    welt.lege_ab()
    welt.lauf(nach_schritt)
    *volle, rest = je_schritt["lesen"]
    assert len(volle) > 1 and set(volle) == {ki.SPUELEN_AB} and rest <= ki.SPUELEN_AB


def test_ein_fremder_fehler_im_thread_verraet_nichts(tmp_path, kasten_vorlage, monkeypatch, capfd, caplog):
    """Die Meldung eines Fehlers kann Werte enthalten, etwa den Schlüssel im Kopf der Anfrage."""
    welt = _welt(tmp_path, kasten_vorlage, 4)
    funde, geheim = len(kasten_vorlage), "geheimer-testwert"

    def scheitert(nummer, anfrage):
        if nummer > funde + 1:  # der erste beendet den Lauf, die übrigen holt `beenden` ab
            raise ValueError(geheim)

    Zaehlend(welt, scheitert)
    monkeypatch.setattr(cli, "_ausfuehren", lambda args: welt.lauf() and 0)
    assert cli.main(["lauf", "--sammlung", "probe", "--zweck", "aufloesen"]) == 1
    ausgabe = "".join(capfd.readouterr()) + caplog.text
    assert "Lauf abgebrochen: ValueError" in ausgabe and "ohne Ergebnis: ValueError" in ausgabe
    assert geheim not in ausgabe


def test_dasselbe_bild_zweimal_wird_einmal_gefragt(tmp_path, kasten_vorlage):
    """Das zweite ist an der Reihe, während das erste noch gefragt wird."""
    welten = []
    for n in (1, 4):
        w = Welt(tmp_path / str(n), kasten_vorlage)
        _stelle(w, gleichzeitige_aufrufe=n)
        for platz, foto in enumerate((0, 1, 1, 1)):
            w.lege_ab(kasten_vorlage[foto:foto + 1], zeit=f"2026-11-01T10:0{platz}:00Z",
                      standort={"raum": None, "kasten": f"K0{platz}", "boden": None})
        _verschieden_schnell(w)
        w.lauf()
        welten.append(w)
    assert set(_gueltige(welten[1]).values()) == {1}
    assert _fragen(welten[1]) == _fragen(welten[0])
    assert _abzug(welten[1]) == _abzug(welten[0])


@pytest.mark.parametrize("aufgabe", ["seite_lesen", "ausgabe_waehlen", "buch_einordnen"])
def test_nach_einem_ausfall_in_jeder_aufgabe_holt_der_naechste_lauf_nach(tmp_path, kasten_vorlage, aufgabe):
    ungestoert, welt = (_welt(tmp_path / n, kasten_vorlage, 4) for n in ("ungestoert", "gestoert"))
    for w in (ungestoert, welt):
        _seiten(w, 6)
    ungestoert.lauf()
    echtes, gesehen, sperre = welt.modell.frage, Counter(), threading.Lock()

    def frage(anfrage):
        with sperre:
            gesehen[anfrage.aufgabe] += 1
            scheitert = anfrage.aufgabe == aufgabe and gesehen[aufgabe] == 3
        if scheitert:
            raise ModellNichtErreichbar("HTTP 429")
        time.sleep(0.01)
        return echtes(anfrage)

    welt.modell.frage = frage
    welt.lauf()
    assert 3 <= gesehen[aufgabe] <= 3 + 3
    if aufgabe == "seite_lesen":
        assert ("wartet", "ki_nicht_erreichbar") in {(z["stand"], z["fehler"]) for z in welt.zeilen("auftraege")}
    beantwortet = len(welt.modell.aufrufe)
    assert sum(_gueltige(welt).values()) == beantwortet
    welt.modell.frage = echtes
    welt.lauf()
    assert set(_gueltige(welt).values()) == {1} and _gueltige(welt) == _gueltige(ungestoert)
    assert _staende(welt) == _staende(ungestoert) == {"verarbeitet"}
    ausgaben = [{e["exemplar"]: (e["ausgabe"], e["status"]) for e in w.zeilen("exemplare")}
                for w in (welt, ungestoert)]
    assert ausgaben[0] == ausgaben[1]
