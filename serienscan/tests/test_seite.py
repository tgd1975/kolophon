"""Das Formular des Regalplans und die Wege auf der Seite, mit node und nachgebauten Elementen."""
import json
import shutil
import subprocess

import pytest
from nachgestellt import regal, regalkasten
from test_auswahl import SEITE

from kolophon_serienscan import anzeige, plan

pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="node fehlt")

# Gerade so viel Seite, wie regal.js und die ausgeführten Stücke aus seite.js brauchen
_BUEHNE = """
const fs = require("fs");
const [quelle, seite, eingabe] = process.argv.slice(1);
const daten = JSON.parse(eingabe);
const finde = (el, passt) => {
  for (const k of el.kinder || []) {
    if (typeof k !== "object") continue;
    if (passt(k)) return k;
    const tiefer = finde(k, passt);
    if (tiefer) return tiefer;
  }
  return null;
};
const alle = (el, passt) => (el.kinder || []).filter((k) => typeof k === "object")
  .flatMap((k) => [...(passt(k) ? [k] : []), ...alle(k, passt)]);
const texte = (el) => typeof el !== "object" ? String(el)
  : el.textContent ?? (el.kinder || []).map(texte).join("");
function neu(art, eigenschaften = {}, ...kinder) {
  const el = { art, kinder: [], hoerer: {}, style: {}, ...eigenschaften };
  el.append = (...x) => el.kinder.push(...x.filter((k) => k !== null && k !== undefined));
  el.replaceChildren = (...x) => { el.kinder = []; el.append(...x); };
  el.addEventListener = (was, tu) => { el.hoerer[was] = tu; };
  el.setAttribute = (name, wert) => { el[name] = wert; };
  el.querySelector = (gesucht) => finde(el, (k) => k.art === gesucht);
  el.append(...kinder);
  return el;
}
const orte = {};
const $ = (id) => (orte[id] ||= neu("div"));

const anfragen = [];
let antworten = [];  // je Anfrage eine Antwort; null: sie bleibt offen, bis `antworte` kommt
const offene = [];
const fetch = (pfad, mehr) => new Promise((gut, schlecht) => {
  anfragen.push([pfad, JSON.parse(mehr.body)]);
  const a = antworten.length ? antworten.shift() : { ok: true };
  const liefere = (x) => x === "netz" ? schlecht(new Error("netz"))
    : gut({ ok: x.ok, json: async () => x.inhalt || {} });
  if (a) liefere(a); else offene.push(liefere);
});
const antworte = (x) => offene.shift()(x);
const ruhe = () => new Promise((r) => setTimeout(r, 5));

const R = new Function("neu", "$", "document", "window", "fetch", "buecherText", "hefteText",
  fs.readFileSync(quelle, "utf8") + `; return { oeffneEditor, speichereRegal, regalZeichnung,
    schliesseEditor, editor: () => editor };`)(
  neu, $, { activeElement: null }, { scrollTo() {} }, fetch,
  (n) => `${n} Bücher`, (n) => `${n} ${n === 1 ? "Heft" : "Hefte"} ohne ISBN`);

const form = () => $("editor");
const knopf = (name) => finde(form(), (k) => k.art === "button" && (k.id === name || texte(k) === name));
const druecke = (name) => {
  const k = knopf(name);
  if (!k) throw new Error("kein Knopf: " + name);
  if (!k.disabled) k.hoerer.click();
};
const feld = (id) => finde(form(), (k) => k.id === id);
const waehle = (id, wert) => { const f = feld(id); f.value = wert; f.hoerer.change(); };
const hake = (id, an) => { const f = feld(id); f.checked = an; f.hoerer.change(); };
const meldungen = () => alle(form(), (k) => (k.className || "") === "warnung").map(texte);
const vorschau = () => alle(finde(form(), (k) => k.className === "zeichnung"), (k) => k.className === "schrank")
  .map((s) => ({ name: texte(s.kinder[0].kinder[0]).replace("Kasten ", ""),
                 faecher: alle(s, (k) => (k.className || "").startsWith("fach")).map((f) => texte(f.kinder[0])) }));
const entwurf = () => R.editor().kaesten.map((k) => ({
  kasten: k.kasten, buchstabe: k.buchstabe, spalte: k.spalte, ebene: k.ebene, aufsatz: k.aufsatz,
  faecher: [...k.faecher] }));
const oeffne = (n) => {
  R.oeffneEditor(daten.stand, n === undefined ? null : daten.stand.regale[n]);
  R.editor().zimmer ||= "Zimmer 1";
};
"""


