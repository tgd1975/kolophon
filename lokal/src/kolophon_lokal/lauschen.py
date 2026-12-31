"""Liest aus /proc, welche TCP-Ports auf welchen Adressen lauschen."""
import ipaddress
import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Socket:
    adresse: str
    port: int
    inode: int

    @property
    def nur_lokal(self):
        adresse = ipaddress.ip_address(self.adresse)
        return (getattr(adresse, "ipv4_mapped", None) or adresse).is_loopback


def _adresse(hex_adresse):
    # /proc schreibt je vier Byte in der Reihenfolge des Rechners (hier: kleinstes Byte zuerst).
    roh = bytes.fromhex(hex_adresse)
    return str(ipaddress.ip_address(b"".join(roh[i:i + 4][::-1] for i in range(0, len(roh), 4))))


def lauschende(netz=Path("/proc/net")):
    gefunden = []
    for name in ("tcp", "tcp6"):
        for zeile in (Path(netz) / name).read_text().splitlines()[1:]:
            felder = zeile.split()
            if felder[3] != "0A":
                continue
            adresse, port = felder[1].split(":")
            gefunden.append(Socket(_adresse(adresse), int(port, 16), int(felder[9])))
    return gefunden


def lauschende_von(pid):
    """Lauschende Sockets eines eigenen Prozesses."""
    inodes = set()
    for eintrag in Path(f"/proc/{pid}/fd").iterdir():
        try:
            ziel = os.readlink(eintrag)
        except OSError:
            continue
        if ziel.startswith("socket:["):
            inodes.add(int(ziel[8:-1]))
    return [s for s in lauschende() if s.inode in inodes]
