import os
import socket
import subprocess
import sys

from kolophon_lokal import lauschen

KOPF = "  sl  local_address rem_address   st tx_queue rx_queue tr tm->when retrnsmt   uid  timeout inode\n"


def _zeile(adresse, zustand, inode):
    return f"   0: {adresse} 00000000:0000 {zustand} 00000000:00000000 00:00000000 00000000  1000 0 {inode} 1\n"


def test_liest_nur_lauschende_und_erkennt_die_schleife(tmp_path):
    (tmp_path / "tcp").write_text(
        KOPF + _zeile("0100007F:3A98", "0A", 1) + _zeile("00000000:46A0", "0A", 2) + _zeile("0100007F:0050", "01", 3)
    )
    (tmp_path / "tcp6").write_text(
        KOPF + _zeile("0000000000000000FFFF00000100007F:1F90", "0A", 4)
        + _zeile("00000000000000000000000000000000:1F91", "0A", 5)
        + _zeile("00000000000000000000000001000000:1F92", "0A", 6)
    )
    gefunden = {s.port: s for s in lauschen.lauschende(tmp_path)}
    assert sorted(gefunden) == [8080, 8081, 8082, 15000, 18080]
    assert gefunden[15000].adresse == "127.0.0.1" and gefunden[15000].nur_lokal
    assert not gefunden[18080].nur_lokal
    assert gefunden[8080].nur_lokal and gefunden[8082].nur_lokal
    assert not gefunden[8081].nur_lokal


def test_findet_die_sockets_eines_prozesses():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        s.listen()
        ports = {x.port for x in lauschen.lauschende_von(os.getpid())}
        assert s.getsockname()[1] in ports


def test_nennt_nur_die_sockets_des_gefragten_prozesses():
    kind_code = ("import socket, sys, time\ns = socket.socket(); s.bind(('127.0.0.1', 0)); s.listen()\n"
                 "print(s.getsockname()[1], flush=True); time.sleep(60)")
    kind = subprocess.Popen([sys.executable, "-c", kind_code], stdout=subprocess.PIPE, text=True)
    try:
        port_des_kindes = int(kind.stdout.readline())
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            s.listen()
            eigene = {x.port for x in lauschen.lauschende_von(os.getpid())}
            seine = {x.port for x in lauschen.lauschende_von(kind.pid)}
            assert port_des_kindes not in eigene
            assert seine == {port_des_kindes}
    finally:
        kind.kill()
        kind.wait()
