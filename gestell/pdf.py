# /// script
# requires-python = ">=3.11"
# dependencies = ["markdown", "pillow"]
# ///
"""Setzt README.md, TEILE.md und licht/LOETEN.md samt Bildern zu scan-karton.pdf zusammen. Braucht Google Chrome."""

import re, subprocess, tempfile
from pathlib import Path
import markdown
from PIL import Image

d = Path(__file__).resolve().parent
NETZ = "https://github.com/tgd1975/kolophon/blob/main/gestell/"
TEILE = {"README.md": "karton", "TEILE.md": "teile", "licht/LOETEN.md": "loeten"}
STIL = """
@page { size: A4; margin: 16mm 16mm 18mm; @bottom-center { content: counter(page); font: 9pt "DejaVu Sans"; color: #666 } }
@page quer { size: A4 landscape; margin: 12mm }
body { font: 10pt/1.45 "DejaVu Sans", sans-serif; color: #222; margin: 0 }
section + section { break-before: page }
h1 { font-size: 20pt; margin: 0 0 4mm } h2 { font-size: 14pt; margin: 7mm 0 2mm } h3 { font-size: 11.5pt; margin: 5mm 0 1mm }
h1, h2, h3 { break-after: avoid } li { margin: 1mm 0 } p:has(img) { margin: 2mm 0 }
img { display: block; max-width: 100%; max-height: 105mm; margin: auto }
.teile img { max-height: 56mm } .loeten li { margin: 0.3mm 0; line-height: 1.35 } .loeten h2 { margin-top: 5mm } .loeten img { width: 100%; max-height: 215mm }
#loeten-schaltplan, #loeten-schritt-für-schritt { break-before: page }
.loeten h3 + p, .loeten h3 + p + p { break-inside: avoid } .loeten p:has(img) { break-after: avoid }
.loeten img[src*="12-messen"] { max-height: 90mm } .karton { line-height: 1.32 }
 section img.foto { width: auto; max-height: 66mm } section p:has(+ p > img.foto) { break-after: avoid } section p:has(> img.foto) { break-after: auto }
 .quer { page: quer; text-align: center } .quer img { max-height: 180mm; width: 100% }
table { border-collapse: collapse; margin: 3mm 0 } th, td { border: 1px solid #bbb; padding: 1mm 2.5mm; text-align: left }
tr { break-inside: avoid } th { background: #f0f0f0 } a { color: #1f5fa8; text-decoration: none }
pre { background: #f4f4f4; padding: 2mm; font-size: 7.5pt; white-space: pre-wrap } code { font-family: "DejaVu Sans Mono" }
"""


def foto(pfad, ordner):
    """Kleines JPEG auf Weiß: WebP legt Chrome unkomprimiert ins PDF, das wird zehnmal so groß."""
    bild = Image.open(pfad).convert("RGBA")
    bild.thumbnail((1000, 1000))
    weiss = Image.new("RGB", bild.size, "white")
    weiss.paste(bild, mask=bild.getchannel("A"))
    ziel = ordner / f"{pfad.stem}.jpg"
    weiss.save(ziel, quality=82)
    return ziel


def seite(datei, kennung, ordner):
    ort = (d / datei).parent
    anker = lambda s, _: re.sub(r"[^\w\- ]", "", s.lower()).replace(" ", "-")  # wie auf GitHub
    h = markdown.markdown(
        (d / datei).read_text(),
        extensions=["tables", "sane_lists", "toc", "fenced_code"],
        extension_configs={"toc": {"slugify": anker}},
        tab_length=3,
    )

    def verweis(m):
        ziel, _, anker = m[1].partition("#")
        if "://" in ziel:
            return m[0]
        rel = str((ort / ziel).resolve().relative_to(d)) if ziel else datei
        if rel in TEILE:  # steht selbst im PDF
            return f'href="#{TEILE[rel]}{"-" + anker if anker else ""}"'
        return f'href="{NETZ}{rel}"'

    h = re.sub(r'href="([^"]+)"', verweis, h)

    def bild(m):
        pfad = (ort / m[1]).resolve()
        return f'class="foto" src="{foto(pfad, ordner).as_uri()}"' if pfad.suffix == ".webp" else f'src="{pfad.as_uri()}"'

    h = re.sub(r'src="([^"]+)"', bild, h)
    h = re.sub(r'(<h\d) id="', rf'\1 id="{kennung}-', h)
    h = re.sub(r"<p>[^<]*<a [^>]*scan-karton\.pdf[^<]*</a></p>", "", h)  # der Verweis auf dieses PDF selbst
    if z := re.search(r'<p>(<img [^>]*karton\.svg"[^>]*>)</p>', h):  # die große Zeichnung: eigene Seite quer, am Ende
        h = h.replace(z[0], '<p><a href="#zeichnung">Zeichnung mit allen Maßen am Ende der Anleitung</a></p>')
        h += f'<div class="quer" id="zeichnung">{z[1]}</div>'
    return f'<section id="{kennung}" class="{kennung}">{h}</section>'


(d / "build").mkdir(exist_ok=True)
with tempfile.TemporaryDirectory(dir=d / "build") as t:  # steht in .gitignore, falls einmal etwas liegen bleibt
    quelle = Path(t) / "scan-karton.html"
    inhalt = "".join(seite(*s, Path(t)) for s in TEILE.items())
    fehlt = set(re.findall(r'href="#([^"]+)"', inhalt)) - set(re.findall(r'id="([^"]+)"', inhalt))
    assert not fehlt, f"Verweise ohne Ziel: {fehlt}"
    quelle.write_text(
        f'<!doctype html><html lang="de-AT"><meta charset="utf-8"><title>Scan-Karton</title><style>{STIL}</style>{inhalt}</html>'
    )
    subprocess.run(
        ["google-chrome", "--headless=new", "--disable-gpu", f"--user-data-dir={t}/profil", "--no-pdf-header-footer"]
        + [f"--print-to-pdf={d / 'scan-karton.pdf'}", quelle.as_uri()],
        check=True,
        capture_output=True,
        timeout=90,
    )
print("scan-karton.pdf", (d / "scan-karton.pdf").stat().st_size, "Bytes")
