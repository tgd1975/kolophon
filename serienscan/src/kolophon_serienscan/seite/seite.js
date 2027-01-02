// Die Seite fragt den Stand ab und zeigt ihn. Alle Texte aus Server und Katalog gehen nur als Text
// in die Seite (textContent), nie als HTML.
"use strict";

const ABSTAND_MS = 250;
const TASTE_PAUSE_MS = 800; // ein zweiter Druck gälte sonst schon der nächsten Frage
const $ = (id) => document.getElementById(id);
const gezeigt = new Map(); // je Bereich, was zuletzt gezeichnet wurde
let letzteNummer = null;
let phase = null;
let ton = null;
let meldungBis = 0;
let tasteBis = 0;
let tasten = null; // die Auswahl zwischen ISBN, für die gerade die Zifferntasten gelten
let mitPlan = false; // dann heißen die Böden Fächer
let kennungGezeigt = null; // die Sammlung auf der Seite; sie geht mit jeder Wahl eines Fachs mit

function neu(art, eigenschaften, ...kinder) {
  const element = document.createElement(art);
  Object.assign(element, eigenschaften);
  element.append(...kinder.filter((kind) => kind !== null && kind !== undefined));
  return element;
}

// Nur neu zeichnen, was sich geändert hat, damit kein Klick ins Leere geht
function zeichne(id, daten, baue) {
  const fassung = JSON.stringify(daten);
  if (gezeigt.get(id) !== fassung) {
    gezeigt.set(id, fassung);
    $(id).replaceChildren(...baue());
  }
}

async function sende(pfad, daten) {
  try {
    const antwort = await fetch(pfad, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(daten || {}),
    });
    if (!antwort.ok) {
      const fehler = await antwort.json().catch(() => ({}));
      zeigeMeldung(fehler.meldung || "Das hat nicht geklappt.");
    }
  } catch {
    zeigeMeldung("Das Programm ist nicht erreichbar.");
  }
}

function zeigeMeldung(text) {
  $("meldung").textContent = text;
  $("meldung").hidden = false;
  meldungBis = Date.now() + 5000;
}

// Töne: bestätigt (ein hoher), Zweifel (zwei tiefe, rau), schon gescannt (zwei kurze mittlere),
// keine ISBN (drei weiche, abwärts)
const TOENE = {
  ok: [[1760, 0, 0.13, "sine"]],
  zweifel: [[330, 0, 0.22, "square"], [220, 0.27, 0.35, "square"]],
  schon: [[880, 0, 0.06, "triangle"], [880, 0.11, 0.06, "triangle"]],
  ohne: [[1047, 0, 0.12, "sine"], [784, 0.15, 0.12, "sine"], [523, 0.3, 0.28, "sine"]],
};

function tonAn() {
  ton = ton || new AudioContext();
  if (ton.state === "suspended") ton.resume();
}

function spiele(art, ab) {
  if (!ton || !TOENE[art]) return;
  for (const [hoehe, start, dauer, form] of TOENE[art]) {
    const quelle = ton.createOscillator();
    const laut = ton.createGain();
    const beginn = ton.currentTime + ab + start;
    quelle.type = form;
    quelle.frequency.value = hoehe;
    laut.gain.setValueAtTime(0, beginn);
    laut.gain.linearRampToValueAtTime(form === "square" ? 0.18 : 0.4, beginn + 0.01);
    laut.gain.linearRampToValueAtTime(0, beginn + dauer);
    quelle.connect(laut).connect(ton.destination);
    quelle.start(beginn);
    quelle.stop(beginn + dauer + 0.02);
  }
}

const buecherText = (n) => `${n} ${n === 1 ? "Buch" : "Bücher"}`;
const hefteText = (n) => `${n} ${n === 1 ? "Heft" : "Hefte"} ohne ISBN`;
const wartenText = (n) => `${n} ${n === 1 ? "Eingabe wartet" : "Eingaben warten"} auf den Server`;
const fremdText = (n) => (n === 1
  ? "1 Eintrag einer anderen Sammlung oder eines anderen Datenbestands liegt im Datenordner und wird nicht gesendet."
  : `${n} Einträge einer anderen Sammlung oder eines anderen Datenbestands liegen im Datenordner und werden nicht gesendet.`);