def auf_der_buehne(programm: str, daten: dict | None = None):
    voll = f"{_BUEHNE}\n(async () => {{\n{programm}\n}})();"
    lauf = subprocess.run(
        ["node", "-e", voll, str(SEITE / "regal.js"), str(SEITE / "seite.js"), json.dumps(daten or {})],
        capture_output=True, text=True)
    assert lauf.returncode == 0, lauf.stderr
    return json.loads(lauf.stdout)


def stand(*regale, je: dict | None = None, belegung: dict | None = None, weitere: dict | None = None) -> dict:
    """Was `/api/stand` dem Formular gibt. `je`: früher Vergebenes, `weitere`: Kästen ohne Regal."""
    je = {k: set(v) for k, v in (je or {}).items()}
    for r in regale:
        for k in r["kaesten"]:
            je.setdefault(k["kasten"], set()).update(f["boden"] for f in k["faecher"])
    for kasten, boeden in (weitere or {}).items():
        je.setdefault(kasten, set()).update(boeden)
    codes = dict.fromkeys([k["kasten"] for r in regale for k in r["kaesten"]] + list(weitere or {}))
    leer = {"zweifel": {}, "hefte": {}, "ohne_scan": {}}
    return {
        "sammlung": {"kennung": "probe"},
        "regale": [anzeige.regal(r, {}, leer) for r in regale],
        "vergeben": {k: sorted(v) for k, v in je.items()},
        "bekannte_kaesten": [anzeige.bekannter_kasten(
            c, regale, plan.bekannte_boeden(c, list(regale), je), belegung or {}) for c in codes],
        "orte": {"wohnungen": ["Wohnung 1"], "zimmer": [["Wohnung 1", "Zimmer 1"]]},
    }


def plaetze(kaesten: list[dict]) -> list[tuple]:
    return [(k["buchstabe"], k["spalte"], k["ebene"]) for k in kaesten]


@pytest.mark.parametrize("kaesten", [
    # B steht jetzt in einem anderen Regal: C schwebt, darunter bleibt die Spalte frei
    [("A", 1, 1), ("C", 2, 2), ("D", 3, 1)],
    [("C", 1, 2), ("E", 1, 3), ("D", 2, 1)],
    [("A", 1, 1), ("D", 3, 1)],
    [("D", 2, 1), ("A", 1, 1), ("B", 1, 2)],
])
def test_oeffnen_und_speichern_laesst_jeden_platz(kaesten):
    r = regal(1, *[regalkasten(f"R1-{b}", b, spalte, ebene) for b, spalte, ebene in kaesten])
    anfragen = auf_der_buehne("""
oeffne(0); await R.speichereRegal(false); console.log(JSON.stringify(anfragen));""", {"stand": stand(r)})
    assert plaetze(anfragen[0][1]["kaesten"]) == kaesten


def test_entfernen_und_verstellen_schliessen_nur_die_geleerte_spalte():
    r = regal(1, *[regalkasten(f"R1-{b}", b, spalte) for b, spalte in (("A", 1), ("B", 2), ("C", 4), ("D", 5))])
    nach = auf_der_buehne("""
oeffne(0); druecke("k2-weg"); const weg = entwurf();
oeffne(0); waehle("k6-auf", "5"); const verstellt = entwurf();  // B auf A
console.log(JSON.stringify([weg, verstellt]));""", {"stand": stand(r)})
    assert plaetze(nach[0]) == [("A", 1, 1), ("C", 3, 1), ("D", 4, 1)]
    assert plaetze(nach[1]) == [("A", 1, 1), ("B", 1, 2), ("C", 3, 1), ("D", 4, 1)]


