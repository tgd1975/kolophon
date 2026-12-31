"""Richtig verschlüsselt und trotzdem falsch: Was innen nicht stimmt, fällt vor dem Schreiben auf.

Jeder Fall packt eine echte Sicherung aus, verändert sie und verschlüsselt sie neu, so wie es
könnte, wer das Passwort kennt oder ein fehlerhaftes Programm.
"""
import hashlib
import io
import json
import tarfile

import kolophon_contracts as vertrag
import pytest

from conftest import PASSWORT
from kolophon_sicherung import archiv, gpg
from kolophon_sicherung.fehler import Abgelehnt
from test_wiederherstellen import unberuehrt, zurueck

DATEI = "sammlung/eingang"  # Anfang eines Namens, den es sicher gibt


class Inhalt:
    """Die ausgepackte Sicherung: Einträge und Verzeichnis, frei veränderbar."""

    def __init__(self, datei):
        with gpg.entschluesseln(datei, PASSWORT) as strom, tarfile.open(fileobj=strom, mode="r|") as tar:
            self.eintraege = {e.name: tar.extractfile(e).read() for e in tar}
        self.verzeichnis = json.loads(self.eintraege.pop(archiv.VERZEICHNIS))
        self.davor: list[tuple] = []  # zusätzliche Einträge vor dem Verzeichnis
        self.danach: list[tuple] = []
        self.mit_verzeichnis = True
        self.kopf: dict = {}  # tar-Kopfdaten für alle Einträge

    def eine_datei(self) -> str:
        return next(n for n in self.eintraege if n.startswith(DATEI))

    def vermerke(self, name: str, inhalt: bytes) -> None:
        self.verzeichnis["eintraege"][name] = {
            "bytes": len(inhalt), "sha256": hashlib.sha256(inhalt).hexdigest()}

    def setze(self, name: str, inhalt: bytes) -> None:
        """Eintrag ändern oder dazulegen, so dass das Verzeichnis dazu passt."""
        self.eintraege[name] = inhalt
        self.vermerke(name, inhalt)

    def schreibe(self, datei) -> None:
        teile = [(tarfile.TarInfo(n), b) for n, b in self.eintraege.items()] + self.davor
        if self.mit_verzeichnis:
            teile.append((tarfile.TarInfo(archiv.VERZEICHNIS), json.dumps(self.verzeichnis).encode()))
        teile += self.danach
        datei.unlink()
        with open(datei, "wb") as ausgabe, gpg.verschluesseln(ausgabe, PASSWORT) as strom:
            with tarfile.open(fileobj=strom, mode="w|", format=tarfile.PAX_FORMAT,
                              pax_headers=self.kopf) as tar:
                for info, inhalt in teile:
                    info.size = len(inhalt)
                    tar.addfile(info, io.BytesIO(inhalt))


def falsche_pruefsumme(i):
    i.verzeichnis["eintraege"][i.eine_datei()]["sha256"] = "0" * 64


def anderer_inhalt(i):
    name = i.eine_datei()
    i.eintraege[name] = b"!" * len(i.eintraege[name])


def eintrag_fehlt(i):
    del i.eintraege[i.eine_datei()]


def verzeichnis_fehlt(i):
    i.mit_verzeichnis = False


def doppelter_eintrag(i):
    name = i.eine_datei()
    i.davor.append((tarfile.TarInfo(name), i.eintraege[name]))


def eintrag_nach_dem_verzeichnis(i):
    name = i.eine_datei()
    i.danach.append((tarfile.TarInfo(name), i.eintraege.pop(name)))


def anderes_format(i):
    i.verzeichnis["format"] = 2


def pfad_hinaus(i):
    i.setze("sammlung/../../../raus.txt", b"raus")


def verknuepfung(i):
    info = tarfile.TarInfo("sammlung/verknuepft")
    info.type, info.linkname = tarfile.SYMTYPE, "/etc/hostname"
    i.davor.append((info, b""))
    i.vermerke(info.name, b"")


def ordner_als_eintrag(i):
    info = tarfile.TarInfo("sammlung/ordner")
    info.type = tarfile.DIRTYPE
    i.davor.append((info, b""))
    i.vermerke(info.name, b"")


def duenn_besetzt(i):
    info = tarfile.TarInfo("sammlung/duenn")
    info.pax_headers = {"GNU.sparse.map": "0,5", "GNU.sparse.size": "5000000"}
    i.davor.append((info, b"abcde"))
    i.vermerke(info.name, b"abcde" + bytes(5_000_000 - 5))  # so liest tar ihn aus


