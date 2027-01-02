"""Nur vollständig Geprüftes, nur in eine leere Umgebung, und ein Abbruch bleibt erkennbar."""
from pathlib import Path
import os
import io
import json
import subprocess
import tarfile

import kolophon_contracts as vertrag
import pytest

import erfunden
from conftest import PASSWORT, fuelle, schreibe
from kolophon_pipeline.ablage import UNVOLLSTAENDIG, OrdnerAblage, Unvollstaendig
from kolophon_server.fachlogik import REGAL_ARTEN, regalplan
from kolophon_sicherung import archiv, wiederherstellen
from kolophon_sicherung.fehler import Abgelehnt
from kolophon_sicherung.sicherung import pruefe


def zurueck(umgebung, *dateien, passwort=PASSWORT, melde=lambda text: None):
    return wiederherstellen.wiederherstellen(
        list(dateien), umgebung.orte, umgebung.tabellen, umgebung.datenbank, passwort, melde)


def unberuehrt(u) -> bool:
    return (not u.dateien() and not u.tabellen.schemas and not u.datenbank.belegt()
            and list(u.orte.bilder.iterdir()) == [])


def test_hin_und_zurueck_stimmen_dateien_tabellen_und_datenbank(quelle, neu):
    datei = quelle.sichere()
    assert zurueck(neu, datei) == ["probe-a"]
    assert neu.dateien() == quelle.dateien()  # auch stand.json, Byte für Byte
    for name, zeilen in quelle.tabellen.schemas["probe_a"].items():
        assert neu.tabellen.schemas["probe_a"][name] == zeilen, name
    # Was in der Sicherung fehlte, ist angelegt und leer
    rest = set(neu.tabellen.schemas["probe_a"]) - set(quelle.tabellen.schemas["probe_a"])
    assert rest and not any(neu.tabellen.schemas["probe_a"][n] for n in rest)
    assert neu.datenbank.zeilen == quelle.datenbank.zeilen
    assert not list(neu.orte.bilder.rglob(UNVOLLSTAENDIG))
    with OrdnerAblage(neu.orte.bilder).lauf_sperre("probe-a"):
        pass


def test_eine_aeltere_sicherung_ohne_werke_laesst_sich_einspielen(quelle, neu):
    """Gesichert, bevor es die Tabelle gab: Sie entsteht leer, alles andere ist wie gesichert."""
    damals = {n: erfunden.zeilen(n) for n in vertrag.tabellen() if n != "werke"}
    quelle.tabellen.schemas["probe_a"] = damals
    datei = quelle.sichere()
    assert pruefe(datei, PASSWORT).verzeichnis["fehlende_tabellen"] == ["werke"]
    assert zurueck(neu, datei) == ["probe-a"]
    assert neu.tabellen.schemas["probe_a"] == damals | {"werke": []}


def test_zwei_sammlungen_in_einem_aufruf(quelle, neu):
    fuelle(quelle, "regal")
    dateien = [quelle.sichere("probe-a"), quelle.sichere("regal")]
    assert zurueck(neu, *dateien) == ["probe-a", "regal"]
    assert neu.dateien() == quelle.dateien() and neu.datenbank.zeilen == quelle.datenbank.zeilen


def test_dieselbe_sammlung_zweimal(quelle, neu):
    datei = quelle.sichere()
    with pytest.raises(Abgelehnt, match="genau eine"):
        zurueck(neu, datei, datei)
    assert unberuehrt(neu)