def test_beim_anlegen_stehen_die_kaesten_nebeneinander():
    nach = auf_der_buehne("""
oeffne(); druecke("kaesten-mehr"); druecke("kaesten-mehr"); const drei = entwurf();
waehle("k2-auf", "1"); druecke("kaesten-mehr"); const gestapelt = entwurf();
druecke("k1-weg");
console.log(JSON.stringify([drei, gestapelt, entwurf()]));""", {"stand": stand()})
    assert [(k["spalte"], k["ebene"]) for k in nach[0]] == [(1, 1), (2, 1), (3, 1)]
    assert [(k["spalte"], k["ebene"]) for k in nach[1]] == [(1, 1), (1, 2), (2, 1), (3, 1)]
    assert [(k["spalte"], k["ebene"]) for k in nach[2]] == [(1, 1), (2, 1), (3, 1)]


def test_ein_weggenommenes_fach_kommt_nur_dort_wieder_wo_es_war():
    r = regal(1, regalkasten("R1-A", faecher=("B1", "B2", "B3")))
    nach = auf_der_buehne("""
const faecher = () => entwurf()[0].faecher;
const schritte = [];
oeffne(0); druecke("k1-faecher-weniger"); hake("k1-aufsatz", true); druecke("k1-faecher-mehr");
schritte.push(faecher());                 // oben ein neues, B3 bleibt weg
hake("k1-aufsatz", false); druecke("k1-faecher-mehr"); schritte.push(faecher());  // unten kommt B3 wieder
oeffne(0); hake("k2-aufsatz", true); druecke("k2-faecher-mehr"); hake("k2-aufsatz", false);
druecke("k2-faecher-weniger"); schritte.push(faecher());  // das neue geht, nicht das echte B3
oeffne(0); druecke("k3-faecher-weniger"); druecke("k3-faecher-weniger");
druecke("k3-faecher-mehr"); druecke("k3-faecher-mehr"); schritte.push(faecher());
console.log(JSON.stringify(schritte));""", {"stand": stand(r)})
    assert nach == [[None, "B1", "B2"], [None, "B1", "B2", "B3"], ["B1", "B2", "B3"], ["B1", "B2", "B3"]]


# Was die Vorschau zeigt, muss beim Speichern entstehen

def _wie_plan(programm, regale, je=None, weitere=None):
    daten = {"stand": stand(*regale, je=je, weitere=weitere)}
    gezeigt, anfragen = auf_der_buehne(
        programm + "; const gezeigt = vorschau(); await R.speichereRegal(false);"
        "console.log(JSON.stringify([gezeigt, anfragen]));", daten)
    je_voll = {k: set(v) for k, v in daten["stand"]["vergeben"].items()}
    fertig, _ = plan.beschreibung(anfragen[0][1], list(regale), je_voll, "neu-1")
    gespeichert = [{"name": k["buchstabe"], "faecher": [_fach(f["boden"]) for f in k["faecher"]]}
                   for k in fertig["kaesten"]]
    assert gezeigt == gespeichert
    return gespeichert


def _fach(boden: str) -> str:
    return "obenauf" if boden == "OBEN" else f"Fach {boden[1:]}"


def test_ab_dem_27_kasten_zeigt_die_vorschau_dieselben_buchstaben():
    gespeichert = _wie_plan('oeffne(); for (let i = 0; i < 29; i += 1) druecke("kaesten-mehr")', [])
    assert [k["name"] for k in gespeichert][24:] == ["Y", "Z", "AA", "AB", "AC", "AD"]


def test_ein_frueher_vergebener_buchstabe_kommt_nicht_wieder():
    r = regal(1, regalkasten("R1-A"), regalkasten("R1-B", "B", 2))
    gespeichert = _wie_plan('oeffne(0); druecke("kasten-dazu")', [r], je={"R1-C": ["B1"]})
    assert [k["name"] for k in gespeichert] == ["A", "B", "D"]


