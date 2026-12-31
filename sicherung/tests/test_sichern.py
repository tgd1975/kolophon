"""Was in die Datei kommt, wie sie verschlüsselt ist und dass nichts daneben geschrieben wird."""
import fcntl
import hashlib
import io
import json
import os
import stat
import subprocess
import tarfile
import threading
from pathlib import Path

import pyarrow.parquet
import pytest

import erfunden
import kolophon_contracts as vertrag
from conftest import MARKE, PASSWORT, fuelle, schreibe
from kolophon_pipeline.ablage import OrdnerAblage
from kolophon_sicherung import archiv, gpg, orte as wo, sichern
from kolophon_sicherung.fehler import Abgelehnt
from kolophon_sicherung.sicherung import pruefe

WURZEL = Path(__file__).resolve().parents[2]


def _sperre_ist_frei(u) -> bool:
    """Ob die Pipeline gerade laufen könnte."""
    with open(u.orte.sammlung("probe-a") / ".lauf.lock", "a") as datei:
        try:
            fcntl.flock(datei, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return False
        return True


def auspacken(datei: Path, passwort=PASSWORT) -> dict[str, bytes]:
    """Nur mit gpg und tar, ohne das Werkzeug selbst."""
    lauf = subprocess.run(
        ["gpg", "--no-options", "--batch", "--no-symkey-cache", "--pinentry-mode", "loopback",
         "--passphrase-fd", "0", "--decrypt", str(datei)],
        input=passwort.encode() + b"\n", capture_output=True, check=True)
    with tarfile.open(fileobj=io.BytesIO(lauf.stdout)) as tar:
        return {e.name: tar.extractfile(e).read() for e in tar}


def test_export_enthaelt_fotos_alle_schichten_und_datenbank_mit_pruefsummen(quelle):
    quelle.tabellen.anlegen("probe_a")
    for name in vertrag.tabellen():
        quelle.tabellen.schemas["probe_a"][name] = erfunden.zeilen(name)
    inhalt = auspacken(quelle.sichere())
    verzeichnis = json.loads(inhalt.pop("verzeichnis.json"))

    assert verzeichnis["sammlung"] == "probe-a" and verzeichnis["format"] == 1
    assert verzeichnis["vertrag"]["version"] and len(verzeichnis["vertrag"]["tabellen_sha256"]) == 64
    # Jeder Eintrag mit Größe und Prüfsumme
    assert verzeichnis["eintraege"] == {
        name: {"bytes": len(b), "sha256": hashlib.sha256(b).hexdigest()} for name, b in inhalt.items()}
    ordner = quelle.orte.sammlung("probe-a")
    for pfad in ordner.rglob("*"):
        if pfad.is_file() and not pfad.name.startswith("."):
            assert inhalt[f"sammlung/{pfad.relative_to(ordner).as_posix()}"] == pfad.read_bytes()
    assert not [n for n in inhalt if "/." in n]
    assert inhalt["eigene/besondere.toml"] == quelle.orte.besondere.read_bytes()
    assert inhalt["pilot/vorlage/K01.B1.csv"]
    # Alle Tabellen aller Schichten, mit Zeilenzahl
    schichten = {vertrag.tabelle(n)["schicht"] for n in verzeichnis["tabellen"]}
    assert schichten == {"bronze", "silber", "gold_verkauf", "technik"}
    assert sorted(verzeichnis["tabellen"]) == vertrag.tabellen() and not verzeichnis["fehlende_tabellen"]
    for name, angaben in verzeichnis["tabellen"].items():
        tabelle = pyarrow.parquet.read_table(io.BytesIO(inhalt[f"tabellen/{name}.parquet"]))
        assert tabelle.num_rows == angaben["zeilen"] == 3
        assert tabelle.to_pylist() == erfunden.zeilen(name)
    assert verzeichnis["datenbank"] == {
        "migrationen": ["0001_anfang.sql"],
        "zeilen": {"sammlungen": 1, "aufnahmen": 1, "bilder": 1, "ereignisse": 1}}


def test_fehlende_tabellen_stehen_im_verzeichnis(quelle):
    verzeichnis = pruefe(quelle.sichere(), PASSWORT).verzeichnis
    da = sorted(quelle.tabellen.schemas["probe_a"])
    assert sorted(verzeichnis["tabellen"]) == da
    assert verzeichnis["fehlende_tabellen"] == sorted(set(vertrag.tabellen()) - set(da))


def test_die_datei_ist_mit_aes256_verschluesselt_und_nichts_liegt_offen(quelle):
    datei = quelle.sichere()
    assert datei.name.startswith("probe-a-") and datei.name.endswith(".sicherung.gpg")
    assert datei.stat().st_mode & 0o077 == 0
    roh = datei.read_bytes()
    assert MARKE.encode() not in roh and b"ustar" not in roh and b"verzeichnis.json" not in roh
    assert roh[:2] == b"\x8c\x0d" and roh[3] == 9  # OpenPGP: symmetrischer Schlüssel, AES-256
    assert list(quelle.ziel.iterdir()) == [datei]
    with pytest.raises(subprocess.CalledProcessError):
        auspacken(datei, "falsch")


def test_passwort_steht_nie_in_befehl_umgebung_oder_meldung(quelle, monkeypatch, capfd):
    aufrufe, meldungen = [], []
    echt = subprocess.Popen

    def merke(befehl, *args, **kwargs):
        aufrufe.append(repr((befehl, kwargs.get("env"))))
        return echt(befehl, *args, **kwargs)

    monkeypatch.setattr(subprocess, "Popen", merke)
    pruefe(quelle.sichere(melde=meldungen.append), PASSWORT)
    assert any("gpg" in a for a in aufrufe)
    ausgabe = capfd.readouterr()
    for text in (*aufrufe, *meldungen, ausgabe.out, ausgabe.err):
        assert PASSWORT not in text and MARKE not in text


@pytest.mark.parametrize("passwort", ["", "zwei\nzeilen", "x" * 1001])
def test_unbrauchbares_passwort(quelle, passwort):
    with pytest.raises(Abgelehnt):
        quelle.sichere(passwort=passwort)
    assert list(quelle.ziel.iterdir()) == []


def test_waehrend_eines_laufs_wartet_die_sicherung(quelle):
    fertig = threading.Event()

    def sichere():
        quelle.sichere()
        fertig.set()

    with OrdnerAblage(quelle.orte.bilder).lauf_sperre("probe-a"):
        faden = threading.Thread(target=sichere, daemon=True)
        faden.start()
        assert not fertig.wait(1.0) and list(quelle.ziel.iterdir()) == []
    assert fertig.wait(60)


def test_waehrend_der_sicherung_laeuft_keine_pipeline_und_der_server_schreibt_nicht(quelle):
    gesehen = []
    echt = quelle.tabellen.lesen

    def lesen(schema, tabelle):
        lauf = threading.Event()

        def laufe():
            with OrdnerAblage(quelle.orte.bilder).lauf_sperre("probe-a"):
                lauf.set()

        faden = threading.Thread(target=laufe, daemon=True)
        faden.start()
        gesehen.append((lauf.wait(0.3), quelle.datenbank.gesperrt_gerade))
        return echt(schema, tabelle)

    quelle.tabellen.lesen = lesen
    quelle.sichere()
    assert gesehen and set(gesehen) == {(False, True)}


def test_wartet_auf_die_datei_eines_eben_angenommenen_ereignisses(quelle):
    """Der Server trägt erst in die Datenbank ein und schreibt dann die Datei."""
    pfad = next((quelle.orte.sammlung("probe-a") / "ereignisse").iterdir())
    pfad.unlink()
    spaeter = threading.Timer(1.0, schreibe, (pfad, "{}"))
    spaeter.start()
    meldungen = []
    datei = quelle.sichere(melde=meldungen.append)
    spaeter.join()
    assert f"sammlung/ereignisse/{pfad.name}" in pruefe(datei, PASSWORT).verzeichnis["eintraege"]
    assert not [m for m in meldungen if "fehlt die Datei" in m]


def test_was_schon_vorher_fehlte_wird_gemeldet_und_nicht_verhindert(quelle, monkeypatch):
    monkeypatch.setattr(sichern, "_WARTEN", 0.01)
    next((quelle.orte.sammlung("probe-a") / "ereignisse").iterdir()).unlink()
    meldungen = []
    quelle.sichere(melde=meldungen.append)
    assert any("Zu 1 Einträgen" in m for m in meldungen)


@pytest.mark.parametrize("aufnahme_da", [True, False])
def test_der_vermerk_einer_abgelegten_aufnahme_ersetzt_sie_nicht(quelle, monkeypatch, aufnahme_da):
    """Die Pipeline schreibt neben die abgelegte Aufnahme, wann sie das getan hat."""
    monkeypatch.setattr(sichern, "_WARTEN", 0.01)
    ordner = quelle.orte.sammlung("probe-a")
    aufnahme = next((ordner / "eingang").iterdir())
    vermerk = f"abgelegt/aufnahme-{aufnahme.name}"
    schreibe(ordner / vermerk, "{}")
    if aufnahme_da:
        aufnahme.rename(ordner / "abgelegt" / aufnahme.name)
    else:
        aufnahme.unlink()
    meldungen = []
    datei = quelle.sichere(melde=meldungen.append)
    assert any("Zu 1 Einträgen" in m for m in meldungen) is not aufnahme_da
    assert f"sammlung/{vermerk}" in pruefe(datei, PASSWORT).verzeichnis["eintraege"]


def test_unbekannte_sammlung_legt_nichts_an(quelle):
    with pytest.raises(Abgelehnt, match="gibt es hier nicht"):
        quelle.sichere("vertippt")
    assert not quelle.orte.sammlung("vertippt").exists() and list(quelle.ziel.iterdir()) == []


def test_eine_sammlung_nur_der_pipeline_hat_keinen_teil_der_datenbank(quelle):
    fuelle(quelle, "pilot")
    for zeilen in quelle.datenbank.zeilen.values():
        zeilen[:] = [z for z in zeilen if "pilot" not in (z.get("sammlung"), z.get("kennung"))]
    sicherung = pruefe(quelle.sichere("pilot"), PASSWORT)
    assert sicherung.verzeichnis["datenbank"] is None and not sicherung.datenbank


def test_nur_die_eigene_sammlung(quelle):
    fuelle(quelle, "probe-b")
    inhalt = auspacken(quelle.sichere("probe-a"))
    assert b"probe-b" not in b"".join(inhalt.values())


def test_ein_abbruch_hinterlaesst_keine_datei(quelle):
    def kaputt(schema, tabelle):
        raise RuntimeError("weg")

    quelle.tabellen.lesen = kaputt
    with pytest.raises(RuntimeError):
        quelle.sichere()
    assert list(quelle.ziel.iterdir()) == []


def test_zielordner_muss_da_sein(quelle, tmp_path):
    quelle.ziel = tmp_path / "nicht-eingehaengt"
    with pytest.raises(Abgelehnt, match="Zielordner"):
        quelle.sichere()
    assert not quelle.ziel.exists()


def test_ziel_in_einem_git_verzeichnis_nur_wenn_ausgeschlossen(quelle, tmp_path):
    repo = tmp_path / "repo"
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    (repo / "offen").mkdir()
    (repo / "zu").mkdir()
    (repo / ".gitignore").write_text("/zu/\n")
    quelle.ziel = repo / "offen"
    with pytest.raises(Abgelehnt, match="nicht ausgeschlossen"):
        quelle.sichere()
    assert list(quelle.ziel.iterdir()) == []
    quelle.ziel = repo / "zu"
    assert quelle.sichere().is_file()


# Auch, was der Handweg erzeugt: `gpg <datei>` ohne alles schreibt `…sicherung`, darin tar und jsonl
@pytest.mark.parametrize("name", ["a.sicherung.gpg", "wo/a.sicherung.gpg.teil", "a.sicherung",
                                  "wo/a.tar", "wo/datenbank/bilder.jsonl"])
def test_sicherungen_sind_vom_repository_ausgeschlossen(name):
    lauf = subprocess.run(["git", "-C", str(WURZEL), "check-ignore", "--no-index", "-q", name])
    assert lauf.returncode == 0


def test_vorhandenes_wird_nicht_ueberschrieben(quelle, monkeypatch):
    class Uhr(sichern.datetime):
        @classmethod
        def now(cls, zone):
            return sichern.datetime(2026, 12, 31, 10, 0, tzinfo=zone)

    monkeypatch.setattr(sichern, "datetime", Uhr)
    erste = quelle.sichere().read_bytes()
    with pytest.raises(Abgelehnt, match="überschrieben"):
        quelle.sichere()
    assert [p.read_bytes() for p in quelle.ziel.iterdir()] == [erste]


def test_verknuepfung_in_der_sammlung(quelle, tmp_path):
    (quelle.orte.sammlung("probe-a") / "bilder" / "zeiger.jpg").symlink_to(tmp_path / "anderswo")
    with pytest.raises(Abgelehnt, match="Verknüpfung"):
        quelle.sichere()


def test_gpg_fehlt(quelle, monkeypatch):
    monkeypatch.setattr(gpg, "PROGRAMM", "gpg-gibt-es-nicht")
    with pytest.raises(Abgelehnt, match="gnupg"):
        quelle.sichere()
    assert list(quelle.ziel.iterdir()) == []


@pytest.mark.parametrize("name", ["../x", "sammlung/../x", "/sammlung/x", "sammlung", "fremd/x",
                                  "sammlung/.lauf.lock", "sammlung//x", "sammlung\\x"])
def test_kein_eintrag_fuehrt_aus_seinem_bereich(name):
    with pytest.raises(Abgelehnt):
        archiv.pruefe_name(name)


@pytest.mark.parametrize("vorhanden, meldung", [
    (True, "Eigene Listen (besondere.toml) sind mit in der Sicherung"),
    (False, "Keine eigenen Listen"),
])
def test_sagt_was_mit_den_eigenen_listen_geschieht(quelle, vorhanden, meldung):
    if not vorhanden:
        quelle.orte.besondere.unlink()
    meldungen = []
    quelle.sichere(melde=meldungen.append)
    assert any(meldung in m for m in meldungen), meldungen


class _Eintraege:
    """Wie `os.scandir`, aber in fester Reihenfolge."""

    def __init__(self, eintraege):
        self._rest = iter(eintraege)

    def __enter__(self):
        return self

    def __exit__(self, *fehler):
        pass

    def __iter__(self):
        return self

    def __next__(self):
        return next(self._rest)


def test_was_auf_bilder_verweist_wird_vor_den_bildern_aufgelistet(quelle, monkeypatch):
    """Der Server legt erst das Bild ab, dann die Abschlussdatei: Kommt beides während des
    Auflistens dazu, darf nicht die Datei ohne ihr Bild in der Sicherung sein."""
    ordner = quelle.orte.sammlung("probe-a")
    echt, dazu = os.scandir, []

    def scandir(pfad):
        if isinstance(pfad, int):  # so ruft das Aufräumen von pytest
            return echt(pfad)
        with echt(pfad) as eintraege:
            gelesen = sorted(eintraege, key=lambda e: e.name)
        if Path(pfad) == ordner / "bilder" and not dazu:
            dazu.append(True)
            schreibe(ordner / "bilder" / "spaet.jpg", "Bild")
            schreibe(ordner / "eingang" / "spaet.json", "{}")
        return _Eintraege(gelesen)

    monkeypatch.setattr(os, "scandir", scandir)
    namen = wo.dateien(ordner)
    assert dazu and ("eingang/spaet.json" not in namen or "bilder/spaet.jpg" in namen), namen


def test_ruecklesen_haelt_weder_pipeline_noch_server_auf(quelle, monkeypatch):
    echt, gesehen = sichern.pruefe, []

    def pruefe_und_schau(datei, passwort):
        gesehen.append((_sperre_ist_frei(quelle), quelle.datenbank.gesperrt_gerade))
        return echt(datei, passwort)

    monkeypatch.setattr(sichern, "pruefe", pruefe_und_schau)
    quelle.sichere()
    assert gesehen == [(True, False)]


def test_besteht_die_datei_das_ruecklesen_nicht_bleibt_nichts(quelle, monkeypatch):
    def kaputt(datei, passwort):
        assert datei.name.endswith(".teil") and datei.stat().st_size
        raise Abgelehnt("kaputt")

    monkeypatch.setattr(sichern, "pruefe", kaputt)
    with pytest.raises(Abgelehnt, match="kaputt"):
        quelle.sichere()
    assert list(quelle.ziel.iterdir()) == []


def test_auch_der_ordner_wird_nach_dem_umbenennen_festgeschrieben(quelle, monkeypatch):
    echt, gesehen = os.fsync, []

    def fsync(griff):
        if stat.S_ISDIR(os.fstat(griff).st_mode):
            gesehen.append(sorted(p.suffix for p in quelle.ziel.iterdir()))
        echt(griff)

    monkeypatch.setattr(os, "fsync", fsync)
    quelle.sichere()
    assert gesehen == [[".gpg"]]


@pytest.mark.parametrize("wo_im_bestand", [
    lambda u: u.orte.sammlung("probe-a") / "bilder",
    lambda u: u.orte.sammlung("probe-a"),
    lambda u: u.orte.pilot("probe-a") / "vorlage",
], ids=["bilder", "sammlung", "pilot"])
def test_unlesbarer_ordner_bricht_ab_statt_zu_fehlen(quelle, wo_im_bestand):
    ordner = wo_im_bestand(quelle)
    ordner.chmod(0o300)  # betreten geht, auflisten nicht
    try:
        with pytest.raises(Abgelehnt, match="nicht lesen"):
            quelle.sichere()
    finally:
        ordner.chmod(0o700)
    assert list(quelle.ziel.iterdir()) == []


@pytest.mark.parametrize("sammlung, meldung", [
    ("probe-a", "Datenbank des Servers, Aufnahmen: 1, Bilder: 1, Ereignisse: 1"),
    ("pilot", "Der Server kennt diese Sammlung nicht"),
])
def test_sagt_ob_die_datenbank_dabei_ist(quelle, sammlung, meldung):
    if sammlung == "pilot":
        fuelle(quelle, "pilot")
        for zeilen in quelle.datenbank.zeilen.values():
            zeilen[:] = [z for z in zeilen if "pilot" not in (z.get("sammlung"), z.get("kennung"))]
    meldungen = []
    quelle.sichere(sammlung, melde=meldungen.append)
    assert any(meldung in m for m in meldungen), meldungen
