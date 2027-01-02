// Der Regalplan: die Zeichnung aus Kästen und Fächern und das Formular zum Anlegen und Ändern.
// Gebraucht werden `neu`, `$`, `tonAn`, `sende` und `zeigeMeldung` aus seite.js.
"use strict";

const OBENAUF = "OBEN";
const fachName = (boden) => {
  if (boden === OBENAUF) return "obenauf";
  const nummer = /^B(\d+)$/.exec(boden || "");
  return nummer ? `Fach ${nummer[1]}` : boden;
};

// Was in einem Kasten noch zu tun ist
function offenZeile(k) {
  const texte = [
    k.zweifel ? `${k.zweifel} offene ${k.zweifel === 1 ? "Frage" : "Fragen"}` : null,
    k.hefte ? hefteText(k.hefte) : null,
    k.ohne_scan ? `${k.ohne_scan} ohne Scan` : null,
  ].filter(Boolean);
  return texte.length ? neu("div", { className: "offen" }, ...texte.map((t) => neu("span", {}, t))) : null;
}

// Ein Regal: Spalten von links, Ebene 1 unten. `tippe(kasten, boden)` fehlt in der Vorschau
function regalZeichnung(regal, { aktiv, tippe } = {}) {
  if (!regal.kaesten.length) return neu("p", { className: "klein" }, "Kein Kasten in diesem Regal.");
  const hoch = Math.max(...regal.kaesten.map((k) => k.ebene));
  const breit = Math.max(...regal.kaesten.map((k) => k.spalte));
  const gitter = neu("div", { className: "zeichnung" });
  gitter.style.gridTemplateColumns = `repeat(${breit}, minmax(6.5rem, 11rem))`;
  for (const k of regal.kaesten) {
    const schrank = neu("div", { className: "schrank" },
      neu("div", { className: "schrank-name" }, `Kasten ${k.buchstabe}`,
        k.aufsatz ? neu("span", { className: "klein" }, " mit Aufsatz") : null),
      ...k.faecher.map((f) => {
        const gewaehlt = aktiv && aktiv.kasten === k.kasten && aktiv.boden === f.boden;
        const fach = neu(tippe ? "button" : "div", {
          className: ["fach", f.boden === OBENAUF ? "obenauf" : "", gewaehlt ? "aktiv" : ""].join(" ").trim(),
        }, neu("span", {}, fachName(f.boden)),
        f.buecher ? neu("span", { className: "anzahl", title: buecherText(f.buecher) }, String(f.buecher)) : null);
        if (tippe) {
          fach.type = "button";
          fach.setAttribute("aria-label",
            `Kasten ${k.buchstabe}, ${fachName(f.boden)}, ${buecherText(f.buecher)}`);
          if (gewaehlt) fach.setAttribute("aria-current", "true");
          fach.addEventListener("click", () => tippe(k.kasten, f.boden));
        }
        return fach;
      }),
      offenZeile(k));
    schrank.style.gridColumn = String(k.spalte);
    schrank.style.gridRow = String(hoch - k.ebene + 1);
    gitter.append(schrank);
  }
  return gitter;
}

// Nach Wohnung und Zimmer, so wie der Server sie sortiert
function planAnsicht(regale, tippe, aendere, gemerkt) {
  const teile = [];
  let wo = null;
  for (const r of regale) {
    const hier = `${r.wohnung} · ${r.zimmer}`;
    if (hier !== wo) teile.push(neu("h3", { className: "zimmer" }, hier));
    wo = hier;
    const knopf = neu("button", { type: "button", className: "leise" }, "Regal ändern");
    knopf.addEventListener("click", () => aendere(r));
    teile.push(neu("div", { className: "regal" },
      neu("div", { className: "regal-kopf" }, neu("strong", {}, r.name), knopf),
      regalZeichnung(r, { tippe, aktiv: gemerkt })));
  }
  return teile;
}

// Formular

let editor = null; // der Entwurf, solange das Formular offen ist
let zuletztGespeichert = null; // Wohnung und Zimmer für das nächste Regal
let naechsteMarke = 0;