def test_ein_hergeholter_kasten_bekommt_in_der_vorschau_dieselben_faecher():
    r = regal(1, regalkasten("R1-A"))
    gespeichert = _wie_plan(
        'oeffne(); waehle("k1-kennung", "R2-A"); druecke("k1-faecher-weniger");'
        'hake("k1-aufsatz", true); druecke("k1-faecher-mehr")',
        [r], weitere={"R2-A": ["B1", "B2", "B3"]})
    assert gespeichert[0]["faecher"] == ["Fach 4", "Fach 1", "Fach 2"]


# Was Bücher trägt, bleibt

def _belegter_stand():
    r = regal(1, regalkasten("R1-A", faecher=("OBEN", "B1", "B2")), regalkasten("R1-B", "B", 2, faecher=("B1",)))
    return stand(r, belegung={("R1-A", "B2"): (3, 0), ("R1-A", "OBEN"): (0, 1), ("R1-B", "B1"): (1, 2)},
                 weitere={"K01": []})


def test_belegte_faecher_und_kaesten_bleiben_mit_meldung():
    meldung, faecher = auf_der_buehne("""
const meldung = [], faecher = [];
const merke = () => { meldung.push(meldungen()); faecher.push(entwurf().map((k) => [k.kasten, k.faecher])); };
oeffne(0);
druecke("k1-faecher-weniger"); merke();
hake("k1-obenauf", false); merke();
druecke("k1-weg"); merke();
waehle("k2-kennung", "K01"); merke();
druecke("kasten-dazu"); merke();   // die Meldung verschwindet mit der nächsten Änderung
console.log(JSON.stringify([meldung, faecher]));""", {"stand": _belegter_stand()})
    assert meldung == [
        [plan.belegt_satz("In Fach 2", 3, 0)], [plan.belegt_satz("Obenauf", 0, 1)],
        [plan.belegt_satz("In Kasten A", 3, 1)], [plan.belegt_satz("In Kasten B", 1, 2)], []]
    unveraendert = [["R1-A", ["OBEN", "B1", "B2"]], ["R1-B", ["B1"]]]
    assert faecher[:4] == [unveraendert] * 4


def test_ein_leeres_fach_daneben_geht_weg_und_kommt_mit_seiner_kennung_wieder():
    r = regal(1, regalkasten("R1-A", faecher=("B1", "B2", "B3")))
    nach = auf_der_buehne("""
oeffne(0); druecke("k1-faecher-weniger"); const weg = entwurf()[0].faecher;
druecke("k1-faecher-mehr"); console.log(JSON.stringify([weg, entwurf()[0].faecher, meldungen()]));""",
                          {"stand": stand(r, belegung={("R1-A", "B2"): (3, 0)})})
    assert nach == [["B1", "B2"], ["B1", "B2", "B3"], []]


def test_regal_entfernen_fragt_nach_und_meldet_belegte_kaesten():
    leer = regal(1, regalkasten("R1-A"))
    ohne_kasten = regal(2, name="Regal 2")
    nach = auf_der_buehne("""
oeffne(0); druecke("regal-weg"); const frage = meldungen();
druecke("regal-weg-nein"); const danach = [meldungen(), anfragen.length];
druecke("regal-weg"); druecke("regal-weg-ja"); await ruhe();
const gesendet = anfragen.splice(0), zu = R.editor() === null;
oeffne(1); const leeres = meldungen(); druecke("regal-weg"); druecke("regal-weg-ja"); await ruhe();
console.log(JSON.stringify({ frage, danach, gesendet, zu, leeres, zweites: anfragen }));""",
                          {"stand": stand(leer, ohne_kasten)})
    assert "„Regal 1“ wirklich entfernen?" in nach["frage"][0]
    assert nach["danach"] == [[], 0] and nach["zu"]
    assert nach["gesendet"] == [["/api/regal/entfernen", {"regal": leer["regal"], "sammlung": "probe"}]]
    assert nach["zweites"][0][1]["regal"] == ohne_kasten["regal"]

    belegt = auf_der_buehne("""
oeffne(0); druecke("regal-weg");
console.log(JSON.stringify([meldungen(), Boolean(knopf("regal-weg-ja")), anfragen.length]));""",
                            {"stand": _belegter_stand()})
    assert belegt == [[plan.belegt_satz("In Kasten A", 3, 1)], False, 0]


