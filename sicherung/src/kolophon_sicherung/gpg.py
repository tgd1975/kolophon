"""Verschlüsseln mit GnuPG: OpenPGP, AES-256 mit Prüfung der Unversehrtheit (MDC).

Das Passwort geht über eine eigene Pipe an gpg, nie in die Befehlszeile, die Umgebung oder ein
Protokoll. Ohne Konfiguration des Benutzers (`--no-options`) und ohne gemerkte Passwörter
(`--no-symkey-cache`): Sonst öffnete auch ein falsches Passwort eine eben geschriebene Datei.
"""
import contextlib
import os
import subprocess
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import BinaryIO

from .fehler import Abgelehnt

PROGRAMM = "gpg"
_IMMER = ("--no-options", "--batch", "--no-tty", "--no-symkey-cache", "--pinentry-mode", "loopback")
_VERSCHLUESSELN = (
    "--symmetric", "--cipher-algo", "AES256", "--s2k-mode", "3", "--s2k-digest-algo", "SHA512",
    "--s2k-count", "65011712", "--compress-algo", "none", "--output", "-",
)
_BLOCK = 1 << 20
UNLESBAR = ("Die Datei lässt sich nicht entschlüsseln: falsches Passwort, beschädigt, gekürzt oder "
            "keine Sicherung von Kolophon.")


def pruefe_passwort(passwort: str) -> None:
    if not passwort or len(passwort) > 1000 or "\n" in passwort or "\r" in passwort:
        raise Abgelehnt("Das Passwort fehlt oder ist unbrauchbar.")


@contextmanager
def _starte(argumente: tuple, passwort: str, meldungen: BinaryIO, **rohre) -> Iterator[subprocess.Popen]:
    pruefe_passwort(passwort)
    lesen, schreiben = os.pipe()
    try:
        try:
            os.write(schreiben, passwort.encode() + b"\n")
        finally:
            os.close(schreiben)
        try:
            prozess = subprocess.Popen(
                [PROGRAMM, *_IMMER, "--passphrase-fd", str(lesen), "--status-fd", "2", *argumente],
                stderr=meldungen, pass_fds=(lesen,), **rohre)
        except FileNotFoundError:
            raise Abgelehnt("gpg (GnuPG) fehlt: sudo apt install gnupg") from None
    finally:
        os.close(lesen)
    with prozess:
        try:
            yield prozess
        finally:
            if prozess.poll() is None:
                prozess.kill()


def _zustaende(meldungen: BinaryIO) -> set[str]:
    meldungen.seek(0)
    zeilen = meldungen.read().decode(errors="replace").splitlines()
    return {z.split()[1] for z in zeilen if z.startswith("[GNUPG:] ") and len(z.split()) > 1}


@contextmanager
def verschluesseln(ziel: BinaryIO, passwort: str) -> Iterator[BinaryIO]:
    """Was in den gelieferten Strom geschrieben wird, landet verschlüsselt in `ziel`."""
    fehler = "Das Verschlüsseln ist gescheitert (ist der Datenträger voll?)."
    with tempfile.TemporaryFile() as meldungen:
        with _starte(_VERSCHLUESSELN, passwort, meldungen, stdin=subprocess.PIPE,
                     stdout=ziel) as prozess:
            try:
                yield prozess.stdin
                prozess.stdin.close()
            except BrokenPipeError:
                raise Abgelehnt(fehler) from None
            finally:
                # Vor dem Beenden von gpg: Sonst ersetzte der Fehler beim Schließen den eigentlichen
                with contextlib.suppress(OSError):
                    prozess.stdin.close()
            if prozess.wait():
                raise Abgelehnt(fehler)


@contextmanager
def entschluesseln(quelle: Path, passwort: str) -> Iterator[BinaryIO]:
    """Der Klartext als Strom. Erst wenn der Block ohne Fehler endet, war die Datei unversehrt.

    gpg liefert Text aus, bevor es ihn geprüft hat: Wer hier liest, darf nichts davon verwenden,
    was er nicht anders geprüft hat (siehe `archiv.lies`).
    """
    with tempfile.TemporaryFile() as meldungen:
        with _starte(("--decrypt", "--", str(quelle)), passwort, meldungen, stdin=subprocess.DEVNULL,
                     stdout=subprocess.PIPE) as prozess:
            def pruefe():
                while prozess.stdout.read(_BLOCK):
                    pass
                code, zustaende = prozess.wait(), _zustaende(meldungen)
                # Ohne DECRYPTION_OKAY war es gar nicht verschlüsselt: gpg liefe auch dann durch
                if code or "DECRYPTION_OKAY" not in zustaende or "BADMDC" in zustaende:
                    raise Abgelehnt(UNLESBAR)

            try:
                yield prozess.stdout
            except Exception:
                pruefe()  # Meist ist die Datei der Grund, dann sagt das diese Meldung
                raise
            pruefe()