const leererKasten = (faecher) => ({
  marke: ++naechsteMarke, kasten: null, buchstabe: null, aufsatz: false, hatteAufsatz: false,
  faecher: Array(faecher).fill(null), entfernt: [], auf: null, spalte: 0, ebene: 1, eigen: false, sperre: null,
});

function ausRegal(r) {
  const kaesten = r.kaesten.map((k) => ({
    ...leererKasten(0), kasten: k.kasten, buchstabe: k.buchstabe, aufsatz: k.aufsatz, hatteAufsatz: k.aufsatz,
    faecher: k.faecher.map((f) => f.boden), spalte: k.spalte, ebene: k.ebene, eigen: true,
  }));
  for (const k of kaesten) {
    const unten = kaesten.find((x) => x.spalte === k.spalte && x.ebene === k.ebene - 1);
    k.auf = unten ? unten.marke : null;
  }
  return kaesten;
}

// Spalte und Ebene: Wer eine Spalte hat, behält sie, auch neben einer Lücke. Ein neuer Kasten am Boden
// kommt hinten dazu; was auf einem anderen steht, steht über ihm
function plaetze(kaesten) {
  for (const k of kaesten) {
    if (!k.auf && !k.spalte) k.spalte = Math.max(0, ...kaesten.map((x) => x.spalte)) + 1;
  }
  const setze = (k, gesehen) => {
    const unten = kaesten.find((x) => x.marke === k.auf);
    if (!unten || gesehen.has(k.marke)) return;
    gesehen.add(k.marke);
    setze(unten, gesehen);
    k.spalte = unten.spalte;
    k.ebene = unten.ebene + 1;
  };
  kaesten.forEach((k) => setze(k, new Set()));
  return kaesten;
}

// Eine Spalte, die das Verstellen oder Entfernen geleert hat, fällt weg; andere Lücken bleiben
function schliesseSpalte(kaesten, spalte) {
  if (!spalte || kaesten.some((k) => k.spalte === spalte)) return;
  for (const k of kaesten) if (k.spalte > spalte) k.spalte -= 1;
}

// Die Vorschau rechnet wie plan.py, damit sie die Kennungen zeigt, die beim Speichern entstehen
const ABC = [..."ABCDEFGHIJKLMNOPQRSTUVWXYZ"];
const BUCHSTABEN = [...ABC, ...ABC.flatMap((a) => ABC.map((b) => a + b))];
const EIGENE_KENNUNG = /^R(\d+)-[A-Z]+$/;

function regalNummer() {
  for (const [kasten, buchstabe] of editor.hier) {
    const treffer = EIGENE_KENNUNG.exec(kasten);
    if (treffer && kasten === `R${Number(treffer[1])}-${buchstabe}`) return Number(treffer[1]);
  }
  return 1 + Math.max(0, ...Object.keys(editor.vergeben)
    .map((kasten) => Number(EIGENE_KENNUNG.exec(kasten)?.[1] || 0)));
}

function buchstaben(kaesten) {
  const schon = (k) => editor.hier.get(k.kasten) || k.buchstabe;
  const genutzt = new Set(kaesten.map(schon).filter(Boolean));
  const nummer = regalNummer();
  return kaesten.map((k) => {
    if (schon(k)) return schon(k);
    const frei = BUCHSTABEN.find((b) => !genutzt.has(b)
      && (k.kasten || !Object.hasOwn(editor.vergeben, `R${nummer}-${b}`)));
    genutzt.add(frei);
    return frei;
  });
}

// Ein neuer Aufsatz steht oben, sonst wird unten angefügt und weggenommen
const amAufsatz = (k) => k.aufsatz && !k.hatteAufsatz;
const erstesFach = (k) => (k.faecher[0] === OBENAUF ? 1 : 0);

// Welches Fach „−“ nimmt: ein noch neues vor jedem, das es schon gibt
function wegIndex(k) {
  const ohne = amAufsatz(k) ? k.faecher.indexOf(null, erstesFach(k)) : k.faecher.lastIndexOf(null);
  if (ohne >= 0) return ohne;
  return amAufsatz(k) ? erstesFach(k) : k.faecher.length - 1;
}

