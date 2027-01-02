"""Was beim Mitschreiben leicht unbemerkt verloren ginge (contracts/, „Digitaler Zwilling“)."""
import json
import shutil
import subprocess
from dataclasses import replace

import pytest

import kolophon_contracts as vertrag
from hilfen import WURZEL, Speicher, Welt
from kolophon_pipeline import konfiguration, programm
from kolophon_pipeline.mitschrift import eingabe_zeile
from kolophon_pipeline.modell import Antwort, ModellLehntAb, ModellNichtErreichbar

GELESENE_REGELN = ("schwellen", "grenzen", "ki", "kataloge", "pipeline", "verkaufsregeln")


@pytest.fixture
def gelesen(welt):
    welt.lege_ab()
    welt.lauf()
    return welt


def _spuren(welt) -> set[tuple[str, str, str]]:
    return {(z["exemplar"], z["art"], z["beleg"]) for z in welt.zeilen("spuren")}


def test_prompts_mit_schema_und_nichts_erfundenes(gelesen):
    welt = gelesen
    for p in welt.zeilen("ki_prompts"):
        assert json.loads(p["schema"]) == vertrag.schema(f"ki/{p['aufgabe']}")
        assert p["nachdenken"] == welt.konfig.prompts[p["aufgabe"]].nachdenken
    assert not [z for z in welt.zeilen("ki_eingaben") if z["nachgetragen"]]
    assert not [s for s in _spuren(welt) if s[1] == "aufnahme"], "nur einzeln aufgenommene Bücher"


def test_dieselbe_eingabe_mit_anderem_bild_ist_ein_anderer_inhalt():
    eins, zwei = (eingabe_zeile("aufgabe", "eingabe", "text", z * 64) for z in "12")
    assert eins["inhalt"] != zwei["inhalt"]


@pytest.mark.parametrize("ausfall", [
    ModellNichtErreichbar("HTTP 503"), ModellLehntAb("HTTP 400"), Antwort("", 10, 0)],
    ids=["nicht erreichbar", "abgelehnt", "leer"])
def test_auch_ein_aufruf_ohne_brauchbare_antwort_steht_da(welt, ausfall):
    welt.lege_ab()
    fragen, offen = welt.modell.frage, [ausfall]

    def frage(anfrage):
        if not offen:
            return fragen(anfrage)
        jetzt = offen.pop()
        if isinstance(jetzt, Exception):
            raise jetzt
        return jetzt

    welt.modell.frage = frage
    welt.lauf()
    (antwort,) = [z for z in welt.zeilen("ki_antworten") if not z["gueltig"]]
    (aufruf,) = [z for z in welt.zeilen("ki_aufrufe") if z["ki_antwort"] == antwort["ki_antwort"]]
    assert aufruf["gedanken"] is None


class AusBeimMitschreiben(Speicher):
    """Beim Schreiben der Mitschrift ist Schluss, auch beim Aufräumen danach."""

    def einfuegen(self, schema, tabelle, zeilen):
        if tabelle in ("ki_eingaben", "ki_prompts", "ki_aufrufe"):
            raise KeyboardInterrupt
        super().einfuegen(schema, tabelle, zeilen)


def test_die_bezahlte_antwort_geht_vor(tmp_path, kleiner_kasten):
    welt = Welt(tmp_path / "ablage", kleiner_kasten, speicher=AusBeimMitschreiben())
    welt.lege_ab()
    with pytest.raises(KeyboardInterrupt):
        welt.lauf()
    assert len(welt.zeilen("ki_antworten")) == len(welt.modell.aufrufe) > 0


def test_eine_nie_gestellte_frage_bekommt_weder_spur_noch_nachtrag(welt):
    welt.konfig = replace(welt.konfig, ki=welt.konfig.ki | {"gleichzeitige_aufrufe": 1})
    fragen = welt.modell.frage

    def frage(anfrage):
        if anfrage.aufgabe == "ausgabe_waehlen":
            raise ModellNichtErreichbar("HTTP 503")
        return fragen(anfrage)

    welt.modell.frage = frage
    welt.lege_ab()
    welt.lauf()
    gefragt = {f"{z['aufgabe']}/{z['eingabe']}" for z in welt.zeilen("ki_antworten")}
    assert {beleg for _, art, beleg in _spuren(welt) if art == "ki_eingabe"} <= gefragt
    assert not [z for z in welt.zeilen("ki_eingaben") if z["nachgetragen"]]


