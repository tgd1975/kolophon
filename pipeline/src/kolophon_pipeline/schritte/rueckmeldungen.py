"""Einträge für den Posteingang: Fotos, Böden, Kästen, Bücher, offene Fragen zum Umstellen und offene
Vormerkungen."""
from kolophon_core.isbn import isbn13
from kolophon_core.umstellhinweis import hinweis

from .. import ausgaben, bestand, ids, zeit
from ..bestand import Bestand
from ..exemplar import Exemplar, standorte
from ..kontext import Kontext
from ..zeilen import platz_aus, standort_aus
from . import angaben, nummern
from .dateien import abgelegte_aufnahmen, abschluesse


def _fotos(k: Kontext, b: Bestand) -> list[tuple]:
    auftraege = {z["bild"]: z for z in k.tabellen.lesen("auftraege")}
    bekannt = {a["aufnahme"]: (a["abgeschlossen"], a["bilder"], a["art"]) for a in b.aufnahmen}
    for datei in abschluesse(k):
        bekannt.setdefault(datei["aufnahme"], (
            zeit.lesen(datei["abgeschlossen"]), [x["bild"] for x in datei["bilder"]],
            datei["art"]))
    abgelegt = set()
    for aufnahme, bilder, wann in abgelegte_aufnahmen(k):
        if aufnahme not in bekannt:
            abgelegt.add(aufnahme)
            bekannt[aufnahme] = (wann, bilder, None)

    soll = []
    for aufnahme, (wann, bilder, art) in sorted(bekannt.items(), key=lambda x: (x[1][0], x[0])):
        for bild in bilder:
            auftrag = auftraege[bild]
            stand, fehler = auftrag["stand"], auftrag["fehler"]
            buecher, meldung = None, None
            if stand == "verarbeitet":
                if art == "buch":
                    buecher = 1
                else:
                    buecher = b.buecher.get(bild, 0)
            elif aufnahme in abgelegt:
                meldung = k.meldung("abgelegt")
            elif fehler:
                meldung = k.meldung(fehler)
            elif auftrag["schritt"] == "aufnahme":
                meldung = k.meldung("bild_fehlt")
            soll.append(("foto", bild, wann, {
                "aufnahme": aufnahme, "bild": bild, "stand": stand, "buecher": buecher,
                "meldung": meldung}))
    return soll


def _zahlen(exemplare: list[Exemplar]) -> dict:
    return {
        "buecher": len(exemplare),
        "unsicher": sum(e.erkennung == "unsicher" for e in exemplare),
        "unlesbar": sum(e.erkennung == "unlesbar" for e in exemplare),
    }


def _boeden_und_kaesten(k: Kontext, b: Bestand) -> list[tuple]:
    zeilen = {z["buchruecken"]: z for z in k.tabellen.lesen("buchruecken")}
    fertig = [a for a in b.aufnahmen
              if a["art"] != "buch" and all(b.fertig[bild] for bild in a["bilder"])]
    boeden, kaesten = [], []
    for a in fertig:
        je_code: dict[str, set[str]] = {}
        luecken: list[dict] = []
        for schluessel, boden in sorted(b.regale.boeden.items()):
            eigene = {f for f in boden.funde if zeilen[f]["aufnahme"] == a["aufnahme"]}
            ohne_fund = not boden.funde and b.standorte[a["aufnahme"]].get("boden") == boden.boden \
                and b.standorte[a["aufnahme"]]["kasten"] == boden.kasten
            if not eigene and not ohne_fund:
                continue
            # Offene Sichtungen sind noch keine Bücher
            je_code.setdefault(boden.boden, set()).update(
                x for f in eigene if (x := b.regale.zuordnung.get(f)) in b.exemplare)
            for art in b.regale.luecken.get(schluessel, ()):
                code = art if art == "anschluss_unsicher" else f"luecke_{art}"
                eintrag = {"boden": boden.boden, "hinweis": k.meldung(code)}
                if eintrag not in luecken:
                    luecken.append(eintrag)
        kasten = b.standorte[a["aufnahme"]]["kasten"]
        alle: set[str] = set()
        for code, exemplare in sorted(je_code.items()):
            alle |= exemplare
            boeden.append(("boden", ids.kennung("boden", a["aufnahme"], code), a["abgeschlossen"], {
                "aufnahme": a["aufnahme"], "kasten": kasten, "boden": code,
                **_zahlen([b.exemplare[x] for x in sorted(exemplare)])}))
        if a["art"] == "kasten":
            kaesten.append(("kasten", a["aufnahme"], a["abgeschlossen"], {
                "aufnahme": a["aufnahme"], "kasten": kasten, "boeden": len(je_code),
                **_zahlen([b.exemplare[x] for x in sorted(alle)]), "luecken": luecken}))
    return boeden + kaesten