def zusaetzliche_kopfdaten(i):
    name = i.eine_datei()  # Inhalt und Prüfsumme bleiben richtig
    info = tarfile.TarInfo(name)
    info.pax_headers = {"comment": "an der Prüfsumme vorbei"}
    i.davor.append((info, i.eintraege.pop(name)))


def kopfdaten_fuer_alle(i):
    i.kopf = {"comment": "an der Prüfsumme vorbei"}


def falsche_zeilenzahl(i):
    i.verzeichnis["tabellen"]["fotos"]["zeilen"] += 1


def falsche_zahl_der_datenbank(i):
    i.verzeichnis["datenbank"]["zeilen"]["bilder"] += 1


def tabelle_nicht_lesbar(i):
    i.setze("tabellen/fotos.parquet", b"kein Parquet")


def datenbank_nicht_lesbar(i):
    i.setze("datenbank/bilder.jsonl", b"{kein JSON")


def zeile_einer_fremden_sammlung(i):
    zeile = json.loads(i.eintraege["datenbank/bilder.jsonl"]) | {"sammlung": "nachbar"}
    i.setze("datenbank/bilder.jsonl", json.dumps(zeile).encode() + b"\n")


def fremde_zeile_nach_einer_eigenen(i):
    eigene = i.eintraege["datenbank/bilder.jsonl"]
    zeile = json.loads(eigene.splitlines()[0]) | {"sammlung": "nachbar", "bild": "bild-nachbar"}
    i.setze("datenbank/bilder.jsonl", eigene + json.dumps(zeile).encode() + b"\n")
    i.verzeichnis["datenbank"]["zeilen"]["bilder"] += 1


def fremde_tabelle_der_datenbank(i):
    i.setze("datenbank/schluessel.jsonl", b'{"id": "x", "sammlung": "probe-a"}\n')
    i.verzeichnis["datenbank"]["zeilen"]["schluessel"] = 1


def steuerzeichen_in_erstellt(i):
    i.verzeichnis["erstellt"] = "\x1b[2J"


def steuerzeichen_in_programm(i):
    i.verzeichnis["programm"] = "\x1b]0;x\x07"


def steuerzeichen_im_tabellennamen(i):
    name = "x\x1b[31m"
    i.verzeichnis["tabellen"][name] = i.verzeichnis["tabellen"].pop("fotos")
    i.setze(f"tabellen/{name}.parquet", i.eintraege.pop("tabellen/fotos.parquet"))
    del i.verzeichnis["eintraege"]["tabellen/fotos.parquet"]


def steuerzeichen_im_spaltennamen(i):
    i.verzeichnis["tabellen"]["fotos"]["spalten"].append(["x\x1b[31m", "STRING"])


FAELLE = [
    falsche_pruefsumme, anderer_inhalt, eintrag_fehlt, verzeichnis_fehlt, doppelter_eintrag,
    eintrag_nach_dem_verzeichnis, anderes_format, pfad_hinaus, verknuepfung, ordner_als_eintrag, duenn_besetzt,
    zusaetzliche_kopfdaten, kopfdaten_fuer_alle, falsche_zeilenzahl, falsche_zahl_der_datenbank, tabelle_nicht_lesbar, datenbank_nicht_lesbar,
    zeile_einer_fremden_sammlung, fremde_zeile_nach_einer_eigenen, fremde_tabelle_der_datenbank, steuerzeichen_in_erstellt,
    steuerzeichen_in_programm, steuerzeichen_im_tabellennamen, steuerzeichen_im_spaltennamen,
]


def test_unveraendert_neu_verpackt_geht(quelle, neu):
    """Sonst bewiesen die Fälle darunter nichts."""
    datei = quelle.sichere()
    Inhalt(datei).schreibe(datei)
    zurueck(neu, datei)


@pytest.mark.parametrize("faelschung", FAELLE, ids=lambda f: f.__name__)
def test_gefaelschtes_archiv(quelle, neu, faelschung, tmp_path):
    datei = quelle.sichere()
    inhalt = Inhalt(datei)
    faelschung(inhalt)
    inhalt.schreibe(datei)
    with pytest.raises(Abgelehnt) as fehler:
        zurueck(neu, datei)
    assert unberuehrt(neu) and not list(tmp_path.rglob("raus.txt"))
    assert "\x1b" not in str(fehler.value) and "\x07" not in str(fehler.value)


