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
FORMATE = {
    "jpg": JPEG,
    "png": b"\x89PNG\r\n\x1a\n" + b"\0" * 40,
    "webp": b"RIFF\0\0\0\0WEBPVP8 " + b"\0" * 40,
    "heic": b"\0\0\0\x18ftypheic" + b"\0" * 40,
    "dng": b"II*\0" + b"\0" * 40,
    "sqlite": b"SQLite format 3\0" + b"\0" * 40,
    "parquet": b"PAR1" + b"\0" * 40,
}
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

    def blockiert(self, pfad, inhalt, grund, *geheim):
        self.datei(pfad, inhalt)
        r = self.committen()
        self.assertNotEqual(r.returncode, 0, f"{pfad} wurde durchgelassen")
        self.assertIn(grund, r.stderr)
        for wert in geheim:
            self.assertNotIn(wert, r.stderr + r.stdout)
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

    def test_kopien_von_env_dateien(self):
        for pfad in ("server/prod.env.bak", "prod.env.old", ".env~", "server/kolophon.env~",
                     "server/.env (Kopie)", ".env (copy)", ".env-old", ".env_backup", ".envrc",
                     "prod.env (Kopie)", "prod.env-old", "prod.env_backup", "prod.env 2",
                     "server/.ENV", ".Env.bak", "PROD.ENV", "prod.Env-old"):
            with self.subTest(pfad):
                self.blockiert(pfad, "künstlich", "laut .gitignore")
        for pfad in (".env.example", "server/.env.example"):
            with self.subTest(pfad):
                self.erlaubt(pfad, "MISTRAL_API_KEY=\n")

    def test_umbenannte_fotos_und_datenbanken(self):
        for name, inhalt in FORMATE.items():
            with self.subTest(name):
                self.blockiert("core/probe.txt", inhalt, "unter anderem Namen")

    def test_ausnahmeordner_nur_fuer_bilder_ohne_metadaten(self):
        self.erlaubt("docs/bilder/skizze.jpg", JPEG)
        self.erlaubt("docs/bilder/skizze.png", FORMATE["png"])
        self.erlaubt("docs/bilder/skizze.webp", FORMATE["webp"])
        self.erlaubt("apps/erfassung/src/main/res/drawable/symbol.webp", FORMATE["webp"])
        for name in ("heic", "dng", "sqlite", "parquet"):
            with self.subTest(name):
                self.blockiert("docs/bilder/probe.jpg", FORMATE[name], "unter anderem Namen")
        self.blockiert("docs/bilder/regal.csv", "künstlich", "laut .gitignore")
        xmp = b"http://ns.adobe.com/xap/1.0/\0<exif:GPSLatitude>"
        for name, inhalt in {
            "jpg-exif": JPEG + b"Exif\0\0GPS",
            "jpg-xmp": JPEG + xmp,
            "jpg-iptc": JPEG + b"Photoshop 3.0\0" + b"8BIM",
            "png-exif": FORMATE["png"] + b"eXIfGPS",
            "png-xmp": FORMATE["png"] + b"iTXtXML:com.adobe.xmp\0GPS",
            "webp-exif-am-ende": b"RIFF\0\0\0\0WEBPVP8X\x0a\0\0\0\x08" + b"\0" * 70000 + b"EXIFGPS",
        }.items():
            with self.subTest(name):
                self.blockiert("docs/bilder/foto.jpg", inhalt, "Metadaten")

    def test_geheimnisse_mit_kennzeichen(self):
        faelle = {
            "privater Schlüssel": "-----BEGIN RSA " + "PRIVATE KEY-----",
            "Databricks-Token": "dapi" + "0123456789abcdef" * 2,
            "GitHub-Token": "ghp_" + "a1B2c3" * 6,
            "AWS-Schlüssel": "AKIA" + "ABCDEFGH12345678",
            "Google-Schlüssel": "AIza" + "aB3_-" * 7,
            "API-Schlüssel": "sk-" + "ant-abcdefgh12345678",
            "Anmelde-Token (JWT)": "eyJ" + "hbGciOiJIUzI1." + "eyJ" + "zdWIiOiIxMjM.abc",
            "Zugangsdaten in einer Adresse": "postgresql://nutzer:" + "geheim123@server/db",
            "Anmelde-Token": "Authorization: Bearer " + "abcdefgh-ijkl-mnop-qrst",
            "eingebettetes Foto": "/9j/" + "4AAQ" * 20,
        }
        for name, wert in faelle.items():
            with self.subTest(name):
                self.blockiert("server/a.py", f"erste Zeile\nx {wert}\n", f"server/a.py:2: {name}\n", wert)

    def test_schluessel_ohne_kennzeichen(self):
        klein = "k3f9a7c2e8b1d6m4p0q5"
        zeilen = [f"MISTRAL_API_KEY={MISTRAL}", f'api_key = "{MISTRAL}"', f"  token: {MISTRAL}",
                  f'{{"password": "{MISTRAL}"}}', f"curl -H 'Authorization: Bearer {MISTRAL}'",
                  f"MISTRAL_API_KEY={MISTRAL} python a.py", f"`MISTRAL_API_KEY={MISTRAL}`",
                  f'os.environ["MISTRAL_API_KEY"] = "{MISTRAL}"', f'api_key: str = "{MISTRAL}"',
                  f'<string name="api_key">{MISTRAL}</string>', f'"api_key = \\"{MISTRAL}\\""',
                  f"<schluessel> oder {MISTRAL}"]
        zeilen += [z.replace(MISTRAL, klein) for z in zeilen[:4] + zeilen[5:9]]
        zeilen += ["MISTRAL_API_KEY=abcdefGHIJKLmnopQRST" + "uvwxYZabcd7f"]
        zeilen += ["token = 123e4567-e89b-" + "12d3-a456-426614174000", 'passwort = "Sommer!' + 'Regal2026"']
        for zeile in zeilen:
            with self.subTest(zeile):
                self.blockiert("config/a.yaml", zeile, "config/a.yaml:1: ", MISTRAL, klein, "Regal2026")
        self.blockiert("config/a.txt", f"\ufeffkey={MISTRAL}".encode("utf-16-le"), "config/a.txt:1: ", MISTRAL)
        self.blockiert(f"docs/{MISTRAL}.md", "x", "Dateiname enthält", MISTRAL)

    def test_harmloses(self):
        self.erlaubt("server/b.py", "\n".join([
            'API_KEY = os.environ["MISTRAL_API_KEY"]',
            'token = "<hier-token-1234567890>"',
            'password: "${DATENBANK_PASSWORT_1}"',
            "schluessel = exemplar_schluessel_bilden(isbn, 1)",
            "isbn = 9783161484100",
            "https://example.org:8080/pfad@v1",
            'val cacheKey = "books_v2_list"',
            'PREF_KEY = "kolophon.settings.v1"',
            'primary_key = "exemplar_id_v2"',
            "key: gradle-cache-v1-linux",
            "key = exemplarSchluesselIsbn13",
            "Fremdschlüssel = sammlung_id_und_isbn13",
            'api_key = "test-key-123456"',
            'password = "test-passwort-1"',
            "postgresql://postgres:postgres@localhost:5432/test",
            "commit 046d6863e56b281bf8783a70065c2e96e67f5952",
            '"integrity": "sha512-' + MISTRAL + '/zz+Q=="',
        ]))
        self.erlaubt("server/.env.example", "MISTRAL_API_KEY=\n")

    def test_bestehende_datei_geaendert(self):
        self.erlaubt("config/a.yaml", "modell: gross\n")
        self.datei("config/a.yaml", f"modell: gross\nkey: {MISTRAL}\n")
        r = self.committen()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("config/a.yaml:2", r.stderr)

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

    def test_geheimnis_in_datei_wieder_entfernt(self):
        self.datei("config/a.yaml", f"key: {MISTRAL}\n")
        self.committen("--no-verify")
        self.datei("config/a.yaml", "key: aus_der_umgebung\n")
        self.assertEqual(self.committen().returncode, 0)
        r = self.pushen()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("config/a.yaml:1", r.stderr)
        self.assertNotIn(MISTRAL, r.stderr)

    def test_veroeffentlichtes_sperrt_keinen_merge(self):
        self.git("switch", "-q", "-c", "neben")
        self.datei("eigenes.txt", "eins")
        self.datei("gemeinsam.txt", "neben")
        self.assertEqual(self.committen().returncode, 0)
        self.git("switch", "-q", "main")
        self.datei("alt.csv", "künstlich")
        self.datei("gemeinsam.txt", "main")
        self.committen("--no-verify")
        self.git("push", "-q", "--no-verify", "origin", "main")
        self.git("switch", "-q", "neben")
        self.assertNotEqual(self.git("merge", "-q", "main", ok=False).returncode, 0)
        self.datei("gemeinsam.txt", "beide")
        r = self.committen()
        self.assertEqual(r.returncode, 0, r.stderr)
        r = self.pushen()
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_geheimnis_im_tag(self):
        self.git("tag", "-a", "v1", "-m", f"key={MISTRAL}")
        r = self.git("push", "-q", "origin", "v1", ok=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("Tag-Text", r.stderr)
        self.assertNotIn(MISTRAL, r.stderr)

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
        self.assertEqual(self.committen().returncode, 0)
        self.assertEqual(self.pushen().returncode, 0)
        self.assertEqual(self.git("push", "-q", "origin", "--delete", "zweig").returncode, 0)


class Claude(unittest.TestCase):
    def aufruf(self, befehl):
        return subprocess.run([sys.executable, HIER / "pruefen.py", "claude"], capture_output=True,
                              input=json.dumps({"tool_input": {"command": befehl}}), text=True).returncode

    def test_umgehung_abgelehnt(self):
        for befehl in ("git commit --no-verify -m 'x'", "cd a && git push --no-verify", "git commit -nm x",
                       "git commit -an -m x", "git -c core.hooksPath=/dev/null commit -m x",
                       "git config core.hooksPath /dev/null", "git config --unset core.hooksPath",
                       "git config unset core.hooksPath", "git commit \\\n  --no-verify -m x",
                       "git commit '--no-verify' -m x", "git -c 'core.hooksPath=/dev/null' commit -m x",
                       "sh -c 'git commit --no-verify -m x'", "git -C ../a commit -q -n -m x",
                       "git status\ngit push --no-verify"):
            with self.subTest(befehl):
                self.assertEqual(self.aufruf(befehl), 2)

    def test_uebliches_erlaubt(self):
        heredoc = "git commit -m \"$(cat <<'EOF'\nBei „los\" nie git commit --no-verify\nEOF\n)\""
        for befehl in ("git commit -m 'Hinweis zu --no-verify'", "git push -u origin zweig", "git log -n 3",
                       "git commit -q -m x && git log -n 3", "git config core.hooksPath .githooks",
                       "git config --get core.hooksPath 2>/dev/null", "git commit --amend --no-edit", "ls -n",
                       "git config core.hooksPath '.githooks' 2>&1", "git log --grep commit -n 5",
                       "git grep -n core.hooksPath -- docs", "git commit -uno -m x", "git push -n",
                       "git commit -m -n", "git pull --no-verify-signatures", heredoc,
                       "git commit -F - <<EOF\nkein --no-verify\nEOF"):
            with self.subTest(befehl):
                self.assertEqual(self.aufruf(befehl), 0)


class Einstellungen(unittest.TestCase):
    def test_fehlender_ordner_sperrt_keine_befehle(self):
        hooks = json.loads((HIER.parent / ".claude/settings.json").read_text())["hooks"]
        for ereignis in ("SessionStart", "PreToolUse"):
            befehl = hooks[ereignis][0]["hooks"][0]["command"]
            for ordner in ("/gibt/es/nicht", tempfile.gettempdir()):
                with self.subTest(ereignis=ereignis, ordner=ordner):
                    r = subprocess.run(["sh", "-c", befehl], input="{}", text=True, capture_output=True,
                                       env=os.environ | {"CLAUDE_PROJECT_DIR": ordner})
                    self.assertEqual(r.returncode, 0, r.stderr)

    def test_umgehung_kommt_beim_skript_an(self):
        hooks = json.loads((HIER.parent / ".claude/settings.json").read_text())["hooks"]
        r = subprocess.run(["sh", "-c", hooks["PreToolUse"][0]["hooks"][0]["command"]], text=True,
                           input=json.dumps({"tool_input": {"command": "git push --no-verify"}}),
                           capture_output=True, env=os.environ | {"CLAUDE_PROJECT_DIR": str(HIER.parent)})
        self.assertEqual(r.returncode, 2, r.stderr)


if __name__ == "__main__":
    unittest.main()