def _gekuerzt(datei):
    roh = datei.read_bytes()
    datei.write_bytes(roh[: len(roh) * 2 // 3])


def _ende_fehlt(datei):
    datei.write_bytes(datei.read_bytes()[:-5])


def _veraendert(datei):
    roh = bytearray(datei.read_bytes())
    roh[len(roh) // 2] ^= 1
    datei.write_bytes(bytes(roh))


def _leer(datei):
    datei.write_bytes(b"")


def _unverschluesselt(datei):
    """gpg gäbe auch ein nur verpacktes Archiv ohne Fehler aus."""
    ablage = io.BytesIO()
    with tarfile.open(fileobj=ablage, mode="w"):
        pass
    datei.unlink()
    subprocess.run(["gpg", "--no-options", "--batch", "--store", "--output", str(datei)],
                   input=ablage.getvalue(), check=True, capture_output=True)


@pytest.mark.parametrize("schaden", [_gekuerzt, _ende_fehlt, _veraendert, _leer, _unverschluesselt])
def test_beschaedigte_datei_wird_erkannt_bevor_etwas_geschrieben_ist(quelle, neu, schaden):
    datei = quelle.sichere()
    schaden(datei)
    with pytest.raises(Abgelehnt, match="entschlüsseln"):
        zurueck(neu, datei)
    assert unberuehrt(neu)


def test_falsches_passwort_wird_erkannt_bevor_etwas_geschrieben_ist(quelle, neu):
    datei = quelle.sichere()
    with pytest.raises(Abgelehnt, match="falsches Passwort"):
        zurueck(neu, datei, passwort="falsch")
    assert unberuehrt(neu)


def test_auch_die_zweite_datei_wird_vor_dem_schreiben_geprueft(quelle, neu):
    fuelle(quelle, "regal")
    erste, zweite = quelle.sichere("probe-a"), quelle.sichere("regal")
    _ende_fehlt(zweite)
    with pytest.raises(Abgelehnt):
        zurueck(neu, erste, zweite)
    assert unberuehrt(neu)


@pytest.mark.parametrize("belegt", [
    lambda u: schreibe(u.orte.bilder / "fremd" / "stand.json", "{}"),
    lambda u: schreibe(u.orte.bilder / "probe_a" / UNVOLLSTAENDIG, ""),
    lambda u: schreibe(u.orte.pilot("fremd") / "a.csv", "x"),
    lambda u: u.tabellen.schemas.update({"fremd": {"fotos": []}}),
    lambda u: u.datenbank.zeilen["sammlungen"].append({"kennung": "fremd"}),
    lambda u: u.datenbank.schluessel.append("einer"),
], ids=["datei", "abbruch", "pilot", "tabelle", "datenbank", "schluessel"])
def test_import_nur_in_eine_leere_umgebung(quelle, neu, belegt):
    datei = quelle.sichere()
    belegt(neu)
    vorher = (neu.dateien(), neu.datenbank.belegt(), neu.tabellen.belegt())
    with pytest.raises(Abgelehnt, match="leere Umgebung"):
        zurueck(neu, datei)
    assert (neu.dateien(), neu.datenbank.belegt(), neu.tabellen.belegt()) == vorher


@pytest.mark.parametrize("spalten", [
    [["bild", "STRING"]],
    "zu viel",
    "anderer Typ",
], ids=["fehlt", "unbekannt", "typ"])
def test_spalten_passen_nicht_zum_vertrag(quelle, neu, spalten):
    echt = quelle.tabellen.vorhandene("probe_a")["fotos"]
    if spalten == "zu viel":
        spalten = [*echt, ["neu", "STRING"]]
    elif spalten == "anderer Typ":
        spalten = [[n, "BIGINT" if n == "reihenfolge" else t] for n, t in echt]
    quelle.tabellen.spalten[("probe_a", "fotos")] = spalten
    quelle.tabellen.schemas["probe_a"]["fotos"] = []
    meldungen = []
    datei = quelle.sichere(melde=meldungen.append)  # sichern geht, etwa vor `anpassen`
    assert any("fotos passt nicht zum Vertrag" in m for m in meldungen)
    with pytest.raises(Abgelehnt, match="passen nicht zum Vertrag[^\n]*\n  fotos:"):
        zurueck(neu, datei)
    assert unberuehrt(neu)


def test_fehlende_freiwillige_spalten_bleiben_leer(quelle, neu):
    """Ein Altstand vor `kolophon-pipeline anpassen`: Davor wird gesichert, also muss er zurück."""
    echt = quelle.tabellen.vorhandene("probe_a")["fotos"]
    frei = [s["name"] for s in vertrag.tabelle("fotos")["spalten"] if not s["pflicht"]]
    quelle.tabellen.spalten[("probe_a", "fotos")] = [[n, t] for n, t in echt if n != frei[0]]
    alte = [{n: w for n, w in z.items() if n != frei[0]} for z in quelle.tabellen.schemas["probe_a"]["fotos"]]
    quelle.tabellen.schemas["probe_a"]["fotos"] = alte
    meldungen = []
    datei = quelle.sichere(melde=meldungen.append)
    assert not any("passt nicht zum Vertrag" in m for m in meldungen)

    zurueck(neu, datei, melde=meldungen.append)
    assert neu.tabellen.schemas["probe_a"]["fotos"] == [{**z, frei[0]: None} for z in alte]
    assert any("fotos" in m and frei[0] in m and "leer" in m for m in meldungen)


def test_tabelle_die_der_vertrag_nicht_kennt(quelle, neu):
    quelle.tabellen.schemas["probe_a"]["extra"] = []
    quelle.tabellen.spalten[("probe_a", "extra")] = [["x", "STRING"]]
    datei = quelle.sichere()
    with pytest.raises(Abgelehnt, match="extra: kennt der Vertrag nicht"):
        zurueck(neu, datei)
    assert unberuehrt(neu)


def test_neuerer_stand_der_datenbank(quelle, neu):
    quelle.datenbank.angewendet = ["0001_anfang.sql", "0002_neu.sql"]
    datei = quelle.sichere()
    with pytest.raises(Abgelehnt, match="neueren Stand"):
        zurueck(neu, datei)
    assert unberuehrt(neu)


def test_aeltere_sicherung_wird_eingespielt_und_dann_migriert(quelle, neu):
    datei = quelle.sichere()
    neu.datenbank.programm = ["0001_anfang.sql", "0002_neu.sql"]
    zurueck(neu, datei)
    assert neu.datenbank.angewendet == ["0001_anfang.sql", "0002_neu.sql"]


class Abbruch(BaseException):
    """Wie Strg+C: nicht einmal `Exception`."""


def _bricht_bei_der_dritten_tabelle_ab(u):
    echt, zaehler = u.tabellen.einfuegen, []

    def einfuegen(*args):
        zaehler.append(1)
        if len(zaehler) == 3:
            raise Abbruch
        echt(*args)

    u.tabellen.einfuegen = einfuegen


def _bricht_in_der_datenbank_ab(u):
    def einspielen(zeilen, migrationen, vor_abschluss):
        vor_abschluss()  # stand.json liegt schon, die Transaktion wird zurückgerollt
        raise Abbruch

    u.datenbank.einspielen = einspielen


def _verliert_eine_zeile(u):
    echt = u.tabellen.einfuegen
    u.tabellen.einfuegen = lambda schema, tabelle, zeilen: echt(schema, tabelle, zeilen[1:])


def _veraendert_einen_wert(u):
    """Gleich viele Zeilen, ein Wert anders: Nur der Vergleich des Inhalts merkt es."""
    echt = u.tabellen.einfuegen

    def einfuegen(schema, tabelle, zeilen):
        spalte = next(n for n, w in zeilen[0].items() if isinstance(w, str))
        echt(schema, tabelle, [zeilen[0] | {spalte: "anders"}, *zeilen[1:]])

    u.tabellen.einfuegen = einfuegen


@pytest.mark.parametrize("stoerung, fehler", [
    (_bricht_bei_der_dritten_tabelle_ab, Abbruch),
    (_bricht_in_der_datenbank_ab, Abbruch),
    (_verliert_eine_zeile, Abgelehnt),
    (_veraendert_einen_wert, Abgelehnt),
], ids=["tabellen", "datenbank", "zeile_fehlt", "wert_anders"])
def test_abbruch_hinterlaesst_nichts_das_als_vollstaendig_gilt(quelle, neu, stoerung, fehler):
    datei = quelle.sichere()
    stoerung(neu)
    meldungen = []
    with pytest.raises(fehler):
        zurueck(neu, datei, melde=meldungen.append)
    assert wiederherstellen.HALB in meldungen
    assert not neu.datenbank.belegt()  # der Server kennt die Sammlung nicht
    # Weder Pipeline noch Sicherung fassen sie an
    with pytest.raises(Unvollstaendig):
        with OrdnerAblage(neu.orte.bilder).lauf_sperre("probe-a"):
            pass
    neu.datenbank.einspielen = None
    with pytest.raises(Unvollstaendig):
        neu.sichere("probe-a")
    assert list(neu.ziel.iterdir()) == []
    with pytest.raises(Abgelehnt, match="leere Umgebung"):
        zurueck(neu, datei)


def test_eine_alte_sicherung_mit_eigenen_listen_laesst_sich_einspielen(quelle, neu):
    """Bis #36 lag `besondere.toml` in jeder Sicherung. Gebraucht wird sie nicht mehr."""
    echt = archiv.Schreiber.abschliessen

    def mit_liste(schreiber, verzeichnis):
        schreiber.eintrag("eigene/besondere.toml", b"[listen]\nthemen = []\n")
        echt(schreiber, verzeichnis)

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(archiv.Schreiber, "abschliessen", mit_liste)
        datei = quelle.sichere()
    assert "eigene/besondere.toml" in pruefe(datei, PASSWORT).verzeichnis["eintraege"]

    meldungen = []
    zurueck(neu, datei, melde=meldungen.append)
    assert neu.datenbank.belegt() and neu.tabellen.belegt()
    assert not list(neu.orte.bilder.parents[1].rglob("besondere.toml"))
    assert any("besondere.toml" in m for m in meldungen), meldungen


def test_eine_unbekannte_eigene_datei_wird_abgewiesen(quelle):
    """Nur die eine alte Liste wird geduldet, nichts anderes unter `eigene/`."""
    echt = archiv.Schreiber.abschliessen

    def mit_fremder(schreiber, verzeichnis):
        schreiber.eintrag("eigene/anderes.toml", b"")
        echt(schreiber, verzeichnis)

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(archiv.Schreiber, "abschliessen", mit_fremder)
        # Das Sichern liest die Datei mit derselben Prüfung zurück wie das Einspielen
        with pytest.raises(Abgelehnt, match="unbekannte eigene Datei"):
            quelle.sichere()
    assert not list(quelle.ziel.iterdir())


def test_eingespielte_dateien_liest_nur_der_besitzer(quelle, neu):
    datei = quelle.sichere()
    vorher = os.umask(0)
    try:
        zurueck(neu, datei)
    finally:
        os.umask(vorher)
    wurzel = neu.orte.bilder.parents[1]
    rechte = {p.relative_to(wurzel).as_posix(): p.stat().st_mode & 0o777
              for p in wurzel.rglob("*") if p.is_file() and not p.name.startswith(".")}
    assert rechte and set(rechte.values()) == {0o600}, rechte


def _pilot_ort_ist_eine_datei(u, tmp_path):
    u.orte.pilot_wurzel.write_text("")


def _pilot_ort_ohne_schreibrecht(u, tmp_path):
    u.orte.pilot_wurzel.mkdir()
    u.orte.pilot_wurzel.chmod(0o500)


@pytest.mark.parametrize("hindernis", [
    _pilot_ort_ist_eine_datei, _pilot_ort_ohne_schreibrecht])
def test_was_sich_nicht_schreiben_laesst_faellt_vorher_auf(quelle, neu, tmp_path, hindernis):
    datei = quelle.sichere()
    hindernis(neu, tmp_path)
    try:
        with pytest.raises(Abgelehnt, match="nicht schreiben"):
            zurueck(neu, datei)
        assert not neu.tabellen.schemas and not neu.datenbank.belegt()
        assert list(neu.orte.bilder.iterdir()) == []
    finally:
        if neu.orte.pilot_wurzel.is_dir():
            neu.orte.pilot_wurzel.chmod(0o700)


@pytest.mark.parametrize("fehler", [KeyboardInterrupt, OSError])
def test_abbruch_nach_dem_abschluss_sagt_dass_alles_da_ist(quelle, neu, monkeypatch, fehler):
    """Die Datenbank ist festgeschrieben, nur die Marke liegt noch."""
    datei = quelle.sichere()
    echt = Path.unlink

    def unlink(pfad, *args, **kwargs):
        if pfad.name == UNVOLLSTAENDIG:
            raise fehler
        echt(pfad, *args, **kwargs)

    monkeypatch.setattr(Path, "unlink", unlink)
    meldungen = []
    with pytest.raises(fehler):
        zurueck(neu, datei, melde=meldungen.append)
    assert neu.datenbank.belegt()
    marke = str(neu.orte.sammlung("probe-a") / UNVOLLSTAENDIG)
    assert any("Eingespielt und geprüft ist alles" in m and marke in m for m in meldungen), meldungen
    assert wiederherstellen.HALB not in meldungen


@pytest.mark.parametrize("stelle", ["fsync", "replace"])
def test_scheitert_das_schreiben_bleibt_keine_zwischendatei(tmp_path, monkeypatch, stelle):
    """Sie trüge den Klartext, unter einem Namen, den niemand sucht."""
    def voll(*_):
        raise OSError("kein Platz mehr")

    monkeypatch.setattr(os, stelle, voll)
    with pytest.raises(OSError, match="kein Platz"):
        wiederherstellen._lege_ab(tmp_path / "ordner" / "stand.json", b"geheim")
    assert list((tmp_path / "ordner").iterdir()) == []


def test_der_regalplan_kommt_mit(quelle, neu):
    """Er folgt aus den Ereignissen in der Datenbank (contracts/, „Regalplan“)."""
    kasten = {"kasten": "K01", "buchstabe": "A", "spalte": 1, "ebene": 1, "aufsatz": False,
              "faecher": [{"boden": "OBEN"}, {"boden": "B1"}]}
    ereignis = {
        "kennung": "00000000-0000-4000-8000-0000000000f2",
        "geraet": "00000000-0000-4000-8000-0000000000d1", "zeitpunkt": "2026-11-03T12:00:00Z",
        "sammlung": "probe-a", "art": "regal_beschrieben",
        "daten": {"regal": "00000000-0000-4000-8000-0000000000f1", "wohnung": "Nordwohnung",
                  "zimmer": "Lesezimmer", "name": "Fensterregal", "kaesten": [kasten]},
    }
    vertrag.pruefe("ereignisse/ereignis", ereignis)
    quelle.datenbank.zeilen["ereignisse"].append({
        "sammlung": "probe-a", "kennung": ereignis["kennung"], "art": ereignis["art"],
        "inhalt": json.dumps(ereignis), "empfangen": "2026-11-03T12:00:01Z"})
    zurueck(neu, quelle.sichere())
    angenommene = [json.loads(z["inhalt"]) for z in neu.datenbank.zeilen["ereignisse"]
                   if z["art"] in REGAL_ARTEN]
    assert regalplan(angenommene) == {
        "regale": [ereignis["daten"] | {"zeitpunkt": ereignis["zeitpunkt"]}],
        "vergeben": [{"kasten": "K01", "boeden": ["B1", "OBEN"]}]}