function aendereFaecher(k, mehr) {
  const erstes = erstesFach(k);
  const zahl = k.faecher.length - erstes;
  if (mehr > 0 && zahl < 30 - erstes) {
    // Was weg war, kommt mit seiner Kennung nur dort wieder, wo es war
    const i = k.entfernt.findLastIndex((e) => e.oben === amAufsatz(k));
    const boden = i < 0 ? null : k.entfernt.splice(i, 1)[0].boden;
    k.faecher.splice(amAufsatz(k) ? erstes : k.faecher.length, 0, boden);
  } else if (mehr < 0 && zahl > 1) {
    const i = wegIndex(k);
    const [boden] = k.faecher.splice(i, 1);
    if (boden) k.entfernt.push({ boden, oben: i === erstes });
  }
}

// Was Bücher oder wartende Scans trägt, bleibt im Plan; dieselben Sätze wie in plan.py
function belegtSatz(wo, buecher, wartend) {
  if (buecher) return `${wo} ${buecher === 1 ? "steht 1 Buch" : `stehen ${buecher} Bücher`}.`;
  if (wartend) return `${wo} ${wartend === 1 ? "wartet 1 Scan" : `warten ${wartend} Scans`}.`;
  return null;
}

const belegt = (kasten) => editor.bekannte.find((b) => b.kasten === kasten)?.belegt || [];

function fachBleibt(k, boden) {
  const zahlen = belegt(k.kasten).find(([b]) => b === boden);
  if (!zahlen) return null;
  const nummer = /^B(\d+)$/.exec(boden);
  const wo = boden === OBENAUF ? "Obenauf" : nummer ? `In Fach ${nummer[1]}` : `In ${boden}`;
  return belegtSatz(wo, zahlen[1], zahlen[2]);
}

// Nur ein Kasten, der schon in diesem Regal steht, kann aus ihm verschwinden
function kastenBleibt(kasten) {
  if (!editor.hier.has(kasten)) return null;
  const summe = (i) => belegt(kasten).reduce((s, zahlen) => s + zahlen[i], 0);
  return belegtSatz(`In Kasten ${editor.hier.get(kasten)}`, summe(1), summe(2));
}

function oeffneEditor(stand, regal) {
  const [wohnung, zimmer] = zuletztGespeichert ||
    (stand.orte.wohnungen.length === 1 ? [stand.orte.wohnungen[0], ""] : ["", ""]);
  editor = {
    regal: regal ? regal.regal : null, sammlung: stand.sammlung.kennung,
    wohnung: regal ? regal.wohnung : wohnung, zimmer: regal ? regal.zimmer : zimmer,
    name: regal ? regal.name : `Regal ${stand.regale.length + 1}`,
    je: 5, kaesten: regal ? ausRegal(regal) : [leererKasten(5)],
    // Was beim Öffnen galt: Name und Kästen dieses Regals
    bisher: regal ? regal.name : null,
    hier: new Map((regal ? regal.kaesten : []).map((k) => [k.kasten, k.buchstabe])),
    bekannte: stand.bekannte_kaesten, vergeben: stand.vergeben, orte: stand.orte,
    warnung: null, fehler: null, frage: false, laeuft: false,
  };
  zeichneEditor();
  $("editor").hidden = false;
  $("wahl-teil").hidden = true;
  window.scrollTo(0, 0);
}

function schliesseEditor() {
  editor = null;
  $("editor").hidden = true;
  $("editor").replaceChildren();
  $("wahl-teil").hidden = false;
}

function knopf(text, tu, eigenschaften = {}) {
  const k = neu("button", { type: "button", ...eigenschaften }, text);
  k.addEventListener("click", tu);
  return k;
}

// Nach jeder Änderung neu aufbauen; der Knopf, der gerade dran war, behält den Fokus
function dann(tu) {
  return () => {
    const war = document.activeElement && document.activeElement.id;
    for (const k of editor.kaesten) k.sperre = null;
    editor.frage = false;
    tu();
    editor.warnung = editor.fehler = null;
    zeichneEditor();
    if (war) $(war)?.focus();
  };
}

