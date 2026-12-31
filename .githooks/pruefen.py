#!/usr/bin/env python3
"""Hält Fotos, Bestandsdaten und Zugangsdaten aus dem öffentlichen Repository heraus.

  pruefen.py commit       vorgemerkte Dateien prüfen (Git-Hook pre-commit)
  pruefen.py push         alle noch nicht veröffentlichten Commits prüfen (Git-Hook pre-push)
  pruefen.py claude       Befehl von Claude Code prüfen, der die Hooks umgehen würde
  pruefen.py aktivieren   Git auf diese Hooks einstellen

Welche Dateien verboten sind, steht nur in .gitignore. Rückgabe 0: nichts gefunden,
1: blockiert, 2: Befehl für Claude Code abgelehnt. Gefundene Werte werden nie ausgegeben.
"""
import json
import re
import subprocess
import sys

GEHEIMNISSE = [
    ("privater Schlüssel", r"-----BEGIN [A-Z ]*PRIVATE KEY"),
    ("Databricks-Token", r"\bdapi[0-9a-f]{32}"),
    ("GitHub-Token", r"\b(?:gh[pousr]_[A-Za-z0-9]{36}|github_pat_[A-Za-z0-9_]{40})"),
    ("AWS-Schlüssel", r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
    ("Google-Schlüssel", r"\bAIza[0-9A-Za-z_-]{35}"),
    ("API-Schlüssel", r"\bsk-[A-Za-z0-9_-]{20,}"),
    ("Anmelde-Token (JWT)", r"\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\."),
    ("Zugangsdaten in einer Adresse", r"\b[a-z][a-z0-9+]*://[^\s/:@<>{}$]+:[^\s/:@<>{}$]{6,}@"),
]
GEHEIMNISSE = [(name, re.compile(muster)) for name, muster in GEHEIMNISSE]
# Schlüssel ohne eigenes Kennzeichen, etwa von Mistral: Name = Wert
ZUWEISUNG = re.compile(
    r"(?i)(?:key|token|secret|password|passwort|kennwort|schl(?:ü|ue)ssel)[\"']?\s*[:=]\s*"
    r"(?:\"([^\"\s]{12,})\"|'([^'\s]{12,})'|([A-Za-z0-9+/_=-]{16,})\s*(?:$|[#,;]))"
)
PLATZHALTER = re.compile(r"(?i)^[<$%{]|\{\{|\$\{|beispiel|example|platzhalter|changeme|xxxx")


def git(*args, eingabe=None, erlaubt=(0,)):
    r = subprocess.run(["git", *args], input=eingabe, capture_output=True)
    if r.returncode not in erlaubt:
        raise RuntimeError(f"git {args[0]}: {r.stderr.decode(errors='replace').strip()}")
    return r.stdout


def ausgeschlossen(pfade):
    """Pfade, die .gitignore ausschließt. Groß- und Kleinschreibung zählt nicht (IMG_1.JPG)."""
    if not pfade:
        return set()
    aus = git(
        "-c", "core.ignoreCase=true", "-c", "core.excludesFile=/dev/null",
        "check-ignore", "--no-index", "--stdin", "-z",
        eingabe=b"\0".join(pfade) + b"\0", erlaubt=(0, 1),
    )
    return {p for p in aus.split(b"\0") if p}


def art(inhalt):
    """Endung, unter der .gitignore diesen Inhalt kennt, oder None."""
    if inhalt.startswith(b"\xff\xd8\xff"):
        return b"jpg"
    if inhalt.startswith(b"\x89PNG\r\n"):
        return b"png"
    if inhalt.startswith(b"RIFF") and inhalt[8:12] == b"WEBP":
        return b"webp"
    if inhalt[4:8] == b"ftyp" and inhalt[8:12] in (b"heic", b"heix", b"mif1", b"msf1", b"avif"):
        return b"heic"
    if inhalt[:4] in (b"II*\0", b"MM\0*"):
        return b"dng"
    if inhalt.startswith(b"SQLite format 3\0"):
        return b"sqlite"
    if inhalt.startswith(b"PAR1"):
        return b"parquet"
    return None


def geheimnis(zeile):
    for name, muster in GEHEIMNISSE:
        treffer = muster.search(zeile)
        if treffer and not PLATZHALTER.search(treffer.group()):
            return name
    for treffer in ZUWEISUNG.finditer(zeile):
        in_anfuehrung = treffer.group(1) or treffer.group(2)
        wert = in_anfuehrung or treffer.group(3)
        gemischt = re.search(r"\d", wert) and re.search(r"[A-Za-z]", wert)
        if gemischt and not PLATZHALTER.search(wert):
            return "Passwort oder Schlüssel"
    return None


def text_pruefen(text, ort):
    return [
        f"{ort}:{nr}: {name}"
        for nr, zeile in enumerate(text.splitlines(), 1)
        if (name := geheimnis(zeile))
    ]


def dateien_pruefen(dateien):
    """dateien: Menge aus (Pfad, Blob)."""
    dateien = sorted(dateien)
    befunde = []
    verboten = ausgeschlossen([p for p, _ in dateien])
    for pfad, blob in dateien:
        name = pfad.decode(errors="replace")
        if pfad in verboten:
            befunde.append(f"{name}: laut .gitignore ausgeschlossen")
            continue
        inhalt = git("cat-file", "blob", blob)
        endung = art(inhalt)
        if endung:
            ordner = pfad.rpartition(b"/")[0]
            probe = (ordner + b"/" if ordner else b"") + b"probe." + endung
            if ausgeschlossen([probe]):
                befunde.append(f"{name}: Bild oder Datenbank unter anderem Namen")
            elif b"Exif\0\0" in inhalt or b"eXIf" in inhalt or b"EXIF" in inhalt[:65536]:
                befunde.append(f"{name}: Bild mit Metadaten, etwa Ort oder Gerät; vorher entfernen")
        elif b"\0" not in inhalt[:8000]:
            befunde += text_pruefen(inhalt.decode(errors="replace"), name)
    return befunde


def geaendert(*args):
    """Neue und geänderte Dateien aus der Rohausgabe von git diff-index oder git diff-tree."""
    teile = git(*args, "-r", "-z", "--no-renames", "--diff-filter=AMT").split(b"\0")
    dateien = set()
    for kopf, pfad in zip(teile[::2], teile[1::2]):
        _, modus, _, blob, _ = kopf.split()
        if modus != b"160000":
            dateien.add((pfad, blob.decode()))
    return dateien


def commit():
    leer = git("hash-object", "-t", "tree", "/dev/null").decode().strip()
    kopf = git("rev-parse", "-q", "--verify", "HEAD", erlaubt=(0, 1)).decode().strip()
    return dateien_pruefen(geaendert("diff-index", "--cached", kopf or leer))


def push(remote, zeilen):
    commits = []
    for zeile in zeilen:
        teile = zeile.split()
        if len(teile) == 4 and set(teile[1]) != {"0"}:
            commits += git("rev-list", teile[1], "--not", f"--remotes={remote}").decode().split()
    dateien, befunde = set(), []
    for sha in dict.fromkeys(commits):
        dateien |= geaendert("diff-tree", "--root", "-m", "--no-commit-id", sha)
        text = git("log", "-1", "--format=%B", sha).decode(errors="replace")
        befunde += text_pruefen(text, f"Commit-Text {sha[:9]}")
    return dateien_pruefen(dateien) + befunde


def umgehung(befehl):
    """Grund, warum Claude diesen Befehl nicht ausführen darf, oder None."""
    ohne_texte = re.sub(r"\"[^\"]*\"|'[^']*'", "''", befehl)
    for teil in re.split(r"[\n;|&]+", ohne_texte):
        if not re.search(r"\bgit\b", teil):
            continue
        if re.search(r"\b(?:commit|push|merge|am|rebase|pull)\b.*\s--no-veri", teil):
            return "--no-verify umgeht die Prüfung"
        if re.search(r"\bcommit\b.*\s-[a-zA-Z]*n", teil):
            return "git commit -n umgeht die Prüfung"
        if re.search(r"(?i)core\.hookspath", teil) and re.search(
            r"(?i)\s-c\s|--unset|hookspath[\s=]+(?!\.githooks\s*$)\S", teil
        ):
            return "core.hooksPath darf nur auf .githooks zeigen"
    return None


def main():
    modus = sys.argv[1] if len(sys.argv) > 1 else ""
    if modus == "aktivieren":
        git("config", "core.hooksPath", ".githooks")
        return 0
    if modus == "claude":
        grund = umgehung(json.load(sys.stdin).get("tool_input", {}).get("command", ""))
        if grund:
            print(f"Abgelehnt: {grund}. Ursache beheben oder den Besitzer fragen.", file=sys.stderr)
            return 2
        return 0
    if modus == "commit":
        befunde = commit()
    elif modus == "push":
        befunde = push(sys.argv[2], sys.stdin)
    else:
        print(__doc__, file=sys.stderr)
        return 1
    if not befunde:
        return 0
    print(f"Blockiert ({modus}), das Repository ist öffentlich:", file=sys.stderr)
    for befund in befunde:
        print(f"  {befund}", file=sys.stderr)
    if modus == "push":
        print("Den betroffenen Commit neu aufbauen; ein Folgecommit reicht nicht.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
