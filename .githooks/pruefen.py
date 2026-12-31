#!/usr/bin/env python3
"""Hält Fotos, Bestandsdaten und Zugangsdaten aus dem öffentlichen Repository heraus.

  pruefen.py commit       vorgemerkte Dateien prüfen (Git-Hook pre-commit)
  pruefen.py push         alle noch nicht veröffentlichten Commits prüfen (Git-Hook pre-push)
  pruefen.py claude       Befehl von Claude Code prüfen, der die Hooks umgehen würde
  pruefen.py aktivieren   Git auf diese Hooks einstellen

Welche Dateien verboten sind, steht in .gitignore. Rückgabe 0: nichts gefunden, 1: blockiert,
2: Befehl für Claude Code abgelehnt. Gefundene Werte werden nie ausgegeben.

Zugangsdaten werden an ihrer Form erkannt. Das findet übliche Schlüssel, aber nicht jedes Passwort.
"""
import json
import re
import shlex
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
    ("Zugangsdaten in einer Adresse", r"\b[a-z][a-z0-9+]*://[^\s/:@<>{}$]+:[^\s/:@<>{}$]{6,}@(?!localhost\b|127\.)"),
    ("Anmelde-Token", r"(?i)\bbearer\s+[a-z0-9._~+/=-]{20,}"),
    # Form eines Mistral-Schlüssels: genau 32 Zeichen, groß, klein und Ziffern gemischt
    ("Schlüssel ohne Kennzeichen",
     r"(?<![A-Za-z0-9+/_-])(?=[A-Za-z0-9]*[a-z])(?=[A-Za-z0-9]*[A-Z])(?=(?:[A-Za-z]*[0-9]){2})"
     r"[A-Za-z0-9]{32}(?![A-Za-z0-9+/=_-])"),
    ("eingebettetes Foto", r"(?:/9j/4|iVBORw0KGgo)[A-Za-z0-9+/]{40}"),
]
GEHEIMNISSE = [(name, re.compile(muster)) for name, muster in GEHEIMNISSE]
# Name = Wert, auch mit Typangabe (key: str = "…") und in Anführungszeichen
ZUWEISUNG = re.compile(
    r"(?i)(key|token|secret|password|passwort|kennwort|schl(?:ü|ue)ssel)[\"'\]\\]{0,3}\s*"
    r"(?::\s*[a-z]\w*\??\s*=|[:=])\s*\\?([\"']?)([^\s\"'\\]{12,})"
)
UUID = re.compile(r"(?i)\b[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b")
PLATZHALTER = re.compile(r"(?i)^[<$%{]|\{\{|\$\{|beispiel|example|platzhalter|changeme|xxxx")
METADATEN = (b"Exif\0\0", b"eXIf", b"ns.adobe.com/xap", b"xmpmeta", b"com.adobe.xmp", b"Raw profile type",
             b"Photoshop 3.0")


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
    """Format eines Bilds oder einer Datenbank, unabhängig vom Dateinamen, oder None."""
    if inhalt.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if inhalt.startswith(b"\x89PNG\r\n"):
        return "png"
    if inhalt.startswith(b"RIFF") and inhalt[8:12] == b"WEBP":
        return "webp"
    if inhalt[4:8] == b"ftyp" and inhalt[8:12] in (b"heic", b"heix", b"hevc", b"mif1", b"msf1", b"avif"):
        return "heic"
    if inhalt[:4] in (b"II*\0", b"MM\0*"):
        return "dng"
    if inhalt.startswith(b"SQLite format 3\0"):
        return "sqlite"
    if inhalt.startswith(b"PAR1"):
        return "parquet"
    return None


def hat_metadaten(inhalt):
    webp = inhalt[8:16] == b"WEBPVP8X" and len(inhalt) > 20 and inhalt[20] & 0x0C
    return bool(webp) or any(kennung in inhalt for kennung in METADATEN)


def wie_schluessel(wert):
    """Langer Lauf aus Buchstaben und verstreuten Ziffern, anders als books_v2 oder isbn13."""
    return UUID.search(wert) or any(
        re.search(r"[A-Za-z]", lauf) and len(re.findall(r"\d+", lauf)) > (len(lauf) < 28)
        for lauf in re.findall(r"[A-Za-z0-9]{16,}", wert)
    )


def geheimnis(zeile):
    for name, muster in GEHEIMNISSE:
        if any(not PLATZHALTER.search(t.group()) for t in muster.finditer(zeile)):
            return name
    for wort, anfuehrung, wert in ZUWEISUNG.findall(zeile):
        if PLATZHALTER.search(wert):
            continue
        passwort = (
            anfuehrung and re.match(r"(?i)pass|kenn", wort)
            and re.search(r"\d", wert) and re.search(r"[A-Za-z]", wert)
            and not re.match(r"(?i)test|dummy", wert)
        )
        if passwort or wie_schluessel(wert):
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
        if fund := geheimnis(name.replace("/", " ")):
            befunde.append(f"Dateiname enthält: {fund}")
            continue
        if pfad in verboten:
            befunde.append(f"{name}: laut .gitignore ausgeschlossen")
            continue
        inhalt = git("cat-file", "blob", blob)
        endung = art(inhalt)
        if endung:
            ordner = pfad.rpartition(b"/")[0]
            probe = (ordner + b"/" if ordner else b"") + b"probe." + endung.encode()
            if ausgeschlossen([probe]):
                befunde.append(f"{name}: Foto oder Datenbank unter anderem Namen")
            elif hat_metadaten(inhalt):
                befunde.append(f"{name}: Bild mit Metadaten, etwa Ort oder Gerät; vorher entfernen")
        elif inhalt[:2] in (b"\xff\xfe", b"\xfe\xff"):
            befunde += text_pruefen(inhalt.decode("utf-16", errors="replace"), name)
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


