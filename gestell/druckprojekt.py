# /// script
# requires-python = ">=3.11"
# dependencies = ["trimesh", "numpy"]
# ///
"""Schreibt scan-karton.3mf für Bambu Studio: zwei Platten (Kamera, Licht) für den P1P, alle Teile liegen druckfertig.

    uv run --script gestell/druckprojekt.py            # schreibt die Datei
    uv run --script gestell/druckprojekt.py --slicen   # dazu jede Platte ohne Fenster slicen, als Probe

Die Einstellungen kommen aus den Profilen des installierten Bambu Studio (Flatpak), abweichend nur ABWEICHEND.
"""

import json, subprocess, sys, tempfile, uuid, zipfile
from pathlib import Path
import numpy as np, trimesh

HIER = Path(__file__).resolve().parent
ZIEL = HIER / "scan-karton.3mf"
PROFILE = Path.home() / ".var/app/com.bambulab.BambuStudio/config/BambuStudio/system/BBL"
DRUCKER, PROZESS, FILAMENT = "Bambu Lab P1P 0.4 nozzle", "0.28mm Extra Draft @BBL P1P", "Bambu PLA Basic @BBL P1P"
FASSUNG = "02.09.01.70"  # Bambu Studio, mit dem das Format geprüft ist
ABWEICHEND = {"sparse_infill_density": "10%"}  # wenig Füllung: die Teile tragen nur Kamera und Leuchtleiste
BETT, SCHRITT, RAND, GESPERRT = 256.0, 256.0 * 1.2, 6.0, (18.0, 28.0)  # gesperrt: Ecke vorn links
# je Platte: (STL, x, y) der linken vorderen Ecke auf dem Bett
PLATTEN = [
    ("Kamera", [("koecher", 30, 55), ("gegenstreifen-kamera", 110, 55, 90), ("gegenstreifen-kamera", 135, 55, 90), ("abstandshalter", 160, 55, 90)]),
    ("Licht", [("halter", 30, 30), ("gegenstreifen-licht", 120, 30, 90), ("gegenstreifen-licht", 145, 30, 90), ("scheibe-poti-innen", 175, 30), ("scheibe-poti-aussen", 175, 70)]),
]
NS = uuid.UUID("5c0e9a52-3a0c-4b6f-9d0e-6b617274206e")
uid = lambda *k: str(uuid.uuid5(NS, "/".join(map(str, k))))
KOPF = (
    '<?xml version="1.0" encoding="UTF-8"?>\n<model unit="millimeter" xml:lang="de-AT" '
    'xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02" xmlns:BambuStudio="http://schemas.bambulab.com/package/2021" '
    'xmlns:p="http://schemas.microsoft.com/3dmanufacturing/production/2015/06" requiredextensions="p">\n'
)
REL = '<?xml version="1.0" encoding="UTF-8"?>\n<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">\n'
TYP = "http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"
NUR_PROFIL = {
    "type",
    "name",
    "inherits",
    "from",
    "setting_id",
    "instantiation",
    "include",
    "compatible_printers",
    "compatible_printers_condition",
    "compatible_prints",
    "compatible_prints_condition",
    "description",
    "filament_id",
    "url",
}

VERZEICHNIS = json.loads(PROFILE.with_suffix(".json").read_text(encoding="utf-8"))


def profil(art, name):
    """Ein Systemprofil, aufgelöst wie in Bambu Studio: erst das geerbte, dann die Vorlagen, dann die eigenen Werte."""
    pfade = {e["name"]: e["sub_path"] for e in VERZEICHNIS[f"{art}_list"]}
    lies = lambda n: json.loads((PROFILE / pfade[n]).read_text(encoding="utf-8"))
    d = lies(name)
    werte = profil(art, d["inherits"]) if d.get("inherits") else {}
    for v in d.get("include", []):
        werte.update({k: w for k, w in lies(v).items() if k not in NUR_PROFIL})
    werte.update(d)
    return werte