const platz = (b) => [
  b.boden ? (mitPlan ? fachName(b.boden) : `Boden ${b.boden}`) : null,
  b.reihe && b.reihe > 1 ? `Reihe ${b.reihe}` : null,
  b.position ? `Platz ${b.position}` : null,
].filter(Boolean).join(" · ");

function ruecken(b) {
  if (!b.bild) return neu("span", { className: "ohne-bild" }, "kein Rückenbild");
  return neu("img", { src: `/bild/${b.bild}`, alt: `Rücken: ${b.titel || "ohne Titel"}` });
}

const angaben = (b) => [
  neu("strong", {}, b.titel || "Titel nicht gelesen"),
  b.autor ? neu("span", {}, b.autor) : null,
  neu("span", { className: "klein" }, platz(b)),
];

function ausgabeText(v) {
  return [v.titel, (v.autoren || []).join("; "), v.verlag, v.auflage, v.erscheinungsjahr,
    v.isbn ? `ISBN ${v.isbn}` : "ohne ISBN"].filter(Boolean).join(" · ");
}

// Wählen allein sendet nichts, erst „Übernehmen“
function ausgabeWahl(b) {
  const auswahl = neu("select", { ariaLabel: "Ausgabe wählen" },
    neu("option", { value: "" }, "Ausgabe wählen …"),
    ...b.vorschlaege.map((v) => neu("option", { value: v.ausgabe }, ausgabeText(v))));
  auswahl.value = b.gewaehlt || "";
  const knopf = neu("button", { type: "button", className: "klein-knopf", disabled: true }, "Übernehmen");
  auswahl.addEventListener("change", () => {
    knopf.disabled = !auswahl.value || auswahl.value === b.gewaehlt;
  });
  knopf.addEventListener("click", () =>
    sende("/api/ausgabe", { exemplar: b.exemplar, ausgabe: auswahl.value }));
  const gewaehlt = b.vorschlaege.find((v) => v.ausgabe === b.gewaehlt);
  const text = gewaehlt ? `Gewählt: ${ausgabeText(gewaehlt)}` : "Keine ISBN am Buch?";
  return [neu("span", { className: "klein" }, text), auswahl, knopf];
}

function ohneScan(b) {
  const karte = neu("div", { className: "buch" }, ruecken(b), ...angaben(b));
  if (b.vorschlaege.length) {
    karte.append(...ausgabeWahl(b));
  } else if (b.bestaetigt) {
    karte.append(neu("span", { className: "klein" }, "Ausgabe bestätigt"));
  }
  return karte;
}

function wartetZeile(w) {
  const knopf = neu("button", { type: "button" }, "Nicht mehr merken");
  knopf.addEventListener("click", () => sende("/api/vergessen", { kennung: w.kennung }));
  return neu("li", {}, [`ISBN ${w.isbn}`, w.titel, w.autor].filter(Boolean).join(" · "), " ", knopf);
}

function buchKnopf(b, passt, pfad, daten) {
  const knopf = neu("button", { type: "button", className: passt ? "buch passt" : "buch" },
    ruecken(b), ...angaben(b));
  knopf.addEventListener("click", () => sende(pfad, { ...daten, exemplar: b.exemplar }));
  return knopf;
}

const wahlKnopf = (z, b, passt) =>
  buchKnopf(b, passt, "/api/klaeren", { kennung: z.kennung, wahl: "exemplar" });
const zuordnenKnopf = (h, b, passt) =>
  buchKnopf(b, passt, "/api/heft/zuordnen", { kennung: h.kennung });

