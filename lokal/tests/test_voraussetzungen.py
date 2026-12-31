import socket
import subprocess

import pytest

from kolophon_lokal import voraussetzungen as v


def _java(version):
    def ausfuehren(argumente, **_):
        return subprocess.CompletedProcess(argumente, 0, "", f'openjdk version "{version}" 2026-01-01\n')

    return ausfuehren


def test_java_17_genuegt():
    assert v.pruefe_java("/x/java", _java("17.0.21")) is None


def test_anderes_oder_fehlendes_java_wird_erklaert():
    assert "Java 17" in v.pruefe_java("/x/java", _java("21.0.1"))
    assert "openjdk-17" in v.pruefe_java(None)


def test_docker_fehlt_oder_antwortet_nicht():
    assert "Docker" in v.pruefe_docker(None)

    def kaputt(argumente, **_):
        return subprocess.CompletedProcess(argumente, 1, "", "permission denied")

    meldung = v.pruefe_docker("/usr/bin/docker", kaputt)
    assert "Docker" in meldung and "permission denied" in meldung


def test_platz_und_speicher(tmp_path):
    assert v.pruefe_platz(tmp_path / "neu" / "tief", 1) is None
    assert "frei" in v.pruefe_platz(tmp_path, 10**18)
    meminfo = tmp_path / "meminfo"
    meminfo.write_text("MemTotal: 16000000 kB\nMemAvailable:  1000000 kB\n")
    assert "Arbeitsspeicher" in v.pruefe_speicher(2 * 1024**3, meminfo)
    assert v.pruefe_speicher(100 * 1024**2, meminfo) is None


def test_belegter_port_wird_mit_einstellung_genannt():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        s.listen()
        port = s.getsockname()[1]
        meldung = v.pruefe_port(port, "KOLOPHON_TEST_SPARK_PORT")
    assert str(port) in meldung and "KOLOPHON_TEST_SPARK_PORT" in meldung
    assert v.pruefe_port(port, "KOLOPHON_TEST_SPARK_PORT") is None


@pytest.mark.parametrize("version, genuegt", [("27.5.1", False), ("20.10.24", False), ("28.0.0", True), ("29.10.2", True)])
def test_docker_braucht_version_28(version, genuegt):
    def info(argumente, **_):
        return subprocess.CompletedProcess(argumente, 0, version + "\n", "")

    meldung = v.pruefe_docker("/usr/bin/docker", info)
    assert meldung is None if genuegt else "28" in meldung and version in meldung


def test_auch_ein_lauscher_auf_ipv6_belegt_den_port():
    """Der Spark-Client löst localhost auf und fragt zuerst [::1]: Dort darf niemand Fremdes sitzen."""
    with socket.socket(socket.AF_INET6) as s:
        s.bind(("::1", 0))
        s.listen()
        meldung = v.pruefe_port(s.getsockname()[1], "KOLOPHON_TEST_SPARK_PORT")
    assert meldung and "belegt" in meldung
