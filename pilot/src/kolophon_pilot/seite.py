"""Die Seite zu einem Boden: Fotos mit Nummern und je Buch sein Rückenbild.

Eine Datei ohne Netz und ohne Skript; die Bilder stecken darin.
"""
import base64
from html import escape
from pathlib import Path

from kolophon_core.schwellen import Grenzen
from kolophon_pipeline import bilder
from kolophon_pipeline.ablage import OrdnerAblage

from .vorlage import Boden

_FOTO_KANTE = 1600

_STIL = """
:root { color-scheme: light dark; --grund: #ffffff; --text: #1a1a1a; --leise: #555555; --linie: #c8c8c8; }
@media (prefers-color-scheme: dark) {
  :root { --grund: #16181b; --text: #e8e8e8; --leise: #aaaaaa; --linie: #454a50; }
}
body { background: var(--grund); color: var(--text); font: 16px/1.4 system-ui, sans-serif; margin: 1.5rem; }
.foto { position: relative; display: inline-block; max-width: 100%; margin: 0 0 1rem; }
.foto img { display: block; max-width: 100%; height: auto; }
.fund { position: absolute; border: 2px solid #ffd000; box-sizing: border-box; }
.fund b { position: absolute; left: 0; top: 0; background: #ffd000; color: #000000; padding: 0 3px; font-size: 13px; }
table { border-collapse: collapse; width: 100%; }
th, td { border-bottom: 1px solid var(--linie); padding: .4rem .6rem; text-align: left; vertical-align: middle; }
td img { max-width: 32rem; width: 100%; height: auto; }
.leise { color: var(--leise); }
"""


def _bild(daten: bytes, alt: str) -> str:
    return f'<img alt="{escape(alt)}" src="data:image/jpeg;base64,{base64.b64encode(daten).decode()}">'


def _ruecken(ablage: OrdnerAblage, sammlung: str, sha: str | None) -> str:
    daten = sha and (ablage.lesen(sammlung, f"bilder/gross/{sha}.jpg")
                     or ablage.lesen(sammlung, f"bilder/{sha}.jpg"))
    return _bild(daten, "Buchrücken") if daten else '<span class="leise">kein Bild</span>'


def _foto(ablage: OrdnerAblage, sammlung: str, boden: Boden, foto: dict, funde: dict,
          grenzen: Grenzen) -> str:
    try:
        bild = bilder.oeffnen(ablage.lesen(sammlung, foto["datei"]) or b"", grenzen.bild_pixel)
    except bilder.BildUnlesbar:
        return '<p class="leise">Ein Foto lässt sich nicht lesen.</p>'
    daten = bilder.jpeg(bilder.verkleinert(bild, _FOTO_KANTE))
    marken = []
    for buch in boden.buecher:
        for z in (funde[f] for f in buch.funde):
            if z["bild"] != foto["bild"]:
                continue
            lage = (f"left:{z['x']:.2%};top:{z['y']:.2%};"
                    f"width:{z['breite']:.2%};height:{z['hoehe']:.2%}")
            marken.append(f'<span class="fund" style="{lage}"><b>{escape(buch.zeile["nr"])}</b></span>')
    return f'<div class="foto">{_bild(daten, "Foto des Regalbodens")}{"".join(marken)}</div>'


def schreibe(ziel: Path, boden: Boden, *, ablage: OrdnerAblage, sammlung: str, funde: dict,
             grenzen: Grenzen) -> None:
    zeilen = []
    for buch in boden.buecher:
        z = {n: escape(w) for n, w in buch.zeile.items()}
        zeilen.append(
            f"<tr><td>{z['nr']}</td><td>{_ruecken(ablage, sammlung, buch.ruecken_sha256)}</td>"
            f"<td>{z['gelesener_titel']}<br><span class=\"leise\">{z['gelesener_autor']}</span></td>"
            f"<td>{z['bestimmter_titel']}<br><span class=\"leise\">{z['bestimmter_autor']}</span></td>"
            f"<td>{z['sprache']}</td></tr>")
    hinweis = ""
    if boden.gescheitert:
        hinweis = (f"<p><b>{boden.gescheitert} Foto(s) ließen sich nicht verarbeiten.</b> Bücher darauf, "
                   "die unten fehlen, gelten als übersehen.</p>")
    fotos = "".join(_foto(ablage, sammlung, boden, f, funde, grenzen) for f in boden.fotos.values())
    titel = f"Boden {escape(boden.name)}"
    ziel.parent.mkdir(parents=True, exist_ok=True)
    ziel.write_text(
        '<!doctype html>\n<html lang="de-AT"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        "<meta http-equiv=\"Content-Security-Policy\" "
        "content=\"default-src 'none'; img-src data:; style-src 'unsafe-inline'\">"
        f"<title>{titel}</title><style>{_STIL}</style></head><body><h1>{titel}</h1>"
        f"<p>Je Zeile in <b>{escape(boden.name)}.csv</b> ein Kreuz. Die Nummern auf den Fotos sind die "
        "Spalte nr. Ein Buch ohne Nummer ist eine neue Zeile mit einem Kreuz bei übersehen.</p>"
        f"{hinweis}{fotos}<table><thead><tr><th>nr</th><th>Rücken</th><th>gelesen</th>"
        f"<th>bestimmt</th><th>Sprache</th></tr></thead><tbody>{''.join(zeilen)}</tbody></table>"
        "</body></html>\n", encoding="utf-8")