def test_lange_namen_und_umlaute_brauchen_kopfdaten_und_gehen(tmp_path):
    """Die eine Angabe, die das eigene Programm selbst schreibt: der ganze Pfad."""
    datei, name = tmp_path / "s", "sammlung/eingang/" + "Büchl-" * 30 + ".json"
    with open(datei, "wb") as ausgabe, gpg.verschluesseln(ausgabe, PASSWORT) as strom:
        with archiv.Schreiber(strom) as neu_:
            neu_.eintrag(name, b"{}")
            neu_.abschliessen({})
    gesehen = []
    archiv.lies(datei, PASSWORT, lambda n, inhalt: gesehen.append((n, inhalt)))
    assert gesehen == [(name, b"{}")]


def test_zu_grosser_eintrag(quelle, neu, monkeypatch):
    datei = quelle.sichere()
    inhalt = Inhalt(datei)
    inhalt.setze("sammlung/gross", b"x" * 300_000)
    inhalt.schreibe(datei)
    monkeypatch.setattr(archiv, "MAX_EINTRAG", 200_000, raising=False)
    with pytest.raises(Abgelehnt, match="zu groß"):
        zurueck(neu, datei)
    assert unberuehrt(neu)


def test_zu_grosses_wird_gar_nicht_erst_gesichert(quelle, monkeypatch):
    monkeypatch.setattr(archiv, "MAX_EINTRAG", 10, raising=False)
    with pytest.raises(Abgelehnt, match="zu groß"):
        quelle.sichere()
    assert list(quelle.ziel.iterdir()) == []


def test_der_zweite_durchgang_reicht_nur_weiter_was_schon_geprueft_war(quelle):
    datei = quelle.sichere()
    erwartet = dict(archiv.lies(datei, PASSWORT, lambda n, b: None)["eintraege"])
    erster = next(iter(erwartet))
    erwartet[erster] = erwartet[erster] | {"sha256": "0" * 64}
    gesehen = []
    with pytest.raises(Abgelehnt, match="seit der Prüfung verändert"):
        archiv.lies(datei, PASSWORT, lambda n, b: gesehen.append(n), erwartet=erwartet)
    assert gesehen == []


# --- Der Vertrag hat sich seit der Sicherung geändert ---

def _aendere(monkeypatch, tabelle, was):
    echt = vertrag.tabelle

    def neu(name):
        definition = echt(name)
        if name == tabelle:
            was(definition)
        return definition

    monkeypatch.setattr(vertrag, "tabelle", neu)


def _freiwillige_spalte(tabelle="fotos") -> str:
    return next(s["name"] for s in vertrag.tabelle(tabelle)["spalten"] if not s["pflicht"])


def test_aus_freiwillig_wird_pflicht(quelle, neu, monkeypatch):
    """Die Sicherung hat dort leere Werte: Das fällt vor dem Schreiben auf, nicht mittendrin."""
    spalte = _freiwillige_spalte()
    datei = quelle.sichere()

    def pflicht(definition):
        next(s for s in definition["spalten"] if s["name"] == spalte)["pflicht"] = True

    _aendere(monkeypatch, "fotos", pflicht)
    meldungen = []
    with pytest.raises(Abgelehnt, match=f"fotos: .*{spalte}.*leere Werte"):
        zurueck(neu, datei, melde=meldungen.append)
    assert unberuehrt(neu)


def test_neue_pflichtspalte_nennt_den_stand_der_hilft(quelle, neu, monkeypatch):
    datei = quelle.sichere()
    _aendere(monkeypatch, "fotos", lambda d: d["spalten"].append(
        {"name": "neu_dazu", "typ": "STRING", "pflicht": True}))
    with pytest.raises(Abgelehnt, match="Mit diesem Stand wiederherstellen"):
        zurueck(neu, datei)
    assert unberuehrt(neu)


def test_schon_beim_sichern_unpassend_verspricht_keinen_stand(quelle, neu):
    quelle.tabellen.spalten[("probe_a", "fotos")] = [["bild", "STRING"]]
    quelle.tabellen.schemas["probe_a"]["fotos"] = []
    meldungen = []
    datei = quelle.sichere(melde=meldungen.append)
    assert any("lässt sich mit diesem Werkzeug nicht wiederherstellen" in m for m in meldungen)
    with pytest.raises(Abgelehnt) as fehler:
        zurueck(neu, datei)
    assert "Mit diesem Stand" not in str(fehler.value) and "gpg" in str(fehler.value)
    assert unberuehrt(neu)


def test_hinweis_wenn_sich_der_vertrag_geaendert_hat(quelle, neu, monkeypatch):
    datei = quelle.sichere()
    meldungen = []
    _aendere(monkeypatch, "fotos", lambda d: d["spalten"][0].update(beschreibung="anders"))
    zurueck(neu, datei, melde=meldungen.append)
    assert any("Der Vertrag der Tabellen hat sich" in m for m in meldungen)