// Passende Bücher zuerst, die übrigen zum Aufklappen
function buecherWahl(x, passend, weitere, knopf, offen, zu = false) {
  const teile = [];
  if (passend.length) {
    teile.push(neu("div", { className: "buecher" }, ...passend.map((b) => knopf(x, b, true))));
  }
  if (weitere.length) {
    const alle = neu("div", { className: "buecher" }, ...weitere.map((b) => knopf(x, b, false)));
    const klapp = neu("details", { open: offen.has(x.kennung) || (!passend.length && !zu) },
      neu("summary", {}, `Andere Bücher ohne Scan (${weitere.length})`), alle);
    klapp.addEventListener("toggle", () => (klapp.open ? offen.add(x.kennung) : offen.delete(x.kennung)));
    teile.push(klapp);
  }
  return teile;
}

function heft(h, offen) {
  const teil = neu("div", { className: "heft" },
    neu("h3", {}, h.nummer),
    h.name ? neu("p", {}, h.name) : null);
  if (h.vorschlag) {
    teil.append(neu("p", {},
      `Laut Katalog: ${[h.vorschlag.titel, h.vorschlag.autor].filter(Boolean).join(" – ")}`));
    teil.append(neu("p", {}, `Reihe: ${h.vorschlag.reihe}`));
    if (h.passend.length || h.weitere.length) {
      teil.append(
        neu("p", {}, "Welches Buch ist es? Antippen bestätigt Titel, Autor, Reihe und Nummer."),
        ...buecherWahl(h, h.passend, h.weitere, zuordnenKnopf, offen),
        neu("p", { className: "klein" }, "Nicht dabei? Dann muss das Heft erst fotografiert werden."));
    } else {
      teil.append(neu("p", { className: "klein" },
        "Kein Buch dieses Kastens steht zur Wahl. Das Heft muss erst fotografiert werden."));
    }
  }
  const knopf = neu("button", { type: "button" }, "Abhaken");
  knopf.addEventListener("click", () => sende("/api/heft/abhaken", { kennung: h.kennung }));
  teil.append(neu("p", { className: "knoepfe" }, knopf));
  return teil;
}

function klaerKnopf(z, wahl, text) {
  const knopf = neu("button", { type: "button" }, text);
  knopf.addEventListener("click", () => sende("/api/klaeren", { kennung: z.kennung, wahl }));
  return knopf;
}

function waehleIsbn(z, w) {
  tonAn();
  sende("/api/isbn", { kennung: z.kennung, isbn: w.isbn });
}

// Je ISBN ein Knopf; `mitTasten` zeigt die Ziffern dazu
function isbnWahl(z, mitTasten) {
  return z.wahl.map((w, i) => {
    const knopf = neu("button", { type: "button", className: "isbn" },
      mitTasten ? neu("kbd", {}, String(i + 1)) : null,
      neu("span", {},
        w.titel ? neu("strong", {}, w.titel) : null,
        w.verlag || w.jahr ? neu("span", {}, [w.verlag, w.jahr].filter(Boolean).join(" · ")) : null,
        neu("span", { className: w.titel ? "klein" : "" }, `ISBN ${w.isbn}`),
        w.gescannt ? neu("span", { className: "gescannt" }, "schon gescannt") : null));
    knopf.addEventListener("click", () => waehleIsbn(z, w));
    return knopf;
  });
}

const tastenText = (z) => {
  const ziffern = z.wahl.map((_, i) => i + 1);
  return `Antippen oder Taste ${ziffern.slice(0, -1).join(", ")} oder ${ziffern[ziffern.length - 1]}.`;
};

function auswahlFrage(z, mitTasten) {
  return neu("div", { className: "frage" },
    neu("h3", {}, "Mehrere ISBN – welche ist es?"),
    neu("div", { className: "wahl-isbn" }, ...isbnWahl(z, mitTasten)),
    mitTasten ? neu("p", { className: "klein" }, tastenText(z)) : null,
    neu("p", { className: "knoepfe" }, klaerKnopf(z, "verwerfen", "Verwerfen")));
}

const GRUND = {
  mehrere: "Mehrere Bücher passen. Welches ist es?",
  zweites: "Schon gescannt, aber noch ein Buch passt. Gibt es ein zweites?",
  keines: "Kein Buch passt. Ist es eines davon?",
};

