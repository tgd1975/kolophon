"""Die Seiten zum Ansehen: je Buch eine und die Übersicht. Ohne Netz, die Bilder bleiben, wo sie sind.

Titel, Antworten und Überlegungen stammen aus Büchern, Katalogen und der KI: Alles wird maskiert, und die
Seiten dürfen kein fremdes Skript ausführen.
"""
import base64
import hashlib
import json
from collections.abc import Callable, Iterable
from datetime import datetime
from html import escape

from kolophon_core.lebenslauf import Bild, Eintrag, Lebenslauf

from . import worte

_STIL = """
:root { color-scheme: light dark; --grund: #f7f5f1; --blatt: #ffffff; --text: #1d1b18; --leise: #625d55;
  --linie: #d9d3c8; --marke: #8a4b1f; --mensch: #1f6b4a; --fehler: #a3261d; --rahmen: #ffd000; }
@media (prefers-color-scheme: dark) { :root { --grund: #151412; --blatt: #1f1d1a; --text: #ece8e1;
  --leise: #aaa398; --linie: #3a3630; --marke: #e0a070; --mensch: #7fcca5; --fehler: #ff9a8f; } }
* { box-sizing: border-box; }
body { background: var(--grund); color: var(--text); font: 16px/1.5 system-ui, sans-serif; margin: 0 auto;
  max-width: 62rem; padding: 1.5rem 1rem 4rem; overflow-wrap: anywhere; }
a { color: var(--marke); }
h1 { font-size: 1.6rem; line-height: 1.25; margin: .5rem 0 0; }
.leise { color: var(--leise); } .klein { font-size: .875rem; }
.zahlen { display: flex; flex-wrap: wrap; gap: .5rem 1.75rem; margin: 1rem 0; padding: 0; }
.zahlen div { display: flex; flex-direction: column-reverse; }
.zahlen dt { color: var(--leise); font-size: .8rem; } .zahlen dd { margin: 0; font-size: 1.25rem; font-weight: 600; }
.ruecken { display: block; max-width: 100%; max-height: 9rem; border: 1px solid var(--linie); }
ol { list-style: none; margin: 1.5rem 0 0; padding: 0; }
.eintrag { background: var(--blatt); border: 1px solid var(--linie); border-left: 4px solid var(--linie);
  margin: 0 0 .6rem; padding: .7rem .9rem; }
.eintrag h2 { font-size: 1rem; margin: 0; } .eintrag p { margin: .15rem 0; }
.eintrag time { color: var(--leise); font-size: .875rem; }
.eingabe { border-left-color: var(--mensch); } .fassung { border-left-color: var(--marke); }
.gescheitert { border-left-color: var(--fehler); } .gescheitert h2 { color: var(--fehler); }
.frueher { border-style: dashed; }
.bilder { display: flex; flex-wrap: wrap; gap: .75rem; margin-top: .5rem; }
figure { margin: 0; max-width: 100%; } figcaption { color: var(--leise); font-size: .8rem; }
figure img { display: block; max-width: 100%; max-height: 20rem; }
.foto { position: relative; display: inline-block; } .foto span { position: absolute; border: 3px solid var(--rahmen);
  outline: 1px solid #000000; }
pre { white-space: pre-wrap; overflow-wrap: anywhere; font-size: .85rem; max-height: 30rem; overflow: auto;
  border: 1px solid var(--linie); padding: .6rem; margin: .4rem 0; }
summary { cursor: pointer; color: var(--marke); font-size: .9rem; }
input { font: inherit; width: 100%; padding: .6rem .7rem; color: inherit; background: var(--blatt);
  border: 1px solid var(--leise); }
.buch { display: grid; grid-template-columns: 8rem 1fr; gap: .9rem; align-items: center; padding: .6rem 0;
  border-bottom: 1px solid var(--linie); }
.buch[hidden] { display: none; } .buch img { max-width: 8rem; max-height: 3.5rem; } .buch p { margin: 0; }
@media (max-width: 32rem) { .buch { grid-template-columns: 1fr; gap: .3rem; } }
"""
_SUCHE = """
const feld = document.querySelector("input"), zahl = document.querySelector("output");
const buecher = [...document.querySelectorAll(".buch")];
const glatt = t => t.toLowerCase().normalize("NFD").replace(/\\p{M}/gu, "");
const texte = buecher.map(b => glatt(b.dataset.suche));
const suche = () => {
  const worte = glatt(feld.value).split(/\\s+/).filter(Boolean);
  let sichtbar = 0;
  buecher.forEach((b, i) => { b.hidden = !worte.every(w => texte[i].includes(w)); sichtbar += !b.hidden; });
  zahl.textContent = sichtbar === 1 ? "1 Buch" : `${sichtbar} Bücher`;
};
feld.addEventListener("input", suche);
suche();
"""
# Länger zeigt die Seite einen Text nicht; ganz steht er in der JSON-Datei
_ZEICHEN = 20_000