function zaehlwerk(id, text, wert, weniger, mehr) {
  return neu("div", { className: "zaehlwerk" },
    neu("span", { className: "name" }, text),
    knopf("−", dann(weniger), { id: `${id}-weniger`, ariaLabel: `${text}: eins weniger` }),
    neu("output", {}, String(wert)),
    knopf("+", dann(mehr), { id: `${id}-mehr`, ariaLabel: `${text}: eins mehr` }));
}

function haken(id, text, an, setze) {
  const feld = neu("input", { type: "checkbox", id, checked: an });
  feld.addEventListener("change", dann(() => setze(feld.checked)));
  return neu("label", { className: "haken" }, feld, ` ${text}`);
}

function textfeld(id, text, wert, setze, vorschlaege) {
  const feld = neu("input", { id, type: "text", value: wert, maxLength: 500, autocomplete: "off" });
  feld.addEventListener("input", () => setze(feld.value));
  const teile = [neu("span", { className: "name" }, text), feld];
  if (vorschlaege) {
    feld.setAttribute("list", `${id}-liste`);
    teile.push(neu("datalist", { id: `${id}-liste` }, ...vorschlaege.map((v) => neu("option", { value: v }))));
  }
  return neu("label", { className: "feld" }, ...teile);
}

const zimmerIn = (wohnung) => [...new Set(editor.orte.zimmer
  .filter(([w]) => !wohnung || !w || w === wohnung).map(([, z]) => z))];

function wahlfeld(id, text, wert, moegliche, setze) {
  const feld = neu("select", { id }, ...moegliche.map(([v, t]) => neu("option", { value: v }, t)));
  feld.value = wert;
  feld.addEventListener("change", dann(() => setze(feld.value)));
  return neu("label", { className: "feld" }, neu("span", { className: "name" }, text), feld);
}

// Worauf ein Kasten stehen kann: am Boden oder auf einem anderen, auf dem noch nichts steht
function standorte(k, namen) {
  const traegt = (unten, oben) => {
    for (let x = oben, n = 0; x && n < editor.kaesten.length; n += 1) {
      if (x.marke === unten.marke) return true;
      x = editor.kaesten.find((y) => y.marke === x.auf);
    }
    return false;
  };
  return [["", "am Boden"], ...editor.kaesten.map((x, i) => [x, i])
    .filter(([x]) => !traegt(k, x) && !editor.kaesten.some((y) => y !== k && y.auf === x.marke))
    .map(([x, i]) => [String(x.marke), `auf Kasten ${namen[i]}`])];
}

function kennungen(k) {
  const belegt = new Set(editor.kaesten.filter((x) => x !== k).map((x) => x.kasten));
  const text = (b) => [b.kasten,
    b.regal_id === editor.regal && b.regal ? null : b.regal || "ohne Regal",
    b.buecher ? buecherText(b.buecher) : null].filter(Boolean).join(" · ");
  return [["", "neuer Kasten"], ...editor.bekannte.filter((b) => !belegt.has(b.kasten))
    .map((b) => [b.kasten, text(b)])];
}

function waehleKennung(k, code) {
  if (code !== k.kasten && (k.sperre = kastenBleibt(k.kasten))) return;
  const b = editor.bekannte.find((x) => x.kasten === code);
  k.kasten = b ? b.kasten : null;
  k.buchstabe = null;
  k.entfernt = [];
  k.faecher = b && b.faecher.length ? [...b.faecher] : Array(editor.je).fill(null);
  k.aufsatz = k.hatteAufsatz = b ? b.aufsatz : false;
  k.eigen = Boolean(b);
}

