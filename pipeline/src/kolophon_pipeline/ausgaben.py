"""Welche Ausgaben für ein Exemplar in Frage kommen und welche gewählt ist."""
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, replace

from kolophon_core.ausgabenvergleich import (
    andere_sprache, gleichwertige, leerfelder, passende, verlag_passt, verlag_suchworte, zusammengelegt,
)
from kolophon_core.ausstattung import einband, hoehe_cm, seiten
from kolophon_core.bandvergleich import anderer_band
from kolophon_core.suchfassungen import derselbe_titel

from . import ids
from .kataloge.basis import NICHT_IN_DER_TABELLE, NUR_FUER_DIE_WAHL, Suche, satz


@dataclass(frozen=True)
class Wahl:
    # Zeilen aus `ausgaben`, wie der Katalog sie reiht; bringen zwei Suchen welche, siehe `_gereiht`
    kandidaten: tuple[dict, ...] = ()
    gewaehlt: int | None = None
    begruendung: str | None = None
    katalogantworten: tuple[str, ...] = ()  # je Kandidat die Antwort, aus der er stammt
    # Mindestens ein Kandidat kam erst aus einer weiteren Fassung der Suche, oder die eingeengte Suche
    # fand nur, was weder Verlag noch Jahr sichtbar nennt: Dann bestätigt keiner die Lesung
    locker: bool = False
    # Wie weit die Kataloge sind: keine_suche (weder Titel noch ISBN), keine_quelle (keiner für
    # die Sprache), offen (angefragt oder gescheitert), beantwortet
    abfrage: str = "keine_suche"
    weitere: bool = False  # der Katalog nennt mehr Treffer als die `kandidaten`
    # Es gibt Treffer, aber keinen bestimmten: Ein Mensch wählt, auch bei sicher gelesenem Buch
    zu_fragen: bool = False
    zusammengelegt: bool = False  # mindestens ein Kandidat steht für mehrere Sätze


def zeile(saetze: dict) -> dict:
    """Die Kennung folgt aus Quelle und Katalognummer, sonst aus dem Inhalt."""
    nummer = saetze["katalognummer"] or ids.sha256(ids.kanonisch(saetze))
    return {"ausgabe": ids.kennung("ausgabe", saetze["quelle"], nummer), **saetze}


def _spalten(roh: dict) -> dict:
    """Ein Katalogsatz ohne das, was nicht in die Tabelle geht."""
    return {n: w for n, w in roh.items() if n not in NICHT_IN_DER_TABELLE}


def ausstattungen(saetze: Iterable[dict], kataloge: Mapping) -> dict[str, dict]:
    """Je Ausgabe, woran man sie erkennt: `einband`, `seiten`, `hoehe_cm`, nur was bekannt ist.

    Alle Antworten über denselben Katalogsatz zählen zusammen; widersprechen sie sich, bleibt das
    Feld leer. `kataloge`: config/kataloge.toml mit den Wörtern für den Einband je Katalog.
    """
    je: dict[str, tuple[str, dict[str, list[str]]]] = {}
    for roh in saetze:
        if stellen := roh.get("ausstattung"):
            z = zeile(_spalten(roh))
            _, alle = je.setdefault(z["ausgabe"], (z["quelle"], {}))
            for name, werte in stellen.items():
                alle.setdefault(name, []).extend(werte)
    ergebnis = {}
    for ausgabe, (quelle, alle) in je.items():
        bekannt = {
            "einband": einband(alle.get("einband", ()), kataloge[quelle].get("einband", {})),
            "seiten": seiten(alle.get("umfang", ())),
            "hoehe_cm": hoehe_cm(alle.get("masse", ())),
        }
        ergebnis[ausgabe] = {n: w for n, w in bekannt.items() if w is not None}
    return ergebnis