# Eine Eingabe zur Zeit

def test_doppelt_speichern_legt_nur_ein_regal_an():
    nach = auf_der_buehne("""
antworten = [null];
oeffne();
R.speichereRegal(false);
const gesperrt = [Boolean(knopf("Speichern").disabled)];
druecke("Speichern"); R.speichereRegal(false);   // auch die Eingabetaste
druecke("kasten-dazu"); gesperrt.push(Boolean(knopf("Speichern").disabled));
antworte({ ok: true }); await ruhe();
console.log(JSON.stringify({ gesperrt, anfragen: anfragen.length, zu: R.editor() === null }));""",
                          {"stand": stand()})
    assert nach == {"gesperrt": [True, True], "anfragen": 1, "zu": True}


def test_auch_trotzdem_umstellen_ist_gesperrt_und_ein_netzausfall_laesst_den_entwurf():
    nach = auf_der_buehne("""
antworten = [{ ok: false, inhalt: { umstellen: true, meldung: "steht schon" } }, null, "netz"];
oeffne(); druecke("kaesten-mehr"); await R.speichereRegal(false);
const frage = meldungen();
druecke("Trotzdem umstellen"); druecke("Speichern"); const waehrend = anfragen.length;
const trotzdem = knopf("Trotzdem umstellen");
antworte({ ok: false, inhalt: { meldung: "Nein." } }); await ruhe();
const abgelehnt = meldungen();
await R.speichereRegal(false);
console.log(JSON.stringify({ frage, waehrend, trotzdem: Boolean(trotzdem), abgelehnt, netz: meldungen(),
  kaesten: entwurf().length, frei: !knopf("Speichern").disabled }));""", {"stand": stand()})
    assert nach["frage"][0].startswith("steht schon") and nach["waehrend"] == 2 and not nach["trotzdem"]
    assert nach["abgelehnt"] == ["Nein."] and nach["netz"] == ["Das Programm ist nicht erreichbar."]
    assert nach["kaesten"] == 2 and nach["frei"]


@pytest.mark.parametrize("antwort", ['{ ok: true }', '{ ok: false, inhalt: { meldung: "Nein." } }', '"netz"'])
def test_eine_antwort_nach_abbrechen_aendert_nichts(antwort):
    nach = auf_der_buehne(f"""
antworten = [null];
oeffne(); R.speichereRegal(false); druecke("Abbrechen");
oeffne(); const neuer = R.editor();
antworte({antwort}); await ruhe();
console.log(JSON.stringify([R.editor() === neuer, meldungen(), Boolean(knopf("Speichern").disabled)]));""",
                          {"stand": stand()})
    assert nach == [True, [], False]


# Die Zeichnung und die Wege

def test_die_zeichnung_zeigt_je_kasten_was_offen_ist():
    r = regal(1, regalkasten("R1-A"), regalkasten("R1-B", "B", 2))
    offen = {"zweifel": {"R1-A": 2}, "hefte": {"R1-A": 1}, "ohne_scan": {"R1-B": 4}}
    texte_je, leer = auf_der_buehne("""
const z = R.regalZeichnung(daten.regal, { tippe: () => {} });
console.log(JSON.stringify([
  alle(z, (k) => k.className === "schrank").map((s) => alle(s, (k) => k.className === "offen").map(
    (o) => o.kinder.map(texte))),
  texte(R.regalZeichnung({ kaesten: [] }))]));""", {"regal": anzeige.regal(r, {}, offen)})
    assert texte_je == [[["2 offene Fragen", "1 Heft ohne ISBN"]], [["4 ohne Scan"]]]
    assert leer == "Kein Kasten in diesem Regal."


# Stücke aus seite.js
_STUECKE = """
const s = fs.readFileSync(seite, "utf8");
const stueck = (ab, bis) => {
  const a = s.indexOf(ab), b = s.indexOf(bis, a);
  if (a < 0 || b < 0) throw new Error("nicht gefunden: " + ab);
  return s.slice(a, b + bis.length);
};
const gesendet = [];
const sende = (pfad, d) => gesendet.push([pfad, d]);
"""