function kastenKarte(k, i, namen) {
  const id = `k${k.marke}`;
  const obenauf = k.faecher[0] === OBENAUF;
  return neu("fieldset", { className: "kasten-karte" },
    neu("legend", {}, `Kasten ${namen[i]}`),
    zaehlwerk(`${id}-faecher`, "Fächer", k.faecher.length - (obenauf ? 1 : 0), () => {
      if (k.faecher.length - erstesFach(k) > 1 && (k.sperre = fachBleibt(k, k.faecher[wegIndex(k)]))) return;
      aendereFaecher(k, -1);
      k.eigen = true;
    }, () => { aendereFaecher(k, 1); k.eigen = true; }),
    haken(`${id}-aufsatz`, "mit Aufsatz (seine Fächer zählen oben mit)", k.aufsatz, (an) => { k.aufsatz = an; }),
    haken(`${id}-obenauf`, "Bücher obenauf", obenauf, (an) => {
      if (an) k.faecher.unshift(OBENAUF);
      else if (!(k.sperre = fachBleibt(k, OBENAUF))) k.faecher.shift();
    }),
    wahlfeld(`${id}-auf`, "Steht", k.auf ? String(k.auf) : "", standorte(k, namen), (wert) => {
      const alt = k.spalte;
      k.auf = Number(wert) || null;
      k.ebene = 1;
      k.spalte = 0;
      plaetze(editor.kaesten);
      schliesseSpalte(editor.kaesten, alt);
    }),
    editor.bekannte.length
      ? wahlfeld(`${id}-kennung`, "Gibt es schon?", k.kasten || "", kennungen(k), (c) => waehleKennung(k, c))
      : null,
    editor.kaesten.length > 1
      ? knopf("Kasten entfernen", dann(() => entferne(k)), { id: `${id}-weg`, className: "leise" })
      : null,
    k.sperre ? neu("p", { className: "warnung", role: "alert" }, k.sperre) : null);
}

// Was daraufstand, steht danach dort, wo der entfernte Kasten stand
function entferne(k) {
  if ((k.sperre = kastenBleibt(k.kasten))) return;
  for (const x of editor.kaesten) {
    if (x.auf === k.marke) Object.assign(x, { auf: k.auf, ebene: k.ebene, spalte: k.spalte });
  }
  editor.kaesten = editor.kaesten.filter((x) => x !== k);
  plaetze(editor.kaesten);
  schliesseSpalte(editor.kaesten, k.spalte);
}

// Noch ohne Kennung: die nächste Nummer, die in diesem Kasten noch nie vorkam, wie beim Speichern
function vorschauFaecher(k) {
  const schon = [...(editor.vergeben[k.kasten] || []), ...k.faecher,
    ...(k.kasten && !editor.hier.has(k.kasten)
      ? editor.bekannte.find((b) => b.kasten === k.kasten)?.faecher || [] : [])];
  let hoechste = Math.max(0, ...schon.map((b) => Number(/^B(\d+)$/.exec(b || "")?.[1] || 0)));
  return k.faecher.map((boden) => {
    if (boden) return { boden };
    hoechste += 1;
    return { boden: `B${hoechste}` };
  });
}

function vorschau(namen) {
  return regalZeichnung({
    kaesten: editor.kaesten.map((k, i) => ({ ...k, buchstabe: namen[i], faecher: vorschauFaecher(k) })),
  });
}