def mit_zusammengelegten(je: Mapping[str, dict]) -> dict[str, dict]:
    """`ausstattungen` auch für zusammengelegte Einträge: Sie sehen aus wie der Satz, aus dem sie sind."""
    ergebnis = dict(je)
    for ausgabe, werte in je.items():
        for leer in leerfelder():
            ergebnis[_kennung_mit_leeren(ausgabe, leer)] = werte
    return ergebnis


def _kennung_mit_leeren(ausgabe: str, leer: tuple[str, ...]) -> str:
    return ids.kennung("ausgabe", ausgabe, *leer)


def _mit_leeren(z: dict, leer: tuple[str, ...]) -> dict:
    """Die Zeile eines zusammengelegten Eintrags: eine eigene, damit die des Satzes unberührt bleibt."""
    if not leer:
        return z
    return z | dict.fromkeys(leer) | {"ausgabe": _kennung_mit_leeren(z["ausgabe"], leer)}


def nachschlagen(gesucht: set[str], saetze: Iterable[dict]) -> dict[str, dict]:
    """Die Zeilen zu diesen Kennungen aus gespeicherten Katalogsätzen, auch zusammengelegte Einträge."""
    je: dict[str, list[dict]] = {}
    for roh in saetze:
        z = zeile(_spalten(roh))
        for leer in ((), *leerfelder()):
            eintrag = _mit_leeren(z, leer)
            if eintrag["ausgabe"] in gesucht:
                je.setdefault(eintrag["ausgabe"], []).append(eintrag)
    # Nennen mehrere Antworten denselben Satz verschieden, gilt der vollständigste, gleich in welcher
    # Reihenfolge die Antworten gespeichert sind
    return {n: min(alle, key=lambda z: (-sum(map(bool, z.values())), ids.kanonisch(z)))
            for n, alle in je.items()}


def von_hand(exemplar: str, werte: dict) -> dict:
    """Die eigene Ausgabe eines korrigierten Exemplars."""
    felder = {n: v for n, v in werte.items() if n not in ("isbn", "originalschreibweise", "umschrift")}
    ergebnis = satz("hand", None, **felder, isbns=[werte["isbn"]] if werte.get("isbn") else [])
    ergebnis["reihe_baende"] = werte.get("reihe_baende")
    return {"ausgabe": ids.kennung("ausgabe", "hand", exemplar), **ergebnis}


def _kurz(wert, zeichen: int):
    return wert[:zeichen] if isinstance(wert, str) else wert


def _unterscheidendes(z: dict, zusatz: Mapping) -> dict:
    """Was gleichnamige Ausgaben unterscheidet: Untertitel, die Zählung des Werks und die Nummer in
    der Reihe."""
    band = ", ".join([*zusatz.get("bandzaehlung", ()), *zusatz.get("teiltitel", ())])
    reihe = " ; ".join(filter(None, (z["reihe"], z["band"])))
    untertitel = ", ".join(zusatz.get("untertitel", ()))
    return {n: w for n, w in (("untertitel", untertitel), ("band", band), ("reihe", reihe)) if w}


def _auswahltext(buch: dict, kandidaten: tuple[dict, ...], grenzen: Mapping,
                 zusaetze: list[dict] | None = None) -> str:
    """Gekürzt, damit auch die längsten Angaben unter der Token-Grenze für die Wahl bleiben.

    `grenzen`: `aufgaben.ausgabe_waehlen` aus config/ki.toml. `zusaetze`: je Kandidat, was nur die
    Wahl braucht; nur nach einer lockeren Suche, sonst bleibt der Text Zeichen für Zeichen gleich.
    """
    zeichen = grenzen["zeichen_hoechstens"]
    ausgaben = []
    for platz, z in enumerate(kandidaten):
        eintrag = {n: _kurz(z[n], zeichen.get(n, zeichen["sonst"])) for n in (
            "autoren", "titel", "verlag", "auflage", "erscheinungsjahr", "isbn", "sprache")}
        eintrag["autoren"] = [
            _kurz(a, zeichen["autoren"]) for a in z["autoren"][:grenzen["autoren_je_ausgabe_hoechstens"]]]
        if zusaetze is not None:
            mehr = _unterscheidendes(z, zusaetze[platz])
            eintrag |= {n: _kurz(w, zeichen.get(n, zeichen["sonst"])) for n, w in mehr.items()}
        ausgaben.append(eintrag)
    return ids.kanonisch(
        {"buch": {n: _kurz(w, zeichen.get(n, zeichen["sonst"])) for n, w in buch.items()},
         "ausgaben": ausgaben})