function frage(z, offen) {
  const teil = neu("div", { className: "frage" },
    neu("h3", {}, `ISBN ${z.isbn}`),
    z.titel ? neu("p", {}, `Laut Katalog: ${[z.titel, z.autor].filter(Boolean).join(" – ")}`) : null,
    neu("p", {}, z.anderswo ? `Diese ISBN steht schon in ${z.anderswo}. Ist das ein zweites Exemplar?`
      : GRUND[z.grund] || GRUND.keines));
  // Steht die ISBN anderswo, sind die übrigen Bücher hier die Ausnahme und bleiben zugeklappt
  teil.append(...buecherWahl(z, z.kandidaten, z.weitere, wahlKnopf, offen, Boolean(z.anderswo)));
  if (!z.neu) {
    teil.append(neu("p", { className: "klein" },
      "„Neues Buch“ gibt es hier nicht: Ein Buch ohne Scan hat diese ISBN, der Server ordnet den Scan ihm zu."));
  }
  teil.append(neu("p", { className: "knoepfe" },
    z.neu ? klaerKnopf(z, "neu", "Neues Buch") : null, klaerKnopf(z, "verwerfen", "Verwerfen")));
  return teil;
}
const aufgeklappt = new Set();

function kastenName(k) {
  return k.raum ? `${k.kasten} (${k.raum})` : k.kasten;
}

function starte(kasten, raum, boden) {
  tonAn(); // Der Klick erlaubt dem Browser die Töne
  sende("/api/start", { kasten, raum, boden, sammlung: kennungGezeigt });
}

// Was die Zeichnung als gewählt hervorhebt
const zuletztGewaehlt = (stand) => stand.gemerkter_kasten &&
  { kasten: stand.gemerkter_kasten[0], boden: stand.gemerktes_fach };

function sammlungsWahl(stand) {
  $("sammlungen").hidden = stand.sammlungen.length < 2;
  zeichne("sammlungen", stand.sammlungen, () => [neu("span", {}, "Sammlung wählen:"),
    ...stand.sammlungen.map((s) => {
      const k = neu("button", { type: "button", className: s.aktiv ? "haupt" : "" },
        s.name || `Sammlung ${s.nummer + 1} (nicht verbunden)`);
      k.setAttribute("aria-pressed", String(s.aktiv));
      k.addEventListener("click", () => sende("/api/sammlung", { nummer: s.nummer }));
      return k;
    })]);
}

function wahl(stand) {
  tasten = null;
  const offen = stand.zweifel_offen;
  $("wahl-wartend").textContent = [
    stand.wartend ? wartenText(stand.wartend) : null,
    offen ? `${offen} ${offen === 1 ? "Frage ist" : "Fragen sind"} offen` : null,
  ].filter(Boolean).join(" · ");
  sammlungsWahl(stand);
  if (editor && editor.sammlung !== kennungGezeigt) schliesseEditor();
  $("wahl-titel").textContent = mitPlan ? "Welches Fach scannst du?"
    : stand.plan_moeglich && !stand.kaesten.length ? "Noch kein Regal angelegt"
      : "Welchen Kasten scannst du?";
  $("regal-neu").hidden = !stand.plan_moeglich;
  $("ohne-regal").hidden = !(mitPlan && stand.kaesten.length);
  zeichne("plan", [stand.regale, stand.gemerkter_kasten, stand.gemerktes_fach], () =>
    planAnsicht(stand.regale, (kasten, boden) => starte(kasten, null, boden),
      (r) => oeffneEditor(zuletztGesehen, zuletztGesehen.regale.find((x) => x.regal === r.regal)),
      zuletztGewaehlt(stand)));
  const plaene = stand.abgelehnt.filter((a) => a.art.startsWith("regal_"));
  $("wahl-abgelehnt").hidden = !plaene.length;
  zeichne("wahl-abgelehnt", plaene, () => plaene.map((a) => abgelehntZeile(a, "Vom Server abgelehnt: ")));
  zeichne("kaesten", [stand.kaesten, stand.gemerkter_kasten], () => stand.kaesten.map((k) => {
    const knopf = neu("button", { type: "button" },
      neu("strong", {}, kastenName(k)),
      neu("span", {}, `${buecherText(k.buecher)}, ${k.ohne_scan} ohne Scan`),
      k.zweifel ? neu("span", {}, `, ${k.zweifel} offene ${k.zweifel === 1 ? "Frage" : "Fragen"}`) : null,
      k.hefte ? neu("span", {}, `, ${hefteText(k.hefte)}`) : null);
    const [kasten, raum] = stand.gemerkter_kasten || [];
    if (kasten === k.kasten && raum === k.raum) knopf.className = "haupt";
    knopf.addEventListener("click", () => starte(k.kasten, k.raum, null));
    return knopf;
  }));
}

