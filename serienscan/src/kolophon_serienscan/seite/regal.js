// Der Regalplan: die Zeichnung aus Kästen und Fächern und das Formular zum Anlegen und Ändern.
// Gebraucht werden `neu`, `$`, `tonAn`, `sende` und `zeigeMeldung` aus seite.js.
"use strict";

const OBENAUF = "OBEN";
const fachName = (boden) => {
  if (boden === OBENAUF) return "obenauf";
  const nummer = /^B(\d+)$/.exec(boden || "");
  return nummer ? `Fach ${nummer[1]}` : boden;
};

// Ein Regal: Spalten von links, Ebene 1 unten. `tippe(kasten, boden)` fehlt in der Vorschau
function regalZeichnung(regal, { aktiv, tippe } = {}) {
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
      }));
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
  faecher: Array(faecher).fill(null), entfernt: [], auf: null, spalte: 0, ebene: 1, eigen: false,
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

// Spalte und Ebene: Was am Boden steht, der Reihe nach; was daraufsteht, über seinem Kasten
function plaetze(kaesten) {
  const boden = kaesten.filter((k) => !k.auf && k.ebene === 1)
    .sort((a, b) => (a.spalte || 1000) - (b.spalte || 1000));
  boden.forEach((k, i) => { k.spalte = i + 1; });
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

// Die Buchstaben der Vorschau; vergeben werden sie beim Speichern
function buchstaben(kaesten) {
  const genutzt = new Set(kaesten.map((k) => k.buchstabe).filter(Boolean));
  let n = 0;
  return kaesten.map((k) => {
    if (k.buchstabe) return k.buchstabe;
    let b;
    do { b = String.fromCharCode(65 + (n % 26)).repeat(1 + Math.floor(n / 26)); n += 1; } while (genutzt.has(b));
    return b;
  });
}

function aendereFaecher(k, mehr) {
  // Ein neuer Aufsatz steht oben, sonst wird unten angefügt und weggenommen
  const oben = k.aufsatz && !k.hatteAufsatz;
  const erstes = k.faecher[0] === OBENAUF ? 1 : 0;
  const zahl = k.faecher.length - erstes;
  if (mehr > 0 && zahl < 30 - erstes) {
    const boden = k.entfernt.length ? k.entfernt.pop() : null;
    k.faecher.splice(oben ? erstes : k.faecher.length, 0, boden);
  } else if (mehr < 0 && zahl > 1) {
    const [boden] = k.faecher.splice(oben ? erstes : k.faecher.length - 1, 1);
    k.entfernt.push(boden);
  }
}

function oeffneEditor(stand, regal) {
  const [wohnung, zimmer] = zuletztGespeichert ||
    (stand.orte.wohnungen.length === 1 ? [stand.orte.wohnungen[0], ""] : ["", ""]);
  editor = {
    regal: regal ? regal.regal : null, sammlung: stand.sammlung.kennung,
    wohnung: regal ? regal.wohnung : wohnung, zimmer: regal ? regal.zimmer : zimmer,
    name: regal ? regal.name : `Regal ${stand.regale.length + 1}`,
    je: 5, kaesten: regal ? ausRegal(regal) : [leererKasten(5)],
    bekannte: stand.bekannte_kaesten, orte: stand.orte, warnung: null, fehler: null,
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
    zaehlwerk(`${id}-faecher`, "Fächer", k.faecher.length - (obenauf ? 1 : 0),
      () => { aendereFaecher(k, -1); k.eigen = true; }, () => { aendereFaecher(k, 1); k.eigen = true; }),
    haken(`${id}-aufsatz`, "mit Aufsatz (seine Fächer zählen oben mit)", k.aufsatz, (an) => { k.aufsatz = an; }),
    haken(`${id}-obenauf`, "Bücher obenauf", obenauf, (an) => {
      if (an) k.faecher.unshift(OBENAUF);
      else k.faecher.shift();
    }),
    wahlfeld(`${id}-auf`, "Steht", k.auf ? String(k.auf) : "", standorte(k, namen), (wert) => {
      k.auf = Number(wert) || null;
      k.ebene = 1;
      k.spalte = 0;
    }),
    editor.bekannte.length
      ? wahlfeld(`${id}-kennung`, "Gibt es schon?", k.kasten || "", kennungen(k), (c) => waehleKennung(k, c))
      : null,
    editor.kaesten.length > 1
      ? knopf("Kasten entfernen", dann(() => entferne(k)), { id: `${id}-weg`, className: "leise" })
      : null);
}

// Was daraufstand, steht danach dort, wo der entfernte Kasten stand
function entferne(k) {
  for (const x of editor.kaesten) {
    if (x.auf === k.marke) Object.assign(x, { auf: k.auf, ebene: k.ebene, spalte: k.spalte });
  }
  editor.kaesten = editor.kaesten.filter((x) => x !== k);
}

// Noch ohne Kennung: weiterzählen wie beim Speichern
function vorschauFaecher(faecher) {
  let hoechste = Math.max(0, ...faecher.map((b) => Number(/^B(\d+)$/.exec(b || "")?.[1] || 0)));
  return faecher.map((boden) => {
    if (boden) return { boden };
    hoechste += 1;
    return { boden: `B${hoechste}` };
  });
}

function vorschau(namen) {
  return regalZeichnung({
    kaesten: editor.kaesten.map((k, i) => ({ ...k, buchstabe: namen[i], faecher: vorschauFaecher(k.faecher) })),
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
      knopf("Trotzdem umstellen", () => speichereRegal(true))));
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
      neu("button", { type: "submit", className: "haupt" }, "Speichern"),
      knopf("Abbrechen", schliesseEditor)));
}

async function speichereRegal(umstellen) {
  const entwurf = editor;
  plaetze(entwurf.kaesten);
  const daten = {
    regal: entwurf.regal, wohnung: entwurf.wohnung, zimmer: entwurf.zimmer, name: entwurf.name,
    sammlung: entwurf.sammlung, umstellen,
    kaesten: entwurf.kaesten.map((k) => ({
      kasten: k.kasten, buchstabe: k.buchstabe, spalte: k.spalte, ebene: k.ebene, aufsatz: k.aufsatz,
      faecher: k.faecher,
    })),
  };
  let fehler = "Das hat nicht geklappt.";
  try {
    const antwort = await fetch("/api/regal", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(daten),
    });
    if (editor !== entwurf) return;
    if (antwort.ok) {
      zuletztGespeichert = [entwurf.wohnung.trim(), entwurf.zimmer.trim()];
      schliesseEditor();
      return;
    }
    const inhalt = await antwort.json().catch(() => ({}));
    if (inhalt.umstellen) {
      entwurf.warnung = inhalt.meldung;
      entwurf.fehler = null;
      zeichneEditor();
      return;
    }
    if (typeof inhalt.meldung === "string") fehler = inhalt.meldung;
  } catch {
    fehler = "Das Programm ist nicht erreichbar.";
  }
  entwurf.fehler = fehler;
  entwurf.warnung = null;
  zeichneEditor();
}