def _ausgaben(treffer) -> dict[str, tuple[dict, dict, str]]:
    """Je Ausgabe ohne Doppelte: die Zeile für `ausgaben`, was nur die Wahl braucht, und die Antwort."""
    je = {}
    for roh in treffer.saetze:
        z = zeile(_spalten(roh))
        zusatz = {n: roh[n] for n in NUR_FUER_DIE_WAHL if n in roh}
        if umfang := seiten(roh.get("ausstattung", {}).get("umfang", ())):
            zusatz["seiten"] = umfang
        je[z["ausgabe"]] = z, zusatz, treffer.katalogantwort
    return je


def _gereiht(bisher: list, neu: list, passt: Callable, plaetze: int) -> list:
    """Zuerst die neuen, die den gelesenen Titel nennen, dann die bisherigen, dann der Rest.

    Nennt ihn keiner der neuen, bleibt dem ersten von ihnen unter den `plaetze`n trotzdem einer.
    """
    passende = [a for a in neu if passt(a[0])]
    rest = [a for a in neu if not passt(a[0])]
    if passende:
        return passende + bisher + rest
    return bisher[:plaetze - 1] + rest[:1] + bisher[plaetze - 1:] + rest[1:]


def _je_einmal(gelesen: Mapping, reihe: list) -> list:
    """Jede ISBN nur einmal: An mehreren Sätzen derselben Ausgabe scheitert die Wahl. Worin sie sich
    widersprechen, bleibt leer; so ein Eintrag bekommt eine eigene Kennung, der Satz bleibt unberührt."""
    ergebnis = []
    for platz, leer in zusammengelegt(gelesen, [z | zusatz for z, zusatz, _ in reihe]):
        z, zusatz, antwort = reihe[platz]
        ergebnis.append((_mit_leeren(z, leer), zusatz, antwort))
    return ergebnis


def _ohne_jahr(kataloge, hole: Callable, sprache: str | None, suchen: list[Suche],
               bekannt: set[str]) -> tuple[list, bool, bool]:
    """Dieselben Suchen ohne das Jahr: die neuen Ausgaben, ob alle Kataloge geantwortet haben und ob
    sie mehr Treffer nennen."""
    neu, vollstaendig, weitere = {}, True, False
    for suche in suchen:
        treffer, alle = kataloge.suchen(replace(suche, jahr=None), sprache, hole)
        vollstaendig = vollstaendig and alle
        if treffer is not None:
            neu |= {a: v for a, v in _ausgaben(treffer).items() if a not in bekannt}
            weitere = weitere or treffer.weitere
    return list(neu.values()), vollstaendig, weitere