const abgelehntText = (a) => {
  const was = a.art.startsWith("regal_") ? `Regal „${a.name}“`
    : a.isbn ? `ISBN ${a.isbn}` : a.art === "angabe_korrigiert" ? "Angabe" : "Ausgabe";
  return `${was}: ${a.meldung}`;
};

// Ein abgelehnter Regalplan lässt sich ausblenden; abgelehnte Scans bleiben stehen
function abgelehntZeile(a, vorsatz = "") {
  const zeile = neu("li", {}, `${vorsatz}${abgelehntText(a)}`);
  if (a.art.startsWith("regal_")) {
    const knopf = neu("button", { type: "button", className: "leise" }, "Ausblenden");
    knopf.addEventListener("click", () => sende("/api/abgelehnt/weg", { kennung: a.kennung }));
    zeile.append(" ", knopf);
  }
  return zeile;
}

// Der ganze Weg zum gewählten Fach, groß über dem Kamerabild
function fachGross(stand) {
  const o = stand.ort;
  $("fach-gross").hidden = !o;
  $("fach-name").textContent = !o ? "" : o.buchstabe
    ? `${fachName(o.boden)} · Kasten ${o.buchstabe}` : `Kasten ${kastenName(stand.kasten)}`;
  $("fach-weg").textContent = o && o.name ? `${o.name} · ${o.zimmer} · ${o.wohnung}` : "";
  const regal = o && stand.regale.find((r) => r.regal === o.regal);
  zeichne("regal-klein", [regal, o], () => regal ? [
    neu("p", { className: "klein" }, "Anderes Fach? Antippen, ab dann gehören die Bücher dorthin."),
    regalZeichnung(regal, { aktiv: o, tippe: (kasten, boden) => starte(kasten, null, boden) }),
  ] : []);
}

// Der Bildstrom beginnt erst, wenn die Kamera offen ist, und endet mit ihr
function bildstrom(laeuft) {
  const an = $("bild").hasAttribute("src");
  if (laeuft && !an) $("bild").src = `/kamera?n=${Date.now()}`;
  else if (!laeuft && an) $("bild").removeAttribute("src");
}

