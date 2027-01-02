import os
import socket

import pytest
from kolophon_lokal.dienste import Zustand

from kolophon_betrieb import umgebung_dienst, zustand


class Genug(Exception):
    pass


class Welt:
    def __init__(self, inst, systemd):
        self.inst = inst
        self.aufrufe = []
        self.laeuft = False
        self.docker = [True]
        self.start_rc = 0
        self.meldung = "Start nicht möglich:\n- Port 15102 ist belegt"
        self.runden = 0
        self.grenze = 20
        self.bei_runde = {}
        self.bereit_in_runden = []
        self.gruende = []
        self.dienst = umgebung_dienst.Umgebungsdienst(
            inst, lokal=self._lokal, zustaende=self._zustaende, docker_da=self._docker_da, schlafe=self._schlafe,
            systemd=systemd)

    def _lokal(self, befehl):
        self.aufrufe.append(befehl)
        if befehl == "start":
            self.laeuft = self.start_rc == 0
            return self.start_rc, self.meldung if self.start_rc else ""
        self.laeuft = False
        return 0, ""

    def _zustaende(self):
        return [Zustand(n, self.laeuft, p) for n, p in (("unitycatalog", 1), ("postgres", 2), ("spark", 3))]

    def _docker_da(self):
        return self.docker.pop(0) if len(self.docker) > 1 else self.docker[0]

    def _schlafe(self, sekunden):
        self.runden += 1
        self.gruende.append(zustand.grund(self.inst, "umgebung"))
        self.bereit_in_runden.append(zustand.bereit(self.inst))
        if self.runden in self.bei_runde:
            self.bei_runde[self.runden]()
        if self.runden > self.grenze:
            raise Genug


@pytest.fixture
def w(inst, systemd):
    return Welt(inst, systemd)


def test_wartet_auf_docker_und_meldet_dann_bereit(w):
    w.docker = [False, False, False, True]
    with pytest.raises(Genug):
        w.dienst.laufe()
    assert w.aufrufe == ["start"]
    assert "Docker" in w.gruende[0] and not w.bereit_in_runden[0]
    assert w.bereit_in_runden[-1] and w.gruende[-1] == ""


def test_ausfall_beendet_den_dienst_damit_systemd_neu_startet(w, inst):
    w.bei_runde = {5: lambda: setattr(w, "laeuft", False)}
    assert w.dienst.laufe() == 1
    assert w.runden < 12
    assert "spark" in zustand.grund(inst, "umgebung")


def test_ein_einzelner_aussetzer_startet_nichts_neu(w):
    w.bei_runde = {5: lambda: setattr(w, "laeuft", False), 6: lambda: setattr(w, "laeuft", True)}
    with pytest.raises(Genug):
        w.dienst.laufe()


def test_gescheiterter_start(w, inst):
    w.start_rc = 2
    assert w.dienst.laufe() == 1
    assert "Port 15102" in zustand.grund(inst, "umgebung") and not zustand.bereit(inst)


def test_belegter_port_der_umgebung_nennt_das_programm(w, inst):
    with socket.socket() as anderer:
        anderer.bind(("127.0.0.1", 0))
        anderer.listen()
        port = anderer.getsockname()[1]
        inst.variablen["KOLOPHON_TEST_SPARK_PORT"] = str(port)
        w.start_rc, w.meldung = 2, f"Start nicht möglich:\n- Port {port} ist belegt (127.0.0.1)."
        assert w.dienst.laufe() == 1
        assert f"PID {os.getpid()}" in zustand.grund(inst, "umgebung")


def test_von_hand_gestartete_umgebung_wird_weder_uebernommen_noch_beendet(w, inst):
    w.laeuft = True
    w.grenze = 5
    with pytest.raises(Genug):
        w.dienst.laufe()
    assert w.aufrufe == [] and "von Hand" in w.gruende[-1]
    w.dienst.ende()
    assert w.aufrufe == [] and w.laeuft


def test_ist_sie_beendet_uebernimmt_der_dienst(w):
    w.laeuft = True
    w.bei_runde = {3: lambda: setattr(w, "laeuft", False)}
    with pytest.raises(Genug):
        w.dienst.laufe()
    assert w.aufrufe == ["start"]


def test_ende_beendet_selbst_gestartetes(w, inst):
    w.grenze = 2
    with pytest.raises(Genug):
        w.dienst.laufe()
    w.dienst.ende()
    assert w.aufrufe == ["start", "stop"] and not zustand.bereit(inst)


def test_reste_eines_abgestuerzten_laufs_gehoeren_dem_dienst(w):
    w.grenze = 2
    with pytest.raises(Genug):
        w.dienst.laufe()
    w.runden, w.aufrufe[:] = 0, []
    with pytest.raises(Genug):  # ohne ende(): etwa nach SIGKILL, die Container laufen noch
        w.dienst.laufe()
    assert w.aufrufe == ["start"]


def test_nach_ruhigem_lauf_beginnt_der_abstand_der_neustarts_von_vorne(w, inst, systemctl):
    w.grenze = 70
    for name in (inst.unit("umgebung"), inst.unit("server")):
        systemctl.aktiv.add(name)
        systemctl.werte[name] = {"NRestarts": "4", "ActiveEnterTimestampMonotonic": "0"}
    with pytest.raises(Genug):
        w.dienst.laufe()
    zurueckgesetzt = {a[1] for a in systemctl.aufrufe if a[0] == "reset-failed"}
    assert zurueckgesetzt == {inst.unit("umgebung"), inst.unit("server")}