def test_die_frage_zur_einordnung_ist_schon_beim_fragen_zugeordnet(welt):
    def nach(schritt):
        if schritt == "einordnen":
            raise KeyboardInterrupt

    welt.lege_ab()
    with pytest.raises(KeyboardInterrupt):
        welt.lauf(nach)
    gefragt = {f"{z['aufgabe']}/{z['eingabe']}" for z in welt.zeilen("ki_antworten")
               if z["aufgabe"] == "buch_einordnen"}
    assert gefragt and gefragt <= {beleg for _, _, beleg in _spuren(welt)}


def test_ein_ereignis_steht_bei_jedem_buch_das_es_betrifft(gelesen):
    zwei = sorted(e["exemplar"] for e in gelesen.zeilen("exemplare"))[:2]
    kennung = gelesen.ereignis("freigegeben", {
        "kasten": "K01", "boden": None, "exemplare": [{"exemplar": e, "ausgabe": None} for e in zwei]})
    gelesen.lauf()
    assert {e for e, _, beleg in _spuren(gelesen) if beleg == kennung} == set(zwei)


def test_wechselt_ein_fund_das_buch_steht_er_bei_beiden(gelesen):
    # `sichtungen` führt, `exemplare.buchruecken` folgt (contracts/, „Umgestellt oder doppelt“)
    alt, neu = sorted(gelesen.zeilen("sichtungen"), key=lambda z: z["sichtung"])[:2]
    fund = alt["sichtung"]
    gelesen.speicher.aendern("probe", "sichtungen", [alt | {"exemplar": neu["exemplar"]}])
    gelesen.lauf()
    (jetzt,) = [e for e in gelesen.zeilen("exemplare") if e["exemplar"] == neu["exemplar"]]
    assert fund in jetzt["buchruecken"] and neu["exemplar"] != alt["exemplar"]
    assert {e for e, art, beleg in _spuren(gelesen) if (art, beleg) == ("fund", fund)} == {
        alt["exemplar"], neu["exemplar"]}


def test_der_lauf_nennt_seinen_beginn_und_das_modell(welt):
    welt.lege_ab()
    beginn = welt.uhr()
    welt.lauf(lambda schritt: welt.uhr.weiter(minutes=1))
    (zeile,) = welt.zeilen("laeufe")
    assert (zeile["beginn"], zeile["modell"]) == (beginn, welt.konfig.ki["modell"])


def test_ein_stand_ueber_den_tabellen_dreht_den_bereich_nicht_um(gelesen):
    stand = gelesen.stand()
    gelesen.ablage.stand_schreiben(
        gelesen.sammlung, stand | {"letzte_aenderung": stand["letzte_aenderung"] + 50})
    gelesen.uhr.weiter(hours=1)
    gelesen.lauf()
    zeile = max(gelesen.zeilen("laeufe"), key=lambda z: z["beginn"])
    assert zeile["vorige_aenderung"] <= zeile["letzte_aenderung"]


def test_jede_gelesene_datei_aendert_die_pruefsumme(tmp_path):
    config, prompts = (shutil.copytree(WURZEL / n, tmp_path / n) for n in ("config", "prompts"))

    def summe():
        return konfiguration.laden(config, prompts).pruefsumme

    vorher = summe()
    assert summe() == vorher
    for datei in [*(config / f"{name}.toml" for name in GELESENE_REGELN), *prompts.glob("*.toml")]:
        roh = datei.read_bytes()
        datei.write_bytes(roh + b"\n# anders\n")
        assert summe() != vorher, datei.name
        datei.write_bytes(roh)


def test_die_ueberlegung_steht_nie_im_protokoll(welt, caplog):
    caplog.set_level("DEBUG")
    fragen = welt.modell.frage
    welt.modell.frage = lambda anfrage: replace(fragen(anfrage), gedanken="ERFUNDENE-UEBERLEGUNG")
    welt.lege_ab()
    welt.lauf()
    assert {z["gedanken"] for z in welt.zeilen("ki_aufrufe")} == {"ERFUNDENE-UEBERLEGUNG"}
    assert "ERFUNDENE-UEBERLEGUNG" not in caplog.text


def test_der_programmstand_ist_der_commit_und_nennt_offene_aenderungen(tmp_path, monkeypatch):
    def git(*worte):
        return subprocess.run(
            ["git", "-C", str(tmp_path), "-c", "user.name=Probe", "-c", "user.email=probe@example.org",
             *worte], check=True, capture_output=True, text=True).stdout.strip()

    monkeypatch.setenv("HOME", str(tmp_path))
    for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(programm, "_REPOSITORY", tmp_path)
    git("init", "--quiet")
    (tmp_path / "datei").write_text("eins")
    git("add", "datei")
    git("commit", "--quiet", "-m", "Probe")
    commit = git("rev-parse", "HEAD")
    assert programm.stand() == commit
    (tmp_path / "datei").write_text("zwei")
    assert programm.stand() == f"{commit}-dirty"