function zeichneEditor() {
  plaetze(editor.kaesten);
  const namen = buchstaben(editor.kaesten);
  const dazu = () => { editor.kaesten.push(leererKasten(editor.je)); };
  const jeder = (mehr) => {
    editor.je = Math.min(30, Math.max(1, editor.je + mehr));
    for (const k of editor.kaesten) {
      if (k.eigen) continue;
      const oben = k.faecher[0] === OBENAUF ? [OBENAUF] : [];
      k.faecher = [...oben, ...Array(editor.je).fill(null)];
    }
  };
  const vorschlag = neu("datalist", { id: "zimmer-liste" });
  const zimmerVorschlaege = () =>
    vorschlag.replaceChildren(...zimmerIn(editor.wohnung.trim()).map((z) => neu("option", { value: z })));
  zimmerVorschlaege();
  const zimmer = textfeld("regal-zimmer", "Zimmer", editor.zimmer, (w) => { editor.zimmer = w; });
  zimmer.querySelector("input").setAttribute("list", "zimmer-liste");

  const ende = [];
  if (editor.fehler) ende.push(neu("p", { className: "warnung", role: "alert" }, editor.fehler));
  if (editor.warnung) {
    ende.push(neu("div", { className: "warnung", role: "alert" },
      neu("p", {}, editor.warnung),
      knopf("Trotzdem umstellen", () => speichereRegal(true), { disabled: editor.laeuft })));
  }
  if (editor.frage) {
    ende.push(neu("div", { className: "warnung", role: "alert" },
      neu("p", {}, `Regal „${editor.bisher}“ wirklich entfernen?`),
      neu("p", { className: "knoepfe" },
        knopf("Ja, entfernen", entferneRegal, { id: "regal-weg-ja" }),
        knopf("Nein", dann(() => {}), { id: "regal-weg-nein" }))));
  }
  $("editor").replaceChildren(
    neu("h2", {}, editor.regal ? "Regal ändern" : "Regal anlegen"),
    neu("div", { className: "felder" },
      textfeld("regal-wohnung", "Wohnung", editor.wohnung,
        (w) => { editor.wohnung = w; zimmerVorschlaege(); }, editor.orte.wohnungen),
      zimmer, vorschlag,
      textfeld("regal-name", "Name des Regals", editor.name, (w) => { editor.name = w; })),
    editor.regal ? "" : neu("div", { className: "felder" },
      zaehlwerk("kaesten", "Kästen", editor.kaesten.length,
        () => { if (editor.kaesten.length > 1) entferne(editor.kaesten[editor.kaesten.length - 1]); },
        () => { if (editor.kaesten.length < 50) dazu(); }),
      zaehlwerk("je", "Fächer je Kasten", editor.je, () => jeder(-1), () => jeder(1))),
    vorschau(namen),
    neu("h3", {}, "Kästen einzeln berichtigen"),
    neu("div", { className: "kasten-karten" }, ...editor.kaesten.map((k, i) => kastenKarte(k, i, namen))),
    neu("p", {}, knopf("Kasten dazu", dann(dazu), { id: "kasten-dazu", disabled: editor.kaesten.length >= 50 })),
    ...ende,
    neu("p", { className: "knoepfe" },
      neu("button", { type: "submit", className: "haupt", disabled: editor.laeuft }, "Speichern"),
      knopf("Abbrechen", schliesseEditor),
      editor.regal
        ? knopf("Regal entfernen", frageEntfernen, { id: "regal-weg", className: "leise", disabled: editor.laeuft })
        : null));
}

function frageEntfernen() {
  const satz = [...editor.hier.keys()].map(kastenBleibt).find(Boolean);
  editor.fehler = satz || null;
  editor.warnung = null;
  editor.frage = !satz;
  zeichneEditor();
}

// Eine Eingabe zur Zeit: Solange sie läuft, sind die Knöpfe gesperrt. Eine Antwort nach „Abbrechen“
// ändert nichts mehr
async function schicke(pfad, daten, geklappt) {
  const entwurf = editor;
  if (entwurf.laeuft) return;
  Object.assign(entwurf, { laeuft: true, fehler: null, warnung: null, frage: false });
  zeichneEditor();
  let fehler = "Das hat nicht geklappt.";
  let warnung = null;
  try {
    const antwort = await fetch(pfad, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(daten),
    });
    if (editor !== entwurf) return;
    if (antwort.ok) {
      geklappt(entwurf);
      schliesseEditor();
      return;
    }
    const inhalt = await antwort.json().catch(() => ({}));
    if (inhalt.umstellen) [fehler, warnung] = [null, inhalt.meldung];
    else if (typeof inhalt.meldung === "string") fehler = inhalt.meldung;
  } catch {
    fehler = "Das Programm ist nicht erreichbar.";
  }
  if (editor !== entwurf) return;
  Object.assign(entwurf, { laeuft: false, fehler, warnung });
  zeichneEditor();
}

const entferneRegal = () => schicke("/api/regal/entfernen",
  { regal: editor.regal, sammlung: editor.sammlung }, () => {});

function speichereRegal(umstellen) {
  plaetze(editor.kaesten);
  return schicke("/api/regal", {
    regal: editor.regal, wohnung: editor.wohnung, zimmer: editor.zimmer, name: editor.name,
    sammlung: editor.sammlung, umstellen,
    kaesten: editor.kaesten.map((k) => ({
      kasten: k.kasten, buchstabe: k.buchstabe, spalte: k.spalte, ebene: k.ebene, aufsatz: k.aufsatz,
      faecher: k.faecher,
    })),
  }, (entwurf) => { zuletztGespeichert = [entwurf.wohnung.trim(), entwurf.zimmer.trim()]; });
}