def einstellungen():
    m, p, f = profil("machine", DRUCKER), profil("process", PROZESS), profil("filament", FILAMENT)
    s = {k: v for q in (m, p, f) for k, v in q.items() if k not in NUR_PROFIL}
    s.update(ABWEICHEND)
    s.update(
        {
            "from": "project",
            "name": "project_settings",
            "printer_settings_id": DRUCKER,
            "print_settings_id": PROZESS,
            "filament_settings_id": [FILAMENT],
            "filament_ids": [f.get("filament_id", "")],
            "filament_colour": ["#F2F2F2"],
            "curr_bed_type": "Textured PEI Plate",
            # Die Oberfläche von Bambu Studio lehnt das Projekt ohne diese Zuordnung ab, je Variante des Filaments eine 1
            "filament_self_index": ["1"] * len(f["filament_extruder_variant"]),
            "version": FASSUNG,
            "different_settings_to_system": [";".join(sorted(ABWEICHEND)), "", ""],
        }
    )
    return s


def bauen():
    netze, kisten = {}, []
    dateien, wurzel, bau, objekte, platten, nr = {}, [], [], [], [], 1
    koerper = []
    for i, (titel, teile) in enumerate(PLATTEN):
        belegt, inst = [], []
        for name, x, y, *dreh in teile:
            m = trimesh.load(HIER / "stl" / f"{name}.stl")
            if dreh:
                m.apply_transform(trimesh.transformations.rotation_matrix(np.radians(dreh[0]), [0, 0, 1]))
            m.apply_translation(-m.bounds[0])
            gr = m.extents
            k = (x, y, x + gr[0], y + gr[1])
            assert m.is_watertight and min(x, y) >= RAND and max(k[2:]) <= BETT - RAND, (
                f"{name} liegt nicht auf dem Bett"
            )
            assert x >= GESPERRT[0] or y >= GESPERRT[1], f"{name} liegt in der gesperrten Ecke"
            for a in belegt:
                assert k[0] >= a[2] + 4 or a[0] >= k[2] + 4 or k[1] >= a[3] + 4 or a[1] >= k[3] + 4, (
                    f"{name} liegt zu nahe"
                )
            belegt.append(k)
            mid, oid = nr, nr + 1
            nr += 2
            v = m.vertices - [gr[0] / 2, gr[1] / 2, 0]
            koerper.append(
                f'  <object id="{mid}" p:UUID="{uid("netz", mid)}" type="model">\n   <mesh>\n    <vertices>\n'
                + "".join(f'     <vertex x="{a:.6g}" y="{b:.6g}" z="{c:.6g}"/>\n' for a, b, c in v)
                + "    </vertices>\n    <triangles>\n"
                + "".join(f'     <triangle v1="{a}" v2="{b}" v3="{c}"/>\n' for a, b, c in m.faces)
                + "    </triangles>\n   </mesh>\n  </object>\n"
            )
            wurzel.append(
                f'  <object id="{oid}" p:UUID="{uid("teil", oid)}" type="model">\n   <components>\n    <component p:path="/3D/Objects/teile.model" '
                f'objectid="{mid}" p:UUID="{uid("verweis", oid)}" transform="1 0 0 0 1 0 0 0 1 0 0 0"/>\n   </components>\n  </object>\n'
            )
            px, py = x + gr[0] / 2 + (i % 2) * SCHRITT, y + gr[1] / 2 - (i // 2) * SCHRITT
            bau.append(
                f'  <item objectid="{oid}" p:UUID="{uid("lage", oid)}" transform="1 0 0 0 1 0 0 0 1 {px:.6g} {py:.6g} 0" printable="1"/>\n'
            )
            objekte.append(
                f'  <object id="{oid}">\n    <metadata key="name" value="{name}"/>\n    <metadata key="extruder" value="1"/>\n'
                f'    <part id="{mid}" subtype="normal_part">\n      <metadata key="name" value="{name}"/>\n      <metadata key="matrix" value="1 0 0 0 0 1 0 0 0 0 1 0 0 0 0 1"/>\n'
                f'      <metadata key="source_file" value="{name}.stl"/>\n      <mesh_stat face_count="{len(m.faces)}" edges_fixed="0" degenerate_facets="0" facets_removed="0" facets_reversed="0" backwards_edges="0"/>\n    </part>\n  </object>\n'
            )
            inst.append(
                f'    <model_instance>\n      <metadata key="object_id" value="{oid}"/>\n      <metadata key="instance_id" value="0"/>\n      <metadata key="identify_id" value="{100 + oid}"/>\n    </model_instance>\n'
            )
        platten.append(
            f'  <plate>\n    <metadata key="plater_id" value="{i + 1}"/>\n    <metadata key="plater_name" value="{titel}"/>\n    <metadata key="locked" value="false"/>\n'
            + "".join(inst)
            + "  </plate>\n"
        )
    werte = einstellungen()
    return {
        "[Content_Types].xml": '<?xml version="1.0" encoding="UTF-8"?>\n<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">\n <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>\n <Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>\n</Types>\n',
        "_rels/.rels": REL + f' <Relationship Target="/3D/3dmodel.model" Id="rel-1" Type="{TYP}"/>\n</Relationships>\n',
        "3D/3dmodel.model": KOPF
        + f' <metadata name="Application">BambuStudio-{FASSUNG}</metadata>\n <metadata name="BambuStudio:3mfVersion">1</metadata>\n <metadata name="Title">Scan-Karton</metadata>\n <resources>\n'
        + "".join(wurzel)
        + f' </resources>\n <build p:UUID="{uid("bau")}">\n'
        + "".join(bau)
        + " </build>\n</model>\n",
        "3D/_rels/3dmodel.model.rels": REL
        + f' <Relationship Target="/3D/Objects/teile.model" Id="rel-1" Type="{TYP}"/>\n</Relationships>\n',
        "3D/Objects/teile.model": KOPF
        + ' <metadata name="BambuStudio:3mfVersion">1</metadata>\n <resources>\n'
        + "".join(koerper)
        + " </resources>\n <build/>\n</model>\n",
        "Metadata/model_settings.config": '<?xml version="1.0" encoding="UTF-8"?>\n<config>\n'
        + "".join(objekte)
        + "".join(platten)
        + "</config>\n",
        "Metadata/project_settings.config": json.dumps(werte, indent=1, ensure_ascii=False) + "\n",
        "Metadata/slice_info.config": f'<?xml version="1.0" encoding="UTF-8"?>\n<config>\n  <header>\n    <header_item key="X-BBL-Client-Type" value="slicer"/>\n    <header_item key="X-BBL-Client-Version" value="{FASSUNG}"/>\n  </header>\n</config>\n',
    }


with zipfile.ZipFile(ZIEL, "w") as z:  # feste Zeitstempel: gleiche Eingaben, gleiche Datei
    for n, t in bauen().items():
        info = zipfile.ZipInfo(n, (1980, 1, 1, 0, 0, 0))
        info.compress_type = zipfile.ZIP_DEFLATED
        info.external_attr = 0o644 << 16
        z.writestr(info, t)
print(ZIEL.name, ZIEL.stat().st_size, "Bytes;", "; ".join(f"{t}: {', '.join(x[0] for x in l)}" for t, l in PLATTEN))
if "--slicen" in sys.argv:
    with tempfile.TemporaryDirectory(dir=Path.home() / ".cache") as tmp:
        r = subprocess.run(
            [
                "flatpak",
                "run",
                f"--filesystem={tmp}",
                f"--filesystem={HIER}:ro",
                "--command=bambu-studio",
                "com.bambulab.BambuStudio",
                "--slice",
                "0",
                "--outputdir",
                tmp,
                "--export-3mf",
                "probe.3mf",
                str(ZIEL),
            ],
            capture_output=True,
            text=True,
            timeout=300,
        )
        erg = json.loads((Path(tmp) / "result.json").read_text()) if (Path(tmp) / "result.json").exists() else {}
        print("Slicer:", r.returncode, erg.get("error_string", (r.stdout + r.stderr)[-1500:]))
        for p in erg.get("sliced_plates", []):
            print(
                "  Platte",
                p.get("id"),
                {k: p[k] for k in p if k in ("total_predication", "main_predication", "warning_message")},
                [f.get("total_used_g") for f in p.get("filaments", [])],
            )
        if r.returncode:
            sys.exit(1)
