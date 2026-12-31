"""PostgreSQL als Container, mit einem beim ersten Start zufällig erzeugten Passwort."""
import os
import secrets

from . import docker, versionen


class PostgresFehler(Exception):
    pass


def _schreibe_geheim(datei, inhalt):
    with os.fdopen(os.open(datei, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
        os.fchmod(f.fileno(), 0o600)
        f.write(inhalt)


def bereite_vor(e):
    e.konfig.mkdir(parents=True, exist_ok=True, mode=0o700)
    if not e.pg_passwortdatei.exists():
        if (e.pg_ordner / "PG_VERSION").exists():
            raise PostgresFehler(
                f"In {e.pg_ordner} liegt eine Datenbank, aber das Passwort dazu fehlt: {e.pg_passwortdatei}. "
                "Die Datei aus der Sicherung zurücklegen."
            )
        _schreibe_geheim(e.pg_passwortdatei, secrets.token_urlsafe(32))
    passwort = e.pg_passwortdatei.read_text()
    _schreibe_geheim(e.pgpassdatei, f"127.0.0.1:{e.pg_port}:{e.pg_datenbank}:{e.pg_benutzer}:{passwort}\n")
    e.pg_ordner.mkdir(parents=True, exist_ok=True, mode=0o700)


def beschreibung(e):
    return docker.Dienst(
        name=e.container("postgres"), image=versionen.POSTGRES_IMAGE, netz=e.netz, wurzel=e.wurzel,
        umgebung=e.umgebung, port=e.pg_port, port_im_container=5432,
        einbindungen=(
            f"{e.pg_ordner}:/var/lib/postgresql/data",
            f"{e.pg_passwortdatei}:/run/secrets/postgres:ro",
            "/etc/passwd:/etc/passwd:ro",  # initdb sucht den Namen zum Benutzer des Aufrufers
        ),
        variablen=(
            "POSTGRES_PASSWORD_FILE=/run/secrets/postgres", f"POSTGRES_USER={e.pg_benutzer}",
            f"POSTGRES_DB={e.pg_datenbank}", "TZ=UTC", "PGTZ=UTC",
        ),
        argumente=("-c", "timezone=UTC"),
    )


def antwortet(e, rufe=docker.ausfuehren):
    # -h 127.0.0.1: Während der ersten Einrichtung lauscht PostgreSQL nur am Socket und gilt nicht als bereit.
    return rufe(["exec", e.container("postgres"), "pg_isready", "-h", "127.0.0.1", "-U", e.pg_benutzer,
                 "-d", e.pg_datenbank]).returncode == 0
