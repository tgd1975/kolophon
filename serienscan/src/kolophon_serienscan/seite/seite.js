// Die Seite fragt den Stand ab und zeigt ihn. Alle Texte aus Server und Katalog gehen nur als Text
// in die Seite (textContent), nie als HTML.
"use strict";

const ABSTAND_MS = 250;
const $ = (id) => document.getElementById(id);
const gezeigt = new Map(); // je Bereich, was zuletzt gezeichnet wurde
let letzteNummer = null;
let phase = null;
let ton = null;
let meldungBis = 0;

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

// Töne: bestätigt (ein hoher), Zweifel (zwei tiefe, rau), schon gescannt (zwei kurze mittlere)
const TOENE = {
  ok: [[1760, 0, 0.13, "sine"]],
  zweifel: [[330, 0, 0.22, "square"], [220, 0.27, 0.35, "square"]],
  schon: [[880, 0, 0.06, "triangle"], [880, 0.11, 0.06, "triangle"]],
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
const wartenText = (n) => `${n} ${n === 1 ? "wartet" : "warten"} auf den Server`;

const platz = (b) => [
  b.boden ? `Boden ${b.boden}` : null,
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

function ohneScan(b) {
  const karte = neu("div", { className: "buch" }, ruecken(b), ...angaben(b));
  if (b.gewaehlt) {
    karte.append(neu("span", {}, "Ausgabe gewählt"));
  } else if (b.vorschlaege.length) {
    const auswahl = neu("select", { ariaLabel: "Ausgabe wählen" },
      neu("option", { value: "" }, "Ausgabe wählen …"),
      ...b.vorschlaege.map((v) => neu("option", { value: v.ausgabe }, ausgabeText(v))));
    auswahl.addEventListener("change", () => {
      if (auswahl.value) sende("/api/ausgabe", { exemplar: b.exemplar, ausgabe: auswahl.value });
    });
    karte.append(neu("span", { className: "klein" }, "Keine ISBN am Buch?"), auswahl);
  }
  return karte;
}

function wahlKnopf(z, b, passt) {
  const knopf = neu("button", { type: "button", className: passt ? "buch passt" : "buch" },
    ruecken(b), ...angaben(b));
  knopf.addEventListener("click", () =>
    sende("/api/klaeren", { kennung: z.kennung, wahl: "exemplar", exemplar: b.exemplar }));
  return knopf;
}

function klaerKnopf(z, wahl, text) {
  const knopf = neu("button", { type: "button" }, text);
  knopf.addEventListener("click", () => sende("/api/klaeren", { kennung: z.kennung, wahl }));
  return knopf;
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
    neu("p", {}, GRUND[z.grund] || GRUND.keines));
  if (z.kandidaten.length) {
    teil.append(neu("div", { className: "buecher" }, ...z.kandidaten.map((b) => wahlKnopf(z, b, true))));
  }
  if (z.weitere.length) {
    const alle = neu("div", { className: "buecher" }, ...z.weitere.map((b) => wahlKnopf(z, b, false)));
    const klapp = neu("details", { open: offen.has(z.kennung) || !z.kandidaten.length },
      neu("summary", {}, `Andere Bücher ohne Scan (${z.weitere.length})`), alle);
    klapp.addEventListener("toggle", () => (klapp.open ? offen.add(z.kennung) : offen.delete(z.kennung)));
    teil.append(klapp);
  }
  teil.append(neu("p", { className: "knoepfe" },
    klaerKnopf(z, "neu", "Neues Buch"), klaerKnopf(z, "verwerfen", "Verwerfen")));
  return teil;
}
const aufgeklappt = new Set();

function kastenName(k) {
  return k.raum ? `${k.kasten} (${k.raum})` : k.kasten;
}

function wahl(stand) {
  zeichne("kaesten", [stand.kaesten, stand.gemerkter_kasten], () => stand.kaesten.map((k) => {
    const knopf = neu("button", { type: "button" },
      neu("strong", {}, kastenName(k)),
      neu("span", {}, `${buecherText(k.buecher)}, ${k.ohne_scan} ohne Scan`),
      k.zweifel ? neu("span", {}, `, ${k.zweifel} Zweifel offen`) : null);
    const [kasten, raum] = stand.gemerkter_kasten || [];
    if (kasten === k.kasten && raum === k.raum) knopf.className = "haupt";
    knopf.addEventListener("click", () => {
      tonAn(); // Der Klick erlaubt dem Browser die Töne
      sende("/api/start", { kasten: k.kasten, raum: k.raum });
    });
    return knopf;
  }));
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
      m.exemplar ? neu("p", { className: "titel" }, m.titel || "Titel nicht gelesen") : null,
      m.autor ? neu("p", {}, m.autor) : null,
      m.exemplar ? neu("p", {}, platz(m)) : null,
      neu("p", { className: "klein" }, `ISBN ${m.isbn}`));
    return [neu("div", { className: "treffer" }, m.exemplar && m.bild ? ruecken(m) : null, text)];
  });

  const z = stand.zaehler;
  $("gescannt").textContent = z.gescannt;
  $("buecher").textContent = z.buecher;
  $("zweifel-zahl").textContent = z.zweifel ? `${z.zweifel} Zweifel – am Schluss klären` : "";
  zeichne("zweifel-liste", stand.zweifel.map((x) => [x.isbn, x.titel]), () =>
    stand.zweifel.map((x) => neu("li", {}, x.titel ? `${x.isbn} · ${x.titel}` : x.isbn)));
  $("wartend").textContent = z.wartend ? wartenText(z.wartend) : "";
}