def bestimmen(kataloge, hole: Callable, waehle: Callable, *, titel: str | None, autor: str | None,
              verlag: str | None, sprache: str | None, isbn: str | None,
              grenzen: Mapping, isbn_herkunft: str = "gescannten ISBN", jahr: int | None = None,
              auflage: str | None = None) -> Wahl:
    """Mit ISBN zuerst nach ihr, sonst nach Titel und Autor; das Modell wählt nur aus der Liste.

    Ohne ISBN engt das gelesene Jahr die Suche nach dem Titel ein, ohne Jahr der Verlag; findet das
    nichts, folgt sie ohne beides. Nennt kein Treffer der Jahressuche den gelesenen Verlag, wird auch
    ohne Jahr gesucht; steht er dort, wählt ein Mensch aus beiden. Unter den Treffern entscheidet das
    Gelesene (`core`, `ausgabenvergleich`): Wählt das Modell gegen den Vergleich oder lässt er
    mehrere Ausgaben übrig, ist nichts gewählt.

    Mehrere Sätze mit derselben ISBN, etwa Auflagen eines Taschenbuchs, stehen nur einmal zur Wahl.

    Findet die genaue Suche nach Titel und Autor nichts, folgen lockerere Fassungen. Nennt dann
    noch kein Treffer den gelesenen Titel aus zwei deutschen Wörtern, werden sie auch als eines
    gesucht, und was das Neues bringt, steht mit zur Wahl. Das Modell sieht immer alles Gelesene.

    `hole` fragt die Kataloge oder liefert Gespeichertes, `waehle(eingabe, text, anzahl)` ebenso
    für das Modell.
    """
    if not (isbn or titel):
        return Wahl()
    ordnung = kataloge.sprache_fuer(sprache, isbn)
    if not kataloge.quellen(ordnung):
        return Wahl(abfrage="keine_quelle")
    treffer, vollstaendig, nach_isbn, fassung, zweite = None, True, False, None, None
    # Mit ISBN bleibt alles, wie es ohne Jahr, Verlag und Auflage ist
    eng = {} if isbn else {"jahr": jahr, "verlag": verlag_suchworte(verlag)}
    if isbn:
        treffer, vollstaendig = kataloge.suchen(Suche(isbn=isbn), ordnung, hole)
        nach_isbn = bool(treffer and treffer.saetze)
    if not nach_isbn and titel:
        suche = Suche(titel=titel, autor=autor, **eng)
        treffer, auch = kataloge.suchen(suche, ordnung, hole)
        vollstaendig = vollstaendig and auch
        verbraucht = 0
        for lockerer in kataloge.fassungen(titel, autor):
            # Nur wenn alle geantwortet haben und nichts da ist; sonst beim nächsten Lauf
            if not vollstaendig or treffer.saetze:
                break
            verbraucht += 1
            suche = replace(lockerer, **eng)
            treffer, vollstaendig = kataloge.suchen(suche, ordnung, hole)
            if treffer and treffer.saetze:
                fassung = lockerer

        def passt(satz: dict) -> bool:
            return derselbe_titel(titel, autor, satz["titel"], satz["autoren"])

        # Am Rücken steht ein zusammengesetztes Wort oft auf zwei Zeilen
        eines = kataloge.zusammengeschrieben(titel, autor, sprache, verbraucht)
        if eines and vollstaendig and not any(map(passt, treffer.saetze)):
            zusammen = replace(eines, **eng)
            zweite, vollstaendig = kataloge.suchen(zusammen, ordnung, hole)
    if treffer is None:
        return Wahl(abfrage="beantwortet" if vollstaendig else "offen")
    je, weitere = _ausgaben(treffer), treffer.weitere
    # Nur was neu ist: Wiederholt die zweite Suche bloß Bekanntes, bleibt alles wie ohne sie
    neu = {a: v for a, v in _ausgaben(zweite).items() if a not in je} if zweite else {}
    reihe = list(je.values())
    # Mehr als aus einer Suche sieht das Modell nie: Sonst reicht die Token-Grenze nicht
    hoechstens = kataloge.konfig["treffer_hoechstens"]
    if neu:
        fassung = eines
        reihe = _gereiht(reihe, list(neu.values()), passt, hoechstens)
        weitere = weitere or zweite.weitere or len(reihe) > hoechstens
        reihe = reihe[:hoechstens]
    # Das Jahr kann falsch gelesen sein: Nennt kein Treffer der Jahressuche den gelesenen Verlag, wird
    # auch ohne Jahr gesucht
    anderswo, steht_aus = False, False
    eingeengt = treffer.eingeengt or bool(neu) and zweite.eingeengt
    if eingeengt and eng.get("jahr") and eng.get("verlag") and not any(
            verlag_passt(verlag, z) for z, _, _ in reihe):
        dazu, alle, mehr = _ohne_jahr(
            kataloge, hole, ordnung, [suche, *([zusammen] if neu else [])], {z["ausgabe"] for z, _, _ in reihe})
        vollstaendig = vollstaendig and alle
        mit_verlag = [v for v in dazu if verlag_passt(verlag, v[0])]
        if mit_verlag:
            anderswo = True
            # Aus beiden Listen steht etwas zur Wahl
            reihe = [*mit_verlag[:hoechstens - 1], *reihe, *(v for v in dazu if v not in mit_verlag),
                     *mit_verlag[hoechstens - 1:]]
            weitere = weitere or mehr
        else:
            steht_aus = not alle
    abfrage = "beantwortet" if vollstaendig else "offen"
    if not (reihe or vollstaendig):
        return Wahl(abfrage=abfrage)
    gelesen = {"titel": titel, "autor": autor, "sprache": sprache, "verlag": verlag,
               "auflage": auflage, "jahr": jahr}
    saetze = len(reihe)
    reihe = _je_einmal(gelesen, reihe)
    zusammen_gelegt = len(reihe) < saetze
    if anderswo:
        weitere = weitere or len(reihe) > hoechstens
        reihe = reihe[:hoechstens]
    kandidaten = tuple(z for z, _, _ in reihe)
    zusaetze = [zusatz for _, zusatz, _ in reihe]
    # Ist ein Verlag gelesen, belegt nur er die eingeengte Suche, sonst das Jahr
    unbelegt = treffer.eingeengt and not any(
        verlag_passt(verlag, k) if verlag_suchworte(verlag) else jahr and k["erscheinungsjahr"] == jahr
        for k in kandidaten)
    wahl = dict(kandidaten=kandidaten, katalogantworten=tuple(antwort for _, _, antwort in reihe),
                abfrage=abfrage, locker=fassung is not None or unbelegt, weitere=weitere,
                zusammengelegt=zusammen_gelegt)
    if not kandidaten:
        return Wahl(**wahl)
    if nach_isbn and len(kandidaten) == 1 and kandidaten[0]["isbn"] == isbn:
        return Wahl(**wahl, gewaehlt=0, begruendung=f"Einziger Treffer zur {isbn_herkunft}")
    if anderswo:
        return Wahl(**wahl, zu_fragen=True)
    if steht_aus:
        return Wahl(**wahl)  # Erst wenn auch die Suche ohne Jahr beantwortet ist
    buch = {"titel": titel, "autor": autor, "verlag": verlag, "sprache": sprache, "isbn": isbn}
    # Nur was gelesen ist: Sonst bleibt der Text Zeichen für Zeichen gleich
    merkmale = {} if isbn else {"erscheinungsjahr": jahr, "auflage": auflage}
    buch |= {n: w for n, w in merkmale.items() if w}
    text = _auswahltext(buch, kandidaten, grenzen, zusaetze if fassung else None)
    antwort = waehle(ids.sha256(text), text, len(kandidaten))
    if antwort is None:
        return Wahl(**wahl)
    index, begruendung = antwort.daten["index"], antwort.daten["begruendung"]
    if fassung and index is not None and anderer_band(titel, kandidaten[index] | zusaetze[index]):
        index = begruendung = None  # Ein anderer Band als gelesen gilt nie als bestimmt
    if not isbn and index is not None:
        ganz = [k | zusatz for k, zusatz in zip(kandidaten, zusaetze)]
        # Nie gegen das Gelesene und nie zwischen Ausgaben, die es nicht unterscheidet. Eine Übersetzung
        # ist ein anderes Buch, auch wenn keine Ausgabe in der gelesenen Sprache dabei ist
        if (index not in passende(gelesen, ganz) or andere_sprache(gelesen, ganz[index])
                or gleichwertige(gelesen, ganz, index)):
            index = begruendung = None
    # Auch wenn das Modell selbst keine nennt: Der Mensch bekommt die Treffer
    return Wahl(**wahl, gewaehlt=index, begruendung=begruendung, zu_fragen=index is None)
