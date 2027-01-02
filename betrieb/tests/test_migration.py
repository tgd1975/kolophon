import json
import subprocess

import pytest

from kolophon_betrieb import migration


class Programm:
    """Stellt die beiden lesenden Befehle der anderen Kopie nach."""

    def __init__(self, ordner, offen=(), zu_neu=(), sammlungen=("a",), daten=True, fehlt=None, unbekannt=None):
        self.ordner = ordner
        self.server = {"offen": list(offen), "zu_neu": list(zu_neu), "sammlungen": list(sammlungen), "daten": daten}
        self.pipeline = {"fehlt": fehlt or {}, "unbekannt": unbekannt or {}}
        self.antwort = {}  # "server" oder "pipeline" -> (rc, stdout, stderr) oder eine Ausnahme
        self.aufrufe = []

    def __call__(self, argumente, env, cwd, frist):
        self.aufrufe.append(argumente)
        # Aus der Kopie und in ihr: Nichts aus einem beliebigen Ordner wird geladen, der die Zugänge sähe
        assert cwd == self.ordner and argumente[0].startswith(f"{self.ordner}/")
        assert "SPARK_REMOTE" in env and "PGPASSFILE" in env
        wer = "server" if argumente[0].endswith("kolophon-server") else "pipeline"
        antwort = self.antwort.get(wer, (0, json.dumps(getattr(self, wer)) + "\n", ""))
        if isinstance(antwort, Exception):
            raise antwort
        return subprocess.CompletedProcess(argumente, *antwort)


@pytest.fixture
def programm(inst):
    def neu(**werte):
        return Programm(inst.programm("a" * 40), **werte)

    return neu


def _pruefe(inst, programm, wechsel=True):
    return migration.hindernis(inst, inst.programm("a" * 40), wechsel, ausfuehren=programm)


def test_nichts_steht_an(inst, programm):
    lauf = programm(sammlungen=["a", "b"])
    assert _pruefe(inst, lauf) is None
    assert [a[1:] for a in lauf.aufrufe] == [
        ["migrationsstand"], *[["anpassen", "--sammlung", s, "--wurzel", str(inst.lokal().bilder), "--json"]
                               for s in ("a", "b")]]


def test_migration_der_datenbank_mit_daten(inst, programm):
    inst.variablen["KOLOPHON_TEST_PG_PORT"] = "25555"
    text = _pruefe(inst, programm(offen=["0002_neu.sql"]))
    ordner = inst.programm("a" * 40)
    assert "0002_neu.sql" in text
    assert f"{ordner}/sicherung/.venv/bin/kolophon-sicherung migrieren --ziel" in text
    assert f"--wurzel {inst.wurzel}" in text  # sonst nähme die Kopie ihr eigenes data/
    # Ohne diese zeigte der Aufruf auf andere Passwörter und Ports als die Dienste
    assert f"KOLOPHON_CONFIG={inst.variablen['KOLOPHON_CONFIG']}" in text and "KOLOPHON_TEST_PG_PORT=25555" in text
    assert "aktualisieren" in text
    # Sonst liefe der jetzige Stand gegen die migrierte Datenbank weiter
    assert text.index(f"systemctl --user stop {inst.unit('server')}") < text.index("migrieren --ziel")


def test_migration_einer_leeren_datenbank(inst, programm):
    text = _pruefe(inst, programm(offen=["0001_anfang.sql"], sammlungen=[], daten=False), wechsel=False)
    assert "/server/.venv/bin/kolophon-server migrieren" in text and "kolophon-sicherung" not in text
    assert f"systemctl --user restart {inst.unit('server')}" in text and "aktualisieren" not in text


def test_datenbank_ist_neuer_als_der_stand(inst, programm):
    assert "0002_neu.sql" in _pruefe(inst, programm(zu_neu=["0002_neu.sql"]))


def test_fehlende_spalten(inst, programm):
    text = _pruefe(inst, programm(fehlt={"verkauf": ["gruppe"]}))
    assert "verkauf.gruppe" in text
    assert "kolophon-sicherung sichern a" in text and "anpassen --sammlung a --ausfuehren" in text
    # Zwischen Ergänzen und Wechsel kann der laufende Stand nicht mehr schreiben: Server vorher anhalten
    assert text.index(f"systemctl --user stop {inst.unit('server')}") < text.index("--ausfuehren")
    assert "kolophon-betrieb aktualisieren" in text


def test_fehlende_spalten_des_laufenden_stands(inst, programm):
    text = _pruefe(inst, programm(fehlt={"verkauf": ["gruppe"]}), wechsel=False)
    # Erst der Neustart holt nach, was inzwischen liegen blieb
    assert text.index("--ausfuehren") < text.index(f"systemctl --user restart {inst.unit('server')}")


def test_spalten_die_der_stand_nicht_kennt(inst, programm):
    text = _pruefe(inst, programm(unbekannt={"verkauf": ["spaeter"]}))
    assert "verkauf.spaeter" in text and "Sicherung" in text and "--ausfuehren" not in text
    assert "kolophon-betrieb aktualisieren" not in text  # vor dem Wechsel zurück wäre das der falsche Rat


@pytest.mark.parametrize("werte", [{"unbekannt": {"verkauf": ["spaeter"]}}, {"zu_neu": ["0002_neu.sql"]}],
                         ids=["spalte", "datenbank"])
def test_laeuft_ein_zu_alter_stand_hilft_der_neuere(inst, programm, werte):
    assert "kolophon-betrieb aktualisieren" in _pruefe(inst, programm(**werte), wechsel=False)


@pytest.mark.parametrize("wer", ["server", "pipeline"])
@pytest.mark.parametrize("aus", ["", "kein JSON\n", "{}\n", "[]\n", '{"offen": []}\n'])
def test_unlesbare_antwort_heisst_nicht_pruefbar(inst, programm, wer, aus):
    lauf = programm()
    lauf.antwort[wer] = (0, aus, "")
    assert "nicht prüfen" in _pruefe(inst, lauf)


def test_gescheiterte_abfrage_nennt_sammlung_und_grund(inst, programm):
    lauf = programm(sammlungen=["kisten"])
    lauf.antwort["pipeline"] = (1, "", "2027 ERROR Lauf abgebrochen: AnalysisException\n"
                                       '  File "x.py", line 3, in f\n    y()\n')
    text = _pruefe(inst, lauf)
    assert "nicht prüfen" in text and "kisten" in text and "AnalysisException" in text and "y()" not in text


def test_gescheiterte_abfrage_der_datenbank(inst, programm):
    lauf = programm()
    lauf.antwort["server"] = (1, "", "Fehler: PostgreSQL ist nicht erreichbar (lokal/README.md).\n")
    assert "PostgreSQL ist nicht erreichbar" in _pruefe(inst, lauf)


def test_zeitablauf_wird_so_genannt(inst, programm):
    lauf = programm()
    lauf.antwort["pipeline"] = subprocess.TimeoutExpired("x", 300)
    text = _pruefe(inst, lauf)
    assert "nicht prüfen" in text and "300 s" in text