function abschluss(stand) {
  const z = stand.zaehler;
  $("stand-kurz").textContent = `${z.gescannt} von ${z.buecher} gescannt` +
    (z.wartend ? `, ${wartenText(z.wartend)}` : "");
  $("zweifel-titel").textContent = `Zweifel (${stand.zweifel.length})`;
  zeichne("zweifel", stand.zweifel, () => stand.zweifel.length
    ? stand.zweifel.map((x) => frage(x, aufgeklappt))
    : [neu("p", {}, "Keine Zweifel offen.")]);
  zeichne("ohne", stand.ohne_scan, () => stand.ohne_scan.length
    ? stand.ohne_scan.map(ohneScan)
    : [neu("p", {}, "Alle Bücher dieses Kastens haben einen Scan.")]);
  $("abgelehnt-teil").hidden = !stand.abgelehnt.length;
  zeichne("abgelehnt", stand.abgelehnt, () => stand.abgelehnt.map((a) =>
    neu("li", {}, `${a.isbn ? `ISBN ${a.isbn}` : "Ausgabe"}: ${a.meldung}`)));
}

function toene(stand) {
  const neue = stand.meldungen.filter((m) => letzteNummer !== null && m.nummer > letzteNummer);
  letzteNummer = stand.meldungen.reduce((hoch, m) => Math.max(hoch, m.nummer), letzteNummer || 0);
  neue.filter((m) => m.ton).forEach((m, i) => spiele(m.ton, i * 0.7));
}

function zeige(stand) {
  toene(stand);
  const sammlung = stand.sammlung ? `Sammlung ${stand.sammlung.name}` : "";
  $("ort").textContent = [sammlung, stand.kasten ? `Kasten ${kastenName(stand.kasten)}` : ""]
    .filter(Boolean).join(" · ");
  $("hinweis").textContent = stand.server_hinweis || "";
  $("hinweis").hidden = !stand.server_hinweis;
  if (Date.now() > meldungBis) $("meldung").hidden = true;
  $("ton").hidden = !(stand.phase === "scannen" && (!ton || ton.state !== "running"));
  if (stand.phase !== phase) {
    phase = stand.phase;
    for (const name of ["wahl", "scannen", "abschluss"]) $(name).hidden = name !== phase;
    gezeigt.clear();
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
  ["neu-laden", "/api/kaesten"], ["spiegeln", "/api/spiegeln"], ["schaerfe", "/api/schaerfe"]]) {
  $(id).addEventListener("click", () => {
    tonAn();
    sende(pfad);
  });
}
$("ton").addEventListener("click", tonAn);
frageAb();