Adresse = Callable[[str], str | None]  # Datei ab dem Ordner der Sammlung -> Adresse, None: fehlt


def _blatt(titel: str, rumpf: str, skript: str = "") -> str:
    erlaubt = ""
    if skript:
        summe = base64.b64encode(hashlib.sha256(skript.encode()).digest()).decode()
        erlaubt, skript = f"; script-src 'sha256-{summe}'", f"<script>{skript}</script>"
    return (
        '<!doctype html>\n<html lang="de-AT"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        '<meta name="referrer" content="no-referrer"><meta http-equiv="Content-Security-Policy" '
        f"content=\"default-src 'none'; img-src 'self' file:; style-src 'unsafe-inline'; base-uri 'none'; "
        f"form-action 'none'{erlaubt}\">"
        f"<title>{escape(titel)}</title><style>{_STIL}</style></head><body>{rumpf}{skript}</body></html>\n")


def _wann(zeitpunkt: datetime) -> str:
    z = zeitpunkt.astimezone()
    return (f'<time datetime="{z.isoformat()}">{z.day}.{z.month}.{z.year}, {z:%H:%M} Uhr</time>')


def _bild(b: Bild, adresse: Adresse) -> str:
    name = escape(worte.BILDER[b.art])
    ziel = adresse(b.datei)
    if ziel is None:
        return f'<figure><figcaption>{name}: Datei fehlt</figcaption></figure>'
    ziel = escape(ziel)
    rahmen = ""
    if b.rahmen:
        x, y, breite, hoehe = b.rahmen
        rahmen = f'<span style="left:{x:.2%};top:{y:.2%};width:{breite:.2%};height:{hoehe:.2%}"></span>'
    return (f'<figure><a class="foto" href="{ziel}"><img loading="lazy" alt="{name}" src="{ziel}">{rahmen}</a>'
            f"<figcaption>{name}</figcaption></figure>")


def _mehr(name: str, text: str | None) -> str:
    if not text:
        return ""
    gekuerzt = "\n… gekürzt, ganz in der JSON-Datei" if len(text) > _ZEICHEN else ""
    return f"<details><summary>{escape(name)}</summary><pre>{escape(text[:_ZEICHEN])}{gekuerzt}</pre></details>"


def promptdatei(sha256: str) -> str:
    return f"prompt-{sha256}.txt"


def _eintrag(e: Eintrag, adresse: Adresse) -> str:
    d, klassen = e.daten, ["eintrag", e.art]
    if e.art == "gefragt" and not d["gueltig"]:
        klassen.append("gescheitert")
    frueher = ""
    if e.frueher:
        klassen.append("frueher")
        frueher = '<p class="leise">Gehört inzwischen zu einem anderen Buch.</p>'
    wann = _wann(e.zeitpunkt)
    if e.art == "fassung" and not d["zeit_bekannt"]:
        wann = f'<span class="leise klein">mit Belegen bis {wann}</span>'
    zeilen = "".join(f"<p>{escape(z)}</p>" for z in worte.zeilen(e))
    mehr = ""
    if e.art == "gefragt":
        wortlaut = d["antwort"]
        if wortlaut is not None and not isinstance(wortlaut, str):
            wortlaut = json.dumps(wortlaut, ensure_ascii=False, indent=1)
        mehr = (_mehr("Frage", d["text"]) + _mehr("Überlegung der KI", d["gedanken"])
                + _mehr("Antwort im Wortlaut", wortlaut))
        if d["prompt_sha256"]:
            mehr += f'<p class="klein"><a href="{escape(promptdatei(d["prompt_sha256"]))}">Prompt im Wortlaut</a></p>'
    elif e.art == "nachgeschlagen":
        mehr = _mehr("Abfrage", d["anfrage"]) + _mehr("Antwort des Katalogs", d["rohantwort"])
    elif e.art == "fassung" and d["programm"]:
        mehr = f'<p class="leise klein">Programm {escape(d["programm"])}</p>'
    bilder = "".join(_bild(b, adresse) for b in e.bilder)
    return (f'<li class="{" ".join(klassen)}"><h2>{escape(worte.titel(e))}</h2>{wann}{frueher}'
            f'{zeilen}{f"<div class=bilder>{bilder}</div>" if bilder else ""}{mehr}</li>')