function scannen(stand) {
  const lage = `lage${stand.spiegeln}`;
  if ($("bild").className !== lage) $("bild").className = lage;
  for (const name of ["kern", "rahmen"]) {
    const [breite, hoehe] = stand.fenster[name];
    $(name).style.width = `${breite * 100}%`;
    $(name).style.height = `${hoehe * 100}%`;
    $(name).classList.toggle("liegt", stand.kamera.liegt);
  }
  $("kamera-hinweis").textContent = stand.kamera.fehler || stand.kamera.hinweis;

  const m = stand.meldungen[stand.meldungen.length - 1];
  const art = m ? m.ton || "" : "";
  $("zuletzt").className = `karte ${art}`;
  $("kopf").textContent = m ? m.kopf : "Buch vor die Kamera halten";
  zeichne("treffer", m || null, () => {
    if (!m) return [];
    const text = neu("div", {},
      m.exemplar && (m.titel || !m.exemplar.startsWith("neu:"))
        ? neu("p", { className: "titel" }, m.titel || "Titel nicht gelesen") : null,
      m.autor ? neu("p", {}, m.autor) : null,
      m.exemplar ? neu("p", {}, platz(m)) : null,
      m.katalog ? neu("p", {}, `Laut Katalog: ${m.katalog}`) : null,
      m.heft || m.isbn ? neu("p", { className: m.heft ? "titel" : "klein" }, m.heft || `ISBN ${m.isbn}`) : null);
    return [neu("div", { className: "treffer" }, m.exemplar && m.bild ? ruecken(m) : null, text)];
  });

  fachGross(stand);
  const z = stand.zaehler;
  $("gescannt").textContent = z.gescannt;
  $("buecher").textContent = z.buecher + z.neu;
  $("im-fach").textContent = z.fach === null ? "" : `, ${z.fach} in diesem Fach`;
  tasten = stand.auswahl;
  zeichne("auswahl", stand.auswahl, () => stand.auswahl ? [
    neu("div", { className: "wahl-isbn" }, ...isbnWahl(stand.auswahl, true)),
    neu("p", { className: "klein" }, `${tastenText(stand.auswahl)} Ohne Wahl bleibt die Frage für den Schluss.`),
  ] : []);
  $("zweifel-zahl").hidden = !z.zweifel;
  $("zweifel-zahl").textContent =
    `${z.zweifel} ${z.zweifel === 1 ? "offene Frage" : "offene Fragen"} – jetzt klären`;
  const kurz = (x) => x.wahl ? x.wahl.map((w) => w.isbn).join(" oder ") : x.titel ? `${x.isbn} · ${x.titel}` : x.isbn;
  zeichne("zweifel-liste", stand.zweifel.map(kurz), () => stand.zweifel.map((x) => neu("li", {}, kurz(x))));
  $("hefte-zahl").textContent = stand.hefte_offen ? `${hefteText(stand.hefte_offen)} – Liste am Schluss` : "";
  $("wartend").textContent = z.wartend ? wartenText(z.wartend) : "";
}

// Der Weg zu den offenen Fragen anderer Kästen
function andereFragen(stand) {
  $("andere-fragen").hidden = !stand.andere_fragen.length;
  zeichne("andere-fragen", stand.andere_fragen, () => [neu("span", {}, "Offene Fragen in anderen Kästen:"),
    ...stand.andere_fragen.map((a) => {
      const knopf = neu("button", { type: "button" }, `${a.name}: ${a.zahl}`);
      knopf.addEventListener("click", () =>
        sende("/api/fragen", { kasten: a.kasten, raum: a.raum, sammlung: kennungGezeigt }));
      return knopf;
    })]);
}

function abschluss(stand) {
  const z = stand.zaehler;
  // Nur die Fragen eines Kastens im Plan angesehen: Ohne Fach lässt sich nicht weiterscannen
  $("weiter").hidden = Boolean(stand.ort && stand.ort.buchstabe && !stand.ort.boden);
  andereFragen(stand);
  $("anderer").textContent = mitPlan ? "Anderes Fach" : "Anderer Kasten";
  $("stand-kurz").textContent = `${z.gescannt} von ${z.buecher + z.neu} gescannt` +
    (z.wartend ? `, ${wartenText(z.wartend)}` : "");
  $("zweifel-titel").textContent = `Offene Fragen (${stand.zweifel.length})`;
  tasten = stand.zweifel.find((x) => x.wahl) || null; // die oberste
  zeichne("zweifel", stand.zweifel, () => stand.zweifel.length
    ? stand.zweifel.map((x) => x.wahl
      ? auswahlFrage(x, x.kennung === tasten.kennung) : frage(x, aufgeklappt))
    : [neu("p", {}, "Keine Frage offen.")]);
  $("hefte-teil").hidden = !stand.hefte.length;
  $("hefte-titel").textContent = `Hefte ohne ISBN (${stand.hefte.length})`;
  zeichne("hefte", stand.hefte, () => stand.hefte.map((x) => heft(x, aufgeklappt)));
  zeichne("ohne", stand.ohne_scan, () => stand.ohne_scan.length
    ? stand.ohne_scan.map(ohneScan)
    : [neu("p", {}, "Alle Bücher dieses Kastens haben einen Scan.")]);
  $("wartet-teil").hidden = !stand.wartet_am_server.length;
  zeichne("wartet", stand.wartet_am_server, () => stand.wartet_am_server.map(wartetZeile));
  $("abgelehnt-teil").hidden = !stand.abgelehnt.length;
  zeichne("abgelehnt", stand.abgelehnt, () => stand.abgelehnt.map((a) => abgelehntZeile(a)));
}

