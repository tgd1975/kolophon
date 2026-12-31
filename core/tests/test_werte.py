"""Feste Werte wie in contracts/. core/ hängt nicht vom Vertrag ab; die Tests lesen ihn und vergleichen."""
import json
from pathlib import Path

import pytest

from kolophon_core import ereignisse, hinweise, vertragsfelder
from kolophon_core.besondere import Art
from kolophon_core.funde import Erkennung
from kolophon_core.sperre import Entscheidungsart
from kolophon_core.status import Status
from kolophon_core.verkaufsregeln import GATTUNGEN, HOECHSTE_BLOCKGROESSE

VERTRAG = Path(__file__).resolve().parents[2] / "contracts"


def vertrag(datei):
    return json.loads((VERTRAG / datei).read_text(encoding="utf-8"))


def defs(name):
    return vertrag("gemeinsam.schema.json")["$defs"][name]


@pytest.mark.parametrize(
    "aufzaehlung, name",
    [(Status, "Status"), (Art, "WertArt"), (Entscheidungsart, "Entscheidung"),
     (Erkennung, "Erkennung")],
)
def test_aufzaehlungen(aufzaehlung, name):
    assert [e.value for e in aufzaehlung] == defs(name)["enum"]


def test_gattungen_und_merkmale(verkaufsregeln):
    assert list(GATTUNGEN) == defs("Gattung")["enum"]
    assert set(defs("Merkmal")["enum"]) <= set(verkaufsregeln.merkmale)


def test_ereignisarten():
    schema = vertrag("ereignisse/ereignis.schema.json")
    assert [a.value for a in ereignisse.Ereignisart] == schema["properties"]["art"]["enum"]


def test_korrigierbare_felder():
    schema = vertrag("ereignisse/ereignis.schema.json")["$defs"]["angabe_korrigiert"]
    assert set(ereignisse._KORRIGIERBAR) == set(schema["properties"]["feld"]["enum"])


def test_jahre():
    jahr = defs("Jahr")
    assert (vertragsfelder._JAHRE[0], vertragsfelder._JAHRE[-1]) == (jahr["minimum"], jahr["maximum"])


def test_arten_und_textlaenge_der_ki():
    hinweis = vertrag("ki/buch_einordnen.schema.json")["properties"]["hinweise"]["items"]["properties"]
    assert set(hinweise._ARTEN_DER_KI) == set(hinweis["art"]["enum"])
    for feld in ("grund", "beleg"):
        assert hinweise._HOECHSTENS_ZEICHEN == hinweis[feld]["maxLength"]
    assert hinweise._HOECHSTENS_ZEICHEN == defs("Text")["maxLength"]


def test_hindernisse(verkaufsregeln):
    """Eine App erkennt ein Hindernis am Text: Er steht im Vertrag, und keine Regel sagt ihn."""
    hindernisse = vertrag("api/schema.json")["$defs"]["Hindernis"]["enum"]
    assert [hinweise.TITEL_FEHLT, hinweise.VON_HAND] == hindernisse
    assert not {r.hinweis for r in verkaufsregeln.regeln} & set(hindernisse)


def test_blockgroesse():
    listen = vertrag("api/schema.json")["$defs"]["IsbnListen"]["properties"]["listen"]
    assert HOECHSTE_BLOCKGROESSE == listen["items"]["properties"]["eintraege"]["maxItems"]


def test_schwellen_des_pilots(schwellen):
    assert (schwellen.titel_je_sprache, schwellen.falsche_titel_hoechstens,
            schwellen.erfundene_titel_hoechstens) == (20, 2, 0)


def test_grenzen(grenzen):
    assert (grenzen.bild_bytes, grenzen.bild_pixel, grenzen.bilder_je_aufnahme, grenzen.json_bytes,
            grenzen.funde_je_foto) == (20_000_000, 60_000_000, 200, 2_000_000, 80)