def _kandidat(zeile: dict, begruendung: str | None, ausstattung: dict) -> dict:
    """`ausstattung`: je Ausgabe, woran man sie erkennt; Unbekanntes fehlt."""
    return {
        "ausgabe": zeile["ausgabe"], "quelle": zeile["quelle"],
        "katalognummer": angaben.text(zeile["katalognummer"]),
        "autoren": angaben.texte(zeile["autoren"]), "titel": angaben.text(zeile["titel"]),
        "verlag": angaben.text(zeile["verlag"]), "auflage": angaben.text(zeile["auflage"]),
        "erscheinungsjahr": zeile["erscheinungsjahr"], "isbn": zeile["isbn"],
        "sprache": angaben.sprache(zeile["sprache"]), "begruendung": angaben.text(begruendung),
        **ausstattung.get(zeile["ausgabe"], {}),
    }


def _wert(e: Exemplar, feld: str, gelesen: str):
    """Bestätigtes vor dem Gelesenen, Gelesenes vor dem Katalog."""
    bestaetigt = e.stand.get(feld)
    if bestaetigt and bestaetigt.bestaetigt:
        wert = bestaetigt.wert
    else:
        wert = e.gelesen.get(gelesen) or e.wert(feld)
    return "; ".join(wert) if isinstance(wert, (tuple, list)) else wert


def _umstellungen(b: Bestand) -> dict[str, dict]:
    """Je Exemplar der Hinweis `umgestellt`; welches Umstellen er zeigt, sagt `core`."""
    bestaetigt: dict[str, list] = {}
    for x in b.ereignisse:
        if x.empfangen is None:
            continue
        if x.art == "standort_geaendert":
            genannt = [x.daten.get("exemplar")]
        elif x.art == "freigegeben" and isinstance(x.daten.get("exemplare"), list):
            genannt = [y.get("exemplar") for y in x.daten["exemplare"] if isinstance(y, dict)]
        else:
            continue
        for kennung in genannt:
            if isinstance(kennung, str):
                bestaetigt.setdefault(kennung, []).append(x.empfangen)
    je: dict[str, list] = {}
    for z in b.umstellung.zeilen.values():
        if z.umstellung:
            je.setdefault(z.umgestelltes_exemplar, []).append(z)
    ergebnis = {}
    for kennung, zeilen in je.items():
        if not (e := b.exemplare.get(kennung)):
            continue
        z = hinweis(zeilen, kennung, platz_aus(standorte(e)[-1]), bestaetigt.get(kennung, ()))
        if z:
            ergebnis[kennung] = {
                "umstellung": z.umstellung, "von": angaben.standort(standort_aus(z.von)),
                "nach": angaben.standort(standort_aus(z.nach)), "vergleich": z.vergleich,
                "ruecken_bild_vorher": z.ruecken_vorher, "ruecken_bild_nachher": z.ruecken_nachher}
    return ergebnis


def _umstellfragen(b: Bestand) -> list[tuple]:
    soll = []
    for kennung, frage in b.umstellung.fragen.items():
        s = frage.sichtung
        kandidaten = [b.exemplare[n] for n in frage.kandidaten if n in b.exemplare]
        if not kandidaten:
            continue
        soll.append(("umstellfrage", kennung, s.zeit, {
            "grund": frage.grund, "standort": angaben.standort(standort_aus(s.platz)),
            "titel": angaben.text(s.buch.titel), "autor": angaben.text("; ".join(s.buch.autoren)),
            "isbn": isbn13(s.fest), "ruecken_bild": s.ruecken,
            "kandidaten": [
                {"exemplar": e.kennung, "standort": angaben.standort(standorte(e)[-1]),
                 "ruecken_bild": e.ruecken_sha256} for e in kandidaten]}))
    return soll


