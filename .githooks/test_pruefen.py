"""Tests für die Hooks, mit künstlichen Daten in Wegwerf-Repositories.

Falsche Schlüssel sind hier zusammengesetzt, damit die Prüfung nicht auf diese Datei anspringt.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HIER = Path(__file__).resolve().parent
JPEG = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00" + b"\x00" * 40
MISTRAL = "aB3dE5fG7hJ9kL1m" + "N2pQ4rS6tU8vW0xY"


class Basis(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name) / "repo"
        self.fern = Path(self.tmp.name) / "fern.git"
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.env |= {"GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_SYSTEM": "/dev/null"}
        subprocess.run(["git", "init", "-q", "--bare", self.fern], check=True, env=self.env)
        subprocess.run(["git", "init", "-q", "-b", "main", self.repo], check=True, env=self.env)
        shutil.copytree(HIER, self.repo / ".githooks", ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copy(HIER.parent / ".gitignore", self.repo)
        self.git("config", "user.name", "Test")
        self.git("config", "user.email", "test@example.org")
        self.git("remote", "add", "origin", str(self.fern))
        subprocess.run([sys.executable, ".githooks/pruefen.py", "aktivieren"],
                       cwd=self.repo, check=True, env=self.env)
        self.git("add", ".")
        self.git("commit", "-q", "-m", "Anfang")
        self.git("push", "-q", "origin", "main")

    def git(self, *args, ok=True):
        r = subprocess.run(["git", *args], cwd=self.repo, env=self.env, capture_output=True, text=True)
        if ok:
            self.assertEqual(r.returncode, 0, r.stderr)
        return r

    def datei(self, pfad, inhalt):
        ziel = self.repo / pfad
        ziel.parent.mkdir(parents=True, exist_ok=True)
        ziel.write_bytes(inhalt if isinstance(inhalt, bytes) else inhalt.encode())
        self.git("add", "-f", "--", pfad)

    def committen(self, *extra):
        return self.git("commit", "-q", "-m", "Änderung", *extra, ok=False)

    def blockiert(self, pfad, inhalt, grund):
        self.datei(pfad, inhalt)
        r = self.committen()
        self.assertNotEqual(r.returncode, 0, f"{pfad} wurde durchgelassen")
        self.assertIn(grund, r.stderr)
        self.git("rm", "-q", "--cached", "-f", "--", pfad)
        return r

    def erlaubt(self, pfad, inhalt):
        self.datei(pfad, inhalt)
        r = self.committen()
        self.assertEqual(r.returncode, 0, r.stderr)


class Commit(Basis):
    def test_dateien_laut_gitignore(self):
        for pfad in ("regal.jpg", "IMG_1.JPG", "fotos/a.txt", "data/namen.txt", "docs/bestand.csv",
                     "server/.env", "apps/release.keystore", "Regal Süd 1.jpeg"):
            with self.subTest(pfad):
                self.blockiert(pfad, "künstlich", "laut .gitignore")

    def test_umbenanntes_foto_und_datenbank(self):
        self.blockiert("docs/regal.txt", JPEG, "unter anderem Namen")
        self.blockiert("core/test.bin", b"SQLite format 3\0" + b"\0" * 90, "unter anderem Namen")

    def test_bild_der_dokumentation(self):
        self.erlaubt("docs/bilder/skizze.jpg", JPEG)
        self.blockiert("docs/bilder/foto.jpg", JPEG + b"Exif\0\0GPS", "Metadaten")

    def test_geheimnisse(self):
        faelle = {
            "privater Schlüssel": "-----BEGIN RSA " + "PRIVATE KEY-----",
            "Databricks-Token": "x = dapi" + "0123456789abcdef" * 2,
            "GitHub-Token": "ghp_" + "a1B2c3" * 6,
            "Zugangsdaten in einer Adresse": "postgresql://nutzer:" + "geheim123@server/db",
        }
        for name, zeile in faelle.items():
            with self.subTest(name):
                self.blockiert("server/a.py", f"erste Zeile\n{zeile}\n", f"server/a.py:2: {name}")
        for zeile in (f"MISTRAL_API_KEY={MISTRAL}", f'api_key = "{MISTRAL}"', f"  token: {MISTRAL}",
                      f'{{"password": "{MISTRAL}"}}'):
            with self.subTest(zeile[:12]):
                r = self.blockiert("config/a.yaml", zeile, "Passwort oder Schlüssel")
                self.assertNotIn(MISTRAL, r.stderr + r.stdout)

    def test_harmloses(self):
        self.erlaubt("server/b.py", "\n".join([
            'API_KEY = os.environ["MISTRAL_API_KEY"]',
            'token = "<hier-token-1234567890>"',
            'password: "${DATENBANK_PASSWORT_1}"',
            "schluessel = exemplar_schluessel_bilden(isbn, 1)",
            "isbn = 9783161484100",
            "https://example.org:8080/pfad@v1",
        ]))
        self.erlaubt("server/.env.example", "MISTRAL_API_KEY=\n")

    def test_loeschen_bleibt_moeglich(self):
        self.datei("alt.csv", "künstlich")
        self.assertEqual(self.committen("--no-verify").returncode, 0)
        self.git("rm", "-q", "alt.csv")
        self.assertEqual(self.committen().returncode, 0)

    def test_im_worktree(self):
        self.git("worktree", "add", "-q", "../zweig", "-b", "zweig")
        self.repo = self.repo.parent / "zweig"
        self.blockiert("regal.jpg", JPEG, "laut .gitignore")


class Push(Basis):
    def pushen(self):
        return self.git("push", "-q", "origin", "HEAD:zweig", ok=False)

    def test_wieder_entfernt_ist_trotzdem_im_verlauf(self):
        self.datei("regal.jpg", JPEG)
        self.committen("--no-verify")
        self.git("rm", "-q", "regal.jpg")
        self.committen()
        r = self.pushen()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("regal.jpg", r.stderr)

    def test_geheimnis_im_commit_text(self):
        self.git("commit", "-q", "--allow-empty", "-m", f"Test\n\nMISTRAL_API_KEY={MISTRAL}")
        r = self.pushen()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("Commit-Text", r.stderr)
        self.assertNotIn(MISTRAL, r.stderr)

    def test_im_merge_dazugekommen(self):
        self.git("switch", "-q", "-c", "neben")
        self.git("commit", "-q", "--allow-empty", "-m", "neben")
        self.git("switch", "-q", "main")
        self.git("merge", "-q", "--no-ff", "--no-commit", "neben")
        self.datei("daten.csv", "künstlich")
        self.committen("--no-verify")
        self.assertIn("daten.csv", self.pushen().stderr)

    def test_sauber_und_zweig_loeschen(self):
        self.datei("core/buch.py", "titel = None\n")
        self.committen()
        self.assertEqual(self.pushen().returncode, 0)
        self.assertEqual(self.git("push", "-q", "origin", "--delete", "zweig").returncode, 0)


class Claude(unittest.TestCase):
    def aufruf(self, befehl):
        return subprocess.run([sys.executable, HIER / "pruefen.py", "claude"], capture_output=True,
                              input=json.dumps({"tool_input": {"command": befehl}}), text=True).returncode

    def test_umgehung_abgelehnt(self):
        for befehl in ("git commit --no-verify -m 'x'", "cd a && git push --no-verify", "git commit -nm x",
                       "git commit -an -m x", "git -c core.hooksPath=/dev/null commit -m x",
                       "git config core.hooksPath /dev/null", "git config --unset core.hooksPath"):
            with self.subTest(befehl):
                self.assertEqual(self.aufruf(befehl), 2)

    def test_uebliches_erlaubt(self):
        for befehl in ("git commit -m 'Hinweis zu --no-verify'", "git push -u origin zweig", "git log -n 3",
                       "git commit -q -m x && git log -n 3", "git config core.hooksPath .githooks",
                       "git config --get core.hooksPath", "git commit --amend --no-edit", "ls -n"):
            with self.subTest(befehl):
                self.assertEqual(self.aufruf(befehl), 0)


if __name__ == "__main__":
    unittest.main()