def _name(l: Lebenslauf) -> str:
    return l.jetzt["titel"] or "Ohne Titel"


def _wo(l: Lebenslauf) -> str:
    return worte.ort(l.jetzt["standort"]) if l.jetzt["vorhanden"] else "gibt es nicht mehr"


def _zahlen(l: Lebenslauf) -> str:
    k = l.kennzahlen
    werte = (("Sichtungen", k["sichtungen"]), ("KI-Aufrufe", k["versuche"]), ("davon gescheitert", k["gescheitert"]),
             ("Korrekturen", k["korrekturen"]), ("Umzüge", k["umzuege"]),
             ("KI-Kosten in US-Dollar", f"{k['kosten_usd']:.4f}".replace(".", ",")))
    return '<dl class="zahlen">' + "".join(f"<div><dt>{n}</dt><dd>{w}</dd></div>" for n, w in werte) + "</dl>"


def buch(l: Lebenslauf, adresse: Adresse) -> str:
    bild = l.bild and adresse(l.bild)
    ruecken = f'<img class="ruecken" alt="Buchrücken" src="{escape(bild)}">' if bild else ""
    stand = ", ".join(filter(None, (
        _wo(l), worte.status(l.jetzt["status"]),
        "von Hand bestätigt" if l.jetzt["bestaetigt"] else l.jetzt["erkennung"])))
    eintraege = "".join(_eintrag(e, adresse) for e in l.eintraege)
    return _blatt(_name(l), (
        f'<p class="klein"><a href="index.html">Alle Bücher</a></p>{ruecken}<h1>{escape(_name(l))}</h1>'
        f'<p>{escape(l.jetzt["autor"] or "")}</p><p class="leise">{escape(stand)}<br>'
        f'{escape(worte.ausgabe(l.jetzt["ausgabe"]))}</p>{_zahlen(l)}'
        f'<p class="klein"><a href="{escape(l.exemplar)}.json">Als JSON</a></p><ol>{eintraege}</ol>'))


def uebersicht(sammlung: str, alle: Iterable[Lebenslauf], adresse: Adresse) -> str:
    zeilen = []
    for l in sorted(alle, key=lambda l: (not l.jetzt["vorhanden"], _name(l).casefold(), l.exemplar)):
        bild = l.bild and (adresse(l.bild.replace("bilder/", "bilder/klein/", 1)) or adresse(l.bild))
        isbn = (l.jetzt["ausgabe"] or {}).get("isbn")
        status = worte.status(l.jetzt["status"])
        suche = " ".join(filter(None, (_name(l), l.jetzt["autor"], isbn, _wo(l), status)))
        k = l.kennzahlen
        zeilen.append(
            f'<div class="buch" data-suche="{escape(suche)}"><div>'
            + (f'<img loading="lazy" alt="" src="{escape(bild)}">' if bild else "")
            + f'</div><div><p><a href="{escape(l.exemplar)}.html">{escape(_name(l))}</a></p>'
            f'<p>{escape(l.jetzt["autor"] or "")}</p><p class="leise klein">{escape(_wo(l))}, '
            f'{k["sichtungen"]}-mal gesehen, {k["versuche"]} KI-Aufrufe, {k["korrekturen"]} Korrekturen, '
            f'{k["umzuege"]} Umzüge</p></div></div>')
    titel = f"Digitale Zwillinge: {sammlung}"
    return _blatt(titel, (
        f'<h1>{escape(titel)}</h1><p><label for="suche">Titel, Autor, ISBN oder Platz</label></p>'
        f'<input id="suche" type="search" autocomplete="off"><p><output for="suche">{len(zeilen)} Bücher</output></p>'
        f'{"".join(zeilen)}'), _SUCHE)
