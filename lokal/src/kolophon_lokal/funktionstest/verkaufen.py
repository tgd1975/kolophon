"""Vom Barcode zur ISBN-Liste, die Vormerkung, der zweite Lauf und die zweite Sammlung."""
from collections import Counter

from ..regalbilder import BILD_BREITE, BILD_HOEHE, lade_kasten
from . import daten, stand
from .ablauf import Test

_NEU_BESTAETIGT = "Bestätigter Titel"
WERT = {"art_des_werts": "persoenlich", "grund": None}


def _ort(eintrag: dict) -> dict:
    return {n: eintrag["standort"][n] for n in ("raum", "kasten", "boden")}


def _ausgabe(t: Test, exemplar: str) -> str:
    aenderungen = t.apps[daten.SAMMLUNG].alle("/v1/changes", "eintraege", "naechste", "since")
    return [a["daten"] for a in aenderungen
            if (a["art"], a["kennung"]) == ("exemplar", exemplar)][-1]["ausgabe"]


def _angenommen(t: Test, kriterium: str, ereignisse: list) -> None:
    app = t.apps[daten.SAMMLUNG]
    t.gemerkt.setdefault("ereignisse", []).extend(ereignisse)
    ergebnisse = app.sende(ereignisse)
    t.pruefung.ist(kriterium, all(e == ("angenommen", None) for e in ergebnisse),
                   f"Ereignisse angenommen: {ergebnisse}")


def barcode_und_korrektur(t: Test) -> None:
    t.melde("Barcodes scannen, korrigieren, bestätigen, freigeben")
    app, p = t.apps[daten.SAMMLUNG], t.pruefung
    buecher = app.vorschlaege()
    (buch,) = [e for e in buecher.values() if e["isbn"] == daten.ISBN]
    p.ist("isbn", buch["isbn_aus_scan"], "der Barcode des einzelnen Buchs ist angekommen")
    mal = Counter(e["titel"] for e in buecher.values())
    frei = sorted(
        (e for e in buecher.values()
         if e["titel"] and mal[e["titel"]] == 1 and e["weg"] == "verkaufen" and e["isbn"]
         and not e["isbn_aus_scan"] and e["standort"]["kasten"] == "K01"),
        key=lambda e: (e["standort"]["boden"], e["standort"]["position"]))
    if not p.ist("isbn", len(frei) >= 12, f"genug Bücher mit Verkaufsweg: {len(frei)}"):
        raise RuntimeError("Zu wenige Bücher für den Test.")
    # Fürs Vormerken am Bild: ein Buch, das ganz auf dem ersten Foto des zweiten Bodens steht
    kasten = lade_kasten(t.ordner / "kasten-a")
    platz = next(i for i, b in enumerate(kasten) if b["boden"] == 2)
    je_titel = {e["titel"]: e for e in frei}
    ruecken = next(r for r in kasten[platz]["ruecken"]
                   if not r["angeschnitten"] and r["titel"] in je_titel)
    am_bild = je_titel[ruecken["titel"]]
    scan1, scan2, weg, am_ort, korrigiert = [e for e in frei if e != am_bild][:5]
    links, oben, rechts, unten = ruecken["rahmen"]
    punkt = {"x": (links + rechts) / 2 / BILD_BREITE, "y": (oben + unten) / 2 / BILD_HOEHE}
    bild = t.aufnahmen[daten.SAMMLUNG][0].bilder[platz]

    scans = [scan1, scan2, weg]
    _angenommen(t, "isbn", [
        *(app.ereignis("isbn_gescannt", {"exemplar": e["exemplar"], "isbn": e["isbn"]})
          for e in scans),
        app.ereignis("isbn_gescannt", {"isbn": am_ort["isbn"], "standort": _ort(am_ort)}),
        app.ereignis("angabe_korrigiert", {"exemplar": korrigiert["exemplar"], "feld": "titel",
                                           "wert": _NEU_BESTAETIGT}),
        app.ereignis("ausgabe_bestaetigt", {"exemplar": scan2["exemplar"],
                                            "ausgabe": _ausgabe(t, scan2["exemplar"])}),
        app.ereignis("freigegeben", {
            "kasten": "K01", "boden": scan1["standort"]["boden"],
            "exemplare": [{"exemplar": scan1["exemplar"], "ausgabe": None}]}),
    ])
    t.gemerkt.update(buch=buch, scan1=scan1, scan2=scan2, weg=weg, am_ort=am_ort, am_bild=am_bild,
                     korrigiert=korrigiert, punkt=punkt, bild=bild, anzahl=len(buecher))