function toene(stand) {
  const neue = stand.meldungen.filter((m) => letzteNummer !== null && m.nummer > letzteNummer);
  letzteNummer = stand.meldungen.reduce((hoch, m) => Math.max(hoch, m.nummer), letzteNummer || 0);
  neue.filter((m) => m.ton).forEach((m, i) => spiele(m.ton, i * 0.7));
}

let zuletztGesehen = null;

function ortKurz(stand) {
  if (!stand.kasten || stand.phase === "scannen") return ""; // beim Scannen steht er groß da
  const o = stand.ort;
  return o && o.buchstabe
    ? [o.name, `Kasten ${o.buchstabe}`, o.boden && fachName(o.boden)].filter(Boolean).join(" · ")
    : `Kasten ${kastenName(stand.kasten)}`;
}

function zeige(stand) {
  zuletztGesehen = stand;
  mitPlan = stand.regale.length > 0;
  kennungGezeigt = stand.sammlung ? stand.sammlung.kennung : null;
  toene(stand);
  $("sammlung").textContent = stand.sammlung ? `Sammlung ${stand.sammlung.name}` : "Sammlung unbekannt";
  $("ort").textContent = ortKurz(stand);
  $("hinweis").textContent = stand.server_hinweis || "";
  $("hinweis").hidden = !stand.server_hinweis;
  $("fremd").textContent = stand.fremd ? fremdText(stand.fremd) : "";
  $("fremd").hidden = !stand.fremd;
  if (Date.now() > meldungBis) $("meldung").hidden = true;
  $("ton").hidden = !(stand.phase === "scannen" && (!ton || ton.state !== "running"));
  if (stand.phase !== phase) {
    phase = stand.phase;
    for (const name of ["wahl", "scannen", "abschluss"]) $(name).hidden = name !== phase;
    gezeigt.clear();
    if (editor) schliesseEditor();
    window.scrollTo(0, 0);
  }
  bildstrom(phase === "scannen" && stand.kamera.laeuft);
  ({ wahl, scannen, abschluss })[phase](stand);
}

async function frageAb() {
  try {
    const antwort = await fetch("/api/stand");
    if (!antwort.ok) throw new Error(String(antwort.status));
    zeige(await antwort.json());
  } catch {
    zeigeMeldung("Das Programm ist nicht erreichbar.");
  }
  setTimeout(frageAb, ABSTAND_MS);
}

for (const [id, pfad] of [["fertig", "/api/fertig"], ["weiter", "/api/weiter"], ["anderer", "/api/kaesten"],
  ["neu-laden", "/api/kaesten"], ["spiegeln", "/api/spiegeln"], ["schaerfe", "/api/schaerfe"],
  ["zweifel-zahl", "/api/fertig"]]) {
  $(id).addEventListener("click", () => {
    tonAn();
    sende(pfad);
  });
}
$("ton").addEventListener("click", tonAn);
$("regal-neu").addEventListener("click", () => oeffneEditor(zuletztGesehen, null));
$("editor").addEventListener("submit", (e) => {
  e.preventDefault();
  speichereRegal(false);
});
document.addEventListener("keydown", (e) => {
  if (!tasten || e.repeat || e.ctrlKey || e.altKey || e.metaKey || !/^[1-9]$/.test(e.key)) return;
  if (e.target.closest?.("select, input, textarea") || Date.now() < tasteBis) return;
  const w = tasten.wahl[Number(e.key) - 1];
  if (!w) return;
  e.preventDefault();
  tasteBis = Date.now() + TASTE_PAUSE_MS;
  waehleIsbn(tasten, w);
});
frageAb();