def gegen_alle(eltern, *vergleich):
    """Bei einem Merge zählt nur, was von allen Eltern abweicht. Der Rest ist schon geprüft."""
    return set.intersection(*(geaendert(*vergleich, e) for e in eltern))


def commit():
    eltern = []
    for ref in ("HEAD", "MERGE_HEAD"):
        eltern += git("rev-parse", "-q", "--verify", ref, erlaubt=(0, 1)).decode().split()
    leer = git("hash-object", "-t", "tree", "/dev/null").decode().strip()
    return dateien_pruefen(gegen_alle(eltern or [leer], "diff-index", "--cached"))


def push(remote, zeilen):
    commits, dateien, befunde = [], set(), []
    for zeile in zeilen:
        teile = zeile.split()
        if len(teile) != 4 or not teile[1].strip("0"):
            continue
        if git("cat-file", "-t", teile[1]).strip() == b"tag":
            text = git("cat-file", "tag", teile[1]).decode(errors="replace")
            befunde += text_pruefen(text, "Tag-Text")
        commits += git("rev-list", teile[1], "--not", f"--remotes={remote}").decode().split()
    for sha in dict.fromkeys(commits):
        eltern = git("log", "-1", "--format=%P", sha).decode().split()
        if eltern:
            dateien |= set.intersection(*(geaendert("diff-tree", e, sha) for e in eltern))
        else:
            dateien |= geaendert("diff-tree", "--root", "--no-commit-id", sha)
        text = git("log", "-1", "--format=%B", sha).decode(errors="replace")
        befunde += text_pruefen(text, f"Commit-Text {sha[:9]}")
    return dateien_pruefen(dateien) + befunde


def einzelbefehle(befehl):
    """Zerlegt eine Shell-Zeile in Befehle aus Wörtern. Eingebettete Texte (<<EOF) fallen weg."""
    befehl = befehl.replace("\\\n", " ")
    befehl = re.sub(r"(<<-?\s*(['\"]?)(\w+)\2[^\n]*\n).*?^\s*\3\b", r"\1", befehl, flags=re.S | re.M)
    lexer = shlex.shlex(befehl, posix=True, punctuation_chars=";&|()\n")
    lexer.whitespace, lexer.commenters, lexer.whitespace_split = " \t\r", "", True
    try:
        woerter = list(lexer)
    except ValueError:  # Anführungszeichen gehen nicht auf
        woerter = re.sub(r"([;&|()\n]+)", r" ; ", befehl).split(" ")
    aktuell = []
    for wort in [*woerter, ";"]:
        if wort and not wort.strip(";&|()\n"):
            if aktuell:
                yield aktuell
            aktuell = []
        elif wort and not re.match(r"\d*[<>]", wort):
            aktuell.append(wort)


def commit_ohne_pruefung(args):
    """True bei git commit -n, auch gebündelt wie -anm. Werte von Optionen zählen nicht."""
    rest = iter(args)
    for wort in rest:
        if wort == "--":
            return False
        if wort in ("--message", "--file", "--author", "--date", "--template", "--trailer"):
            next(rest, None)
        elif re.match(r"-[A-Za-z]", wort):
            for i, buchstabe in enumerate(wort[1:], 2):
                if buchstabe == "n":
                    return True
                if buchstabe in "mFCct" and i == len(wort):
                    next(rest, None)
                if buchstabe in "mFCctuS":
                    break
    return False


def umgehung(befehl):
    """Grund, warum Claude diesen Befehl nicht ausführen darf, oder None.

    Schützt vor Versehen. Eine vollständige Sperre kann ein Textfilter nicht sein.
    """
    for woerter in einzelbefehle(befehl):
        namen = [w.rpartition("/")[2] for w in woerter]
        if namen[0] in ("sh", "bash", "dash", "zsh", "eval"):
            for wort in woerter[1:]:
                if "git" in wort and (grund := umgehung(wort)):
                    return grund
        if "git" not in namen:
            continue
        args = woerter[namen.index("git") + 1:]
        while args and args[0].startswith("-"):
            option = args.pop(0)
            if option in ("-c", "-C", "--git-dir", "--work-tree", "--config-env") and args:
                option += args.pop(0)
            if re.match(r"(?i)(-c|--config-env=?)core\.hookspath", option) and option[1] != "C":
                return "core.hooksPath darf nur auf .githooks zeigen"
        if not args:
            continue
        unterbefehl, args = args[0], args[1:]
        if unterbefehl in ("commit", "push", "merge", "am", "rebase", "pull") and any(
            re.fullmatch(r"--no-ver(i(fy?)?)?", w) for w in args
        ):
            return "--no-verify umgeht die Prüfung"
        if unterbefehl == "commit" and commit_ohne_pruefung(args):
            return "git commit -n umgeht die Prüfung"
        klein = [w.lower() for w in args]
        if unterbefehl == "config" and "core.hookspath" in klein:
            werte = args[klein.index("core.hookspath") + 1:]
            if {"unset", "--unset", "--unset-all"} & set(klein) or (werte and werte[0] != ".githooks"):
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