def isbn_liste(t: Test) -> None:
    app, p, m = t.apps[daten.SAMMLUNG], t.pruefung, t.gemerkt
    soll = {m[n]["exemplar"]: m[n]["isbn"] for n in ("buch", "scan1", "scan2", "weg", "am_ort")}
    ist = {e: z["isbn"] for e, z in app.listen().items()}
    p.ist("isbn", ist == soll, f"genau die gescannten Bücher stehen in der ISBN-Liste: "
                               f"{len(ist)} von {len(soll)}")
    buecher = app.vorschlaege()
    p.ist("isbn", len(buecher) == m["anzahl"], "kein Scan legt ein zweites Buch an")
    p.ist("zweiter_lauf", buecher[m["korrigiert"]["exemplar"]]["titel"] == _NEU_BESTAETIGT,
          "die Korrektur wirkt")
    p.fertig("isbn")


def vormerken(t: Test) -> None:
    t.melde("Zwei Bücher vormerken, eines davon am Foto")
    app, p, m = t.apps[daten.SAMMLUNG], t.pruefung, t.gemerkt
    weg, am_bild = m["weg"]["exemplar"], m["am_bild"]["exemplar"]

    def senden():
        _angenommen(t, "vorgemerkt", [
            app.ereignis("vorgemerkt", {"exemplar": weg, **WERT}),
            app.ereignis("vorgemerkt", {"bild": m["bild"], "punkt": m["punkt"], **WERT}),
            app.ereignis("isbn_gescannt", {"exemplar": am_bild, "isbn": m["am_bild"]["isbn"]}),
        ])
        p.ist("vorgemerkt", weg not in app.listen(),
              "schon vor dem Lauf steht das vorgemerkte Buch in keiner Liste")

    t.laeufe_gut("vorgemerkt", t.nach_dem_anstoss(senden), "Vormerken")


def pakete(t: Test) -> None:
    app, p, m = t.apps[daten.SAMMLUNG], t.pruefung, t.gemerkt
    gesperrt = {m["weg"]["exemplar"], m["am_bild"]["exemplar"]}
    ins_paket = m["scan1"]["exemplar"]

    def senden():
        ereignisse = [app.ereignis("paket_zugeordnet", {"exemplar": e, "paket": "P1"})
                      for e in (*sorted(gesperrt), ins_paket)]
        t.gemerkt["ereignisse"].extend(ereignisse)
        t.gemerkt["abgelehnt"] = {e["kennung"] for e in ereignisse[:len(gesperrt)]}
        ergebnisse = app.sende(ereignisse)
        p.ist("vorgemerkt", ergebnisse == [("abgelehnt", "vorgemerkt")] * 2 + [("angenommen", None)],
              f"kein vorgemerktes Buch kommt in ein Paket: {ergebnisse}")

    t.laeufe_gut("vorgemerkt", t.nach_dem_anstoss(senden), "Paket")
    liste = app.listen()
    p.ist("vorgemerkt", not gesperrt & liste.keys(), "in keiner ISBN-Liste")
    p.ist("vorgemerkt", liste.get(ins_paket, {}).get("paket") == "P1" and len(liste) == 4,
          f"die übrigen vier stehen weiter darin: {len(liste)}")
    buecher = app.vorschlaege()
    for exemplar in gesperrt:
        eintrag = buecher[exemplar]
        p.ist("vorgemerkt", eintrag["zurueckgehalten"] and eintrag["weg"] is None,
              "bei den Vorschlägen zurückgehalten und ohne Verkaufsweg")
    besondere = {b["exemplar"] for b in app.hole("/v1/verkauf/besondere")["buecher"]}
    p.ist("vorgemerkt", gesperrt <= besondere, "beide stehen bei den besonderen Büchern")
    tabellen = stand.tabellen(t.spark, t.umgebung.e.katalog, daten.SAMMLUNG)
    for name in ("isbn_listen", "pakete"):
        p.ist("vorgemerkt", not any(e in z for z in tabellen[name] for e in gesperrt),
              f"Tabelle {name}: kein vorgemerktes Buch")
    p.ist("vorgemerkt", len(tabellen["pakete"]) == 1, "im Paket liegt nur das freie Buch")
    p.fertig("vorgemerkt")


