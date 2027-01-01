"""Die Seite zu einem Boden: Fotos mit Nummern und je Buch sein Rückenbild.

Eine Datei ohne Netz und ohne Skript; die Bilder stecken darin.
"""
import base64
from html import escape
from pathlib import Path

from kolophon_core.schwellen import Grenzen
from kolophon_pipeline import bilder
from kolophon_pipeline.ablage import OrdnerAblage

from .vorlage import Boden, Gesammelt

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
.fremd { border: 1px dashed #ffd000; opacity: .55; }
.fremd b { font-weight: normal; font-size: 11px; }
.ruecken { display: flex; align-items: center; gap: .6rem; }
.ruecken img { flex: none; width: 28rem; max-width: 40vw; }
.ruecken input:checked + img { transform: rotate(180deg); }
.ruecken span { color: var(--leise); font-size: .85rem; white-space: nowrap; }
table { border-collapse: collapse; width: 100%; }
th, td { border-bottom: 1px solid var(--linie); padding: .4rem .6rem; text-align: left; vertical-align: middle; }
td img { max-width: 32rem; width: 100%; height: auto; }
.leise { color: var(--leise); }
"""


def _bild(daten: bytes, alt: str) -> str:
    return f'<img alt="{escape(alt)}" src="data:image/jpeg;base64,{base64.b64encode(daten).decode()}">'


def _ruecken(ablage: OrdnerAblage, sammlung: str, sha: str | None) -> str:
    """Das Rückenbild; der Haken daneben dreht ein kopfstehendes um, ohne Skript."""
    daten = sha and (ablage.lesen(sammlung, f"bilder/gross/{sha}.jpg")
                     or ablage.lesen(sammlung, f"bilder/{sha}.jpg"))
    if not daten:
        return '<span class="leise">kein Bild</span>'
    return (f'<label class="ruecken"><input type="checkbox">{_bild(daten, "Buchrücken")}'
            "<span>drehen</span></label>")


def _marke(boden: Boden, fund: dict, nummer: tuple[str, str] | None) -> str:
    """Der Rahmen um einen Rücken: eigene mit Nummer, die anderer Böden blass mit deren Namen."""
    lage = (f"left:{fund['x']:.2%};top:{fund['y']:.2%};"
            f"width:{fund['breite']:.2%};height:{fund['hoehe']:.2%}")
    name, nr = nummer or (None, "?")
    if name == boden.name:
        art, text = "fund", nr
    else:
        art, text = "fund fremd", name or "?"
    return f'<span class="{art}" style="{lage}"><b>{escape(text)}</b></span>'


def _foto(ablage: OrdnerAblage, sammlung: str, boden: Boden, foto: dict, alle: Gesammelt,
          grenzen: Grenzen) -> str:
    try:
        bild = bilder.oeffnen(ablage.lesen(sammlung, foto["datei"]) or b"", grenzen.bild_pixel)
    except bilder.BildUnlesbar:
        return '<p class="leise">Ein Foto lässt sich nicht lesen.</p>'
    daten = bilder.jpeg(bilder.verkleinert(bild, _FOTO_KANTE))
    marken = "".join(_marke(boden, f, alle.nummern.get(kennung))
                     for kennung, f in alle.funde.items() if f["bild"] == foto["bild"])
    return f'<div class="foto">{_bild(daten, "Foto des Regalbodens")}{marken}</div>'


def _hinweise(boden: Boden, alle: Gesammelt) -> str:
    hinweise = ""
    if boden.gescheitert:
        hinweise += (f"<p><b>{boden.gescheitert} Foto(s) von {escape(boden.kasten)} ließen sich nicht "
                     "verarbeiten.</b> Bücher darauf, die unten fehlen, gelten als übersehen.</p>")
    elif not boden.buecher and not any(f["bild"] in boden.fotos for f in alle.funde.values()):
        hinweise += ("<p><b>Auf diesen Fotos wurde kein Buch gefunden.</b> Stehen welche darauf, "
                     "gelten sie als übersehen.</p>")
    return hinweise


def schreibe(ziel: Path, boden: Boden, alle: Gesammelt, *, ablage: OrdnerAblage, sammlung: str,
             grenzen: Grenzen) -> None:
    zeilen = []
    for buch in boden.buecher:
        z = {n: escape(w) for n, w in buch.zeile.items()}
        zeilen.append(
            f"<tr><td>{z['nr']}</td><td>{_ruecken(ablage, sammlung, buch.ruecken_sha256)}</td>"
            f"<td>{z['gelesener_titel']}<br><span class=\"leise\">{z['gelesener_autor']}</span></td>"
            f"<td>{z['bestimmter_titel']}<br><span class=\"leise\">{z['bestimmter_autor']}</span></td>"
            f"<td>{z['sprache']}</td></tr>")
    fotos = "".join(_foto(ablage, sammlung, boden, f, alle, grenzen) for f in boden.fotos.values())
    titel = f"Boden {escape(boden.name)}"
    ziel.parent.mkdir(parents=True, exist_ok=True)
    ziel.write_text(
        '<!doctype html>\n<html lang="de-AT"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        "<meta http-equiv=\"Content-Security-Policy\" "
        "content=\"default-src 'none'; img-src data:; style-src 'unsafe-inline'\">"
        f"<title>{titel}</title><style>{_STIL}</style></head><body><h1>{titel}</h1>"
        f"<p>Je Zeile in <b>{escape(boden.name)}.csv</b> ein Kreuz. Die Nummern auf den Fotos sind die "
        "Spalte nr. Blass mit dem Namen eines Bodens sind Bücher, die auf dessen Blatt stehen; ein ? "
        "gehört zu keinem Buch. Ein Buch ohne Rahmen ist eine neue Zeile mit einem Kreuz bei "
        "übersehen.</p>"
        f"{_hinweise(boden, alle)}{fotos}<table><thead><tr><th>nr</th><th>Rücken</th>"
        f"<th>am Rücken gelesen</th><th>laut Katalog</th><th>Sprache</th></tr></thead>"
        f"<tbody>{''.join(zeilen)}</tbody></table>"
        "</body></html>\n", encoding="utf-8")