def test_die_wahl_eines_fachs_nennt_die_sammlung_auf_der_seite():
    gesendet = auf_der_buehne(_STUECKE + """
new Function("tonAn", "sende", "kennungGezeigt", stueck("function starte", "\\n}") + "; starte('K01', 'Raum', 'B2');")(
  () => {}, sende, "probe");
console.log(JSON.stringify(gesendet));""")
    assert gesendet == [["/api/start", {"kasten": "K01", "raum": "Raum", "boden": "B2", "sammlung": "probe"}]]


def test_die_frage_zu_einer_isbn_anderswo_nennt_den_ort():
    buch = {"exemplar": "e1"}
    frage = {"kennung": "k1", "isbn": "978", "grund": "keines", "titel": None, "autor": None, "neu": True,
             "kandidaten": [], "weitere": [buch], "anderswo": "Kasten A, Fach 1 (Wandregal)"}
    nach = auf_der_buehne(_STUECKE + """
const bauen = new Function("neu", "sende", "wahlKnopf",
  stueck("const GRUND", "\\n};") + stueck("function buecherWahl", "\\n}") + stueck("function klaerKnopf", "\\n}")
  + stueck("function frage(z, offen)", "\\n}") + "; return frage;")(neu, sende, () => neu("button", {}, "Buch"));
console.log(JSON.stringify(daten.fragen.map((z) => {
  const teil = bauen(z, new Set());
  return [alle(teil, (k) => k.art === "p").map(texte)[0],
    alle(teil, (k) => k.art === "button").map(texte), alle(teil, (k) => k.art === "details").map((k) => k.open)];
})));""", {"fragen": [frage, {**frage, "anderswo": None}]})
    assert nach == [
        ["Diese ISBN steht schon in Kasten A, Fach 1 (Wandregal). Ist das ein zweites Exemplar?",
         ["Buch", "Neues Buch", "Verwerfen"], [False]],
        ["Kein Buch passt. Ist es eines davon?", ["Buch", "Neues Buch", "Verwerfen"], [True]]]


def test_am_schluss_fuehrt_ein_knopf_zu_den_fragen_anderer_kaesten():
    andere = [anzeige.andere_fragen("K02", "Zimmer 1", [], 2)]
    nach = auf_der_buehne(_STUECKE + """
const zeichne = (id, d, baue) => $(id).replaceChildren(...baue());
const f = new Function("$", "neu", "zeichne", "sende", "kennungGezeigt",
  stueck("function andereFragen", "\\n}") + "; return andereFragen;")($, neu, zeichne, sende, "probe");
f({ andere_fragen: daten.andere });
const knoepfe = alle($("andere-fragen"), (k) => k.art === "button");
knoepfe[0].hoerer.click();
const gezeigt = [$("andere-fragen").hidden, knoepfe.map(texte)];
f({ andere_fragen: [] });
console.log(JSON.stringify([gezeigt, $("andere-fragen").hidden, gesendet]));""", {"andere": andere})
    assert nach == [[False, ["Kasten K02 (Zimmer 1): 2"]], True,
                    [["/api/fragen", {"kasten": "K02", "raum": "Zimmer 1", "sammlung": "probe"}]]]


def test_nur_ein_abgelehnter_regalplan_laesst_sich_ausblenden():
    nach = auf_der_buehne(_STUECKE + """
const abgelehntZeile = new Function("neu", "sende",
  stueck("const abgelehntText", "\\n};") + stueck("function abgelehntZeile", "\\n}") + "; return abgelehntZeile;")(
  neu, sende);
const regal = abgelehntZeile({ art: "regal_beschrieben", name: "Regal 1", meldung: "Nein.", kennung: "k1" });
const scan = abgelehntZeile({ art: "isbn_gescannt", isbn: "978", meldung: "Nein.", kennung: "k2" });
const knopf = alle(regal, (k) => k.art === "button");
knopf[0].hoerer.click();
console.log(JSON.stringify([knopf.map(texte), alle(scan, (k) => k.art === "button").length, gesendet]));""")
    assert nach == [["Ausblenden"], 0, [["/api/abgelehnt/weg", {"kennung": "k1"}]]]