def _buch(b: Bestand, e: Exemplar, ausstattung: dict, umgestellt: dict) -> tuple:
    w = e.wahl
    begruendung = {w.kandidaten[w.gewaehlt]["ausgabe"]: w.begruendung} if w.gewaehlt is not None else {}
    vorschlaege = []
    if (e.erkennung != "sicher" or w.zu_fragen) and not e.bestaetigt:
        reihenfolge = sorted(range(len(w.kandidaten)), key=lambda i: (i != w.gewaehlt, i))
        vorschlaege = [_kandidat(w.kandidaten[i], begruendung.get(w.kandidaten[i]["ausgabe"]), ausstattung)
                       for i in reihenfolge]
    ausgabe = b.ausgaben.get(e.ausgabe)
    ort = standorte(e)[-1]
    daten = {
        "exemplar": e.kennung, "aufnahme": e.aufnahme, "standort": angaben.standort(ort),
        "erkennung": e.erkennung, "bestaetigt": e.bestaetigt,
        "autor": angaben.text(_wert(e, "autoren", "autor")),
        "titel": angaben.text(_wert(e, "titel", "titel")),
        "verlag": angaben.text(_wert(e, "verlag", "verlag")),
        "sprache": angaben.sprache(e.wert("sprache")),
        "schrift": angaben.schrift(e.wert("schrift")),
        "ausgabe": ausgabe and _kandidat(ausgabe, begruendung.get(e.ausgabe), ausstattung),
        "vorschlaege": vorschlaege, "vorgemerkt": e.vorgemerkt, "ruecken_bild": e.ruecken_sha256,
    }
    # Nur wenn es zutrifft: Sonst bekäme jede gespeicherte Rückmeldung eine neue Nummer
    # Auch bei „sicher“: Solange niemand bestätigt hat, steht die eine Ausgabe zur Wahl. Nennt
    # ein Kandidat die gescannte ISBN, ist die eigene Ausgabe dabei
    gefunden = e.isbn_gescannt is not None and any(z["isbn"] == e.isbn_gescannt for z in w.kandidaten)
    if w.weitere and not e.bestaetigt and not gefunden and (vorschlaege or daten["ausgabe"]):
        daten["mehr_ausgaben"] = True
    if e.kennung in umgestellt:
        daten["umgestellt"] = umgestellt[e.kennung]
    return "buch", e.kennung, e.zeit, daten


def _vormerkungen(b: Bestand) -> list[tuple]:
    """Offene Vormerkungen zu verarbeiteten Bildern, auf denen noch kein Buch gefunden ist."""
    aufnahme_je_bild = {
        bild: a["aufnahme"] for a in b.aufnahmen if all(b.fertig[x] for x in a["bilder"])
        for bild in a["bilder"]
    }
    return [
        ("vormerkung", x.kennung, x.zeitpunkt, {
            "aufnahme": aufnahme_je_bild[bild], "bild": bild, "punkt": x.daten.get("punkt"),
            "art_des_werts": x.daten["art_des_werts"], "grund": angaben.text(x.daten["grund"])})
        for x in b.offene
        if x.art == "vorgemerkt" and (bild := x.daten.get("bild")) in aufnahme_je_bild
        and not b.bild_exemplare.get(bild)
    ]


def lauf(k: Kontext) -> None:
    b = bestand.holen(k)
    soll = _fotos(k, b) + _boeden_und_kaesten(k, b)
    ausstattung = ausgaben.mit_zusammengelegten(
        ausgaben.ausstattungen(k.kataloge.gespeicherte_saetze(), k.konfig.kataloge))
    umgestellt = _umstellungen(b)
    soll += [_buch(b, b.exemplare[n], ausstattung, umgestellt) for n in sorted(b.exemplare)]
    nummern.fortschreiben(k, "rueckmeldungen", soll + _umstellfragen(b) + _vormerkungen(b))