def zweiter_lauf(t: Test) -> None:
    t.melde("Alles noch einmal senden: Der zweite Lauf darf nichts ändern")
    app, p = t.apps[daten.SAMMLUNG], t.pruefung
    vorher = t.abbild(daten.SAMMLUNG)

    def senden():
        ergebnisse = app.sende(t.gemerkt["ereignisse"])
        soll = [("abgelehnt", "vorgemerkt") if e["kennung"] in t.gemerkt["abgelehnt"]
                else ("bekannt", None) for e in t.gemerkt["ereignisse"]]
        p.ist("zweiter_lauf", len(t.gemerkt["abgelehnt"]) == 2 and ergebnisse == soll,
              f"nur die zwei Paket-Ereignisse abgelehnt, alles andere bekannt: {ergebnisse}")
        for aufnahme in t.aufnahmen[daten.SAMMLUNG]:
            p.ist("zweiter_lauf", app.abschliessen(aufnahme) == 200, "Abschluss wiederholt: 200")

    laeufe = t.nach_dem_anstoss(senden)
    t.laeufe_gut("zweiter_lauf", laeufe, "zweiter Lauf")
    p.ist("zweiter_lauf", all(x["modell"] == 0 and x["kataloge"] == 0 for x in laeufe),
          "er fragt weder Modell noch Kataloge")
    nachher = t.abbild(daten.SAMMLUNG)
    t.gleich("zweiter_lauf", vorher, nachher, "nach dem zweiten Lauf")
    titel = nachher["antworten"]["vorschlaege"][t.gemerkt["korrigiert"]["exemplar"]]["titel"]
    p.ist("zweiter_lauf", titel == _NEU_BESTAETIGT, "die bestätigte Korrektur bleibt")
    p.fertig("zweiter_lauf")
    t.gemerkt["abbild"] = nachher


def zweite_pruefen(t: Test) -> None:
    p = t.pruefung
    nachher = t.abbild(daten.ZWEITE)
    t.gleich("zweite", t.gemerkt["zweite"], nachher, "die zweite Sammlung")
    soll = daten.buecher(lade_kasten(t.ordner / "kasten-b"))
    ist = len(nachher["antworten"]["vorschlaege"])
    p.ist("zweite", soll > 0 and ist == soll, f"sie hat ihre Bücher: {ist} von {soll}")
    (eigene,) = t.aufnahmen[daten.ZWEITE]
    fremd = {eigene.nummer, *eigene.bilder, *eigene.summen, *nachher["antworten"]["vorschlaege"]}
    erste = repr(t.gemerkt["abbild"])
    p.ist("zweite", not any(k in erste for k in fremd), "nichts von ihr steht in der ersten")
    andere = {k for a in t.aufnahmen[daten.SAMMLUNG] for k in (a.nummer, *a.bilder, *a.summen)}
    andere |= set(t.gemerkt["abbild"]["antworten"]["vorschlaege"])
    p.ist("zweite", not any(k in repr(nachher) for k in andere), "nichts der ersten steht in ihr")
    app = t.apps[daten.SAMMLUNG]
    p.ist("zweite", app.anfrage("GET", f"/v1/captures/{eigene.nummer}")[0] == 404,
          "mit dem Schlüssel der ersten: ihre Aufnahme gibt es nicht")
    p.ist("zweite", app.roh("GET", f"/v1/images/{eigene.summen[0]}")[0] == 404,
          "und ihr Foto auch nicht")
