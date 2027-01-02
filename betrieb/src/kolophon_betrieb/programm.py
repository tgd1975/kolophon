"""Die eigene Programmkopie: ein fester Commit von origin/main mit fertigen Python-Umgebungen.

Die Kopie ist ein kleines eigenes Git-Verzeichnis ohne Verlauf: Ein Zweigwechsel im Arbeitsordner erreicht sie
nicht, und die Sicherung kann trotzdem den Commit nennen.
"""
import contextlib
import os
import shutil
import subprocess

from .fehler import Abgelehnt

# Baustein und was `uv sync` zusätzlich braucht. Die Reihenfolge ist ohne Bedeutung
BAUSTEINE = (("lokal", ()), ("server", ("--extra", "spark")), ("pipeline", ()), ("sicherung", ()), ("betrieb", ()))
_FERTIG = ".fertig"


def _git(ordner, *argumente):
    env = {k: v for k, v in os.environ.items() if k not in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE")}
    env["GIT_TERMINAL_PROMPT"] = "0"  # ohne Anmeldung scheitern statt zu fragen
    lauf = subprocess.run(["git", "-C", str(ordner), *argumente], capture_output=True, text=True, env=env)
    if lauf.returncode != 0:
        raise Abgelehnt(f"git {argumente[0]} in {ordner}: {lauf.stderr.strip()}")
    return lauf.stdout.strip()


def uv_aufruf(argumente):
    """`uv` nur hier, beim Einrichten: Die Dienste starten die Programme direkt aus den .venv-Ordnern."""
    uv = shutil.which("uv")
    if not uv:
        return 127, "uv fehlt."
    env = {k: v for k, v in os.environ.items() if k not in ("VIRTUAL_ENV", "UV_PROJECT_ENVIRONMENT")}
    # Über Rohre: uv als Snap schreibt nicht in jede Datei
    lauf = subprocess.run([uv, *argumente[1:]], capture_output=True, text=True, env=env)
    return lauf.returncode, (lauf.stdout + lauf.stderr).strip()


def neuester(repo):
    """Der Commit, auf dem main am Ursprung steht. Der Arbeitsordner bleibt, wie er ist."""
    # Genau dieser Verweis: FETCH_HEAD gehört allen im selben Ordner, und `main` kann auch ein Tag sein
    verweis = "refs/remotes/origin/main"
    try:
        _git(repo, "fetch", "--quiet", "--no-tags", "origin", f"+refs/heads/main:{verweis}")
    except Abgelehnt as fehler:
        raise Abgelehnt(f"main ließ sich nicht von origin holen (ohne Netz?).\n{fehler}") from None
    return _git(repo, "rev-parse", "--verify", verweis + "^{commit}")


def loesche_stand(ordner, melde=lambda text: None):
    """Löscht eine Programmkopie, aber nie ein data/ darin: Dort kann Bestand liegen, etwa nach einem Aufruf der
    Kopie ohne --wurzel."""
    if ordner.is_symlink():
        ordner.unlink()  # nie in das Ziel hinein: Dort läge Fremdes
        return
    if not ordner.is_dir():
        return
    (ordner / _FERTIG).unlink(missing_ok=True)  # zuerst: Eine halb gelöschte Kopie gilt nie als fertig
    daten = ordner / "data"
    if not daten.exists() and not daten.is_symlink():
        shutil.rmtree(ordner)
        return
    for eintrag in ordner.iterdir():
        if eintrag == daten:
            continue
        if eintrag.is_dir() and not eintrag.is_symlink():
            shutil.rmtree(eintrag)
        else:
            eintrag.unlink()
    melde(f"In der Programmkopie liegen Daten, sie bleiben: {daten}")


def baue(inst, commit, uv=uv_aufruf, melde=lambda text: None):
    ordner = inst.programm(commit)
    if (ordner / _FERTIG).exists():
        return ordner
    melde(f"Baue die Programmkopie {commit[:7]} (einige Minuten beim ersten Mal) ...")
    loesche_stand(ordner, melde)  # ein abgebrochener Versuch
    ordner.mkdir(parents=True, exist_ok=True)
    try:
        _git(ordner, "init", "--quiet")
        _git(ordner, "fetch", "--quiet", "--depth", "1", str(inst.repo), commit)
        _git(ordner, "checkout", "--quiet", "--detach", commit)
        if not (ordner / "betrieb").is_dir():
            raise Abgelehnt(f"Der Stand {commit[:7]} enthält noch kein betrieb/. Erst mit einem Stand von main, "
                            "der den Dauerbetrieb kennt.")
        for baustein, zusatz in BAUSTEINE:
            melde(f"  {baustein} ...")
            rc, ausgabe = uv(["uv", "sync", "--project", str(ordner / baustein), "--frozen", "--no-dev", *zusatz])
            if rc != 0:
                raise Abgelehnt(f"uv sync für {baustein} ist gescheitert:\n{ausgabe[-2000:]}")
        (ordner / _FERTIG).touch()
    except BaseException:
        with contextlib.suppress(OSError):
            loesche_stand(ordner, melde)
        raise
    return ordner


def beschreibung(inst, commit):
    try:
        return _git(inst.programm(commit), "log", "-1", "--format=%h vom %cd: %s", "--date=format:%d.%m.%Y", commit)
    except (Abgelehnt, OSError):
        return f"{commit[:7]} (Programmkopie fehlt)"


def raeume_auf(inst, melde=lambda text: None):
    """Behält den laufenden und den vorigen Stand. Nur Ordner unter staende/."""
    if not inst.staende.is_dir():
        return
    for ordner in inst.staende.iterdir():
        if ordner.name not in (inst.aktuell, inst.voriger):
            loesche_stand(ordner, melde)
