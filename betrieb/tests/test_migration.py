import json
import subprocess

import pytest

from kolophon_betrieb import migration


class Programm:
    """Stellt die Abfragen mit dem Programm der neuen Kopie nach."""

    def __init__(self, offen=(), zu_neu=(), sammlungen=(), anpassen="Katalog k: nichts zu tun", rc=0):
        self.probe = {"offen": list(offen), "zu_neu": list(zu_neu), "sammlungen": list(sammlungen)}
        self.anpassen, self.rc, self.aufrufe = anpassen, rc, []

    def __call__(self, argumente, env):
        self.aufrufe.append(argumente)
        assert "SPARK_REMOTE" in env and "PGPASSFILE" in env
        if argumente[0].endswith("python"):
            return subprocess.CompletedProcess(argumente, self.rc, json.dumps(self.probe), "Fehler: weg")
        return subprocess.CompletedProcess(argumente, self.rc, "", self.anpassen)


def _pruefe(inst, programm):
    return migration.hindernis(inst, inst.programm("a" * 40), programm)


def test_nichts_steht_an(inst):
    programm = Programm(sammlungen=["a"])
    assert _pruefe(inst, programm) is None
    for aufruf in programm.aufrufe:
        assert aufruf[0].startswith(str(inst.programm("a" * 40)))
        assert "--ausfuehren" not in aufruf


def test_migration_der_datenbank(inst):
    text = _pruefe(inst, Programm(offen=["0002_neu.sql"]))
    assert "0002_neu.sql" in text
    assert f"{inst.programm('a' * 40)}/sicherung/.venv/bin/kolophon-sicherung migrieren --ziel" in text
    assert f"--wurzel {inst.wurzel}" in text  # sonst nähme die Kopie ihr eigenes data/


def test_datenbank_ist_neuer_als_der_stand(inst):
    assert "0002_neu.sql" in _pruefe(inst, Programm(zu_neu=["0002_neu.sql"]))


def test_fehlende_spalten(inst):
    text = _pruefe(inst, Programm(sammlungen=["a"], anpassen="INFO Katalog k, Tabelle t: x fehlt"))
    assert "kolophon-sicherung sichern a" in text and "anpassen --sammlung a --ausfuehren" in text


def test_nicht_pruefbar_heisst_nicht_wechseln(inst):
    assert "nicht prüfen" in _pruefe(inst, Programm(rc=1))
