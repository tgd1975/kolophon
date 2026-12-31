"""Start, Stopp und Zustand der Dienste einer Umgebung."""
import contextlib
import fcntl
import shlex
import shutil
import socket
import time
from dataclasses import dataclass

from . import artefakte, docker, postgres, prozess, spark, unity_catalog, versionen
from . import voraussetzungen as v


class StartFehler(Exception):
    pass


@dataclass(frozen=True)
class Zustand:
    name: str
    laeuft: bool
    port: int
    hinweis: str = ""


@contextlib.contextmanager
def _sperre(e):
    e.laufzeit.mkdir(parents=True, exist_ok=True)
    with (e.laufzeit / "sperre").open("w") as datei:
        fcntl.flock(datei, fcntl.LOCK_EX)
        yield


def _port_offen(port):
    with socket.socket() as s:
        s.settimeout(1)
        return s.connect_ex(("127.0.0.1", port)) == 0


def _einstellung(e, name):
    return f"KOLOPHON_{e.umgebung.upper()}_{name}"


def _pruefe(e, eigene, spark_laeuft):
    """Sammelt alles, was fehlt, damit nicht jeder Mangel erst beim nächsten Versuch auffällt."""
    java = v.finde_java()
    meldungen = [v.pruefe_docker(shutil.which("docker"))]
    if not spark_laeuft:
        meldungen += [
            v.pruefe_java(java), v.pruefe_platz(e.cache), v.pruefe_platz(e.wurzel), v.pruefe_speicher(),
            v.pruefe_port(e.spark_port, _einstellung(e, "SPARK_PORT")),
        ]
    if not meldungen[0]:
        for dienst, name in ((eigene["unitycatalog"], "UC_PORT"), (eigene["postgres"], "PG_PORT")):
            try:
                laeuft = docker.laeuft_passend(dienst)
            except docker.FremderContainer as fehler:
                meldungen.append(str(fehler))
                continue
            if not laeuft and not docker.vorhanden(dienst.name):
                meldungen.append(v.pruefe_port(dienst.port, _einstellung(e, name)))
    if meldungen := [m for m in meldungen if m]:
        raise StartFehler("Start nicht möglich:\n" + "\n".join(f"- {m}" for m in meldungen))
    return java


def _warte(name, fertig, abgestuerzt, protokoll, frist):
    ende = time.monotonic() + frist
    while not fertig():
        if abgestuerzt() or time.monotonic() > ende:
            grund = "hat sich beendet" if abgestuerzt() else f"antwortet nach {frist} s nicht"
            raise StartFehler(f"{name} {grund}. 'kolophon-lokal stop' räumt auf. Letzte Zeilen:\n{protokoll()}")
        time.sleep(0.5)


def _starte_container(e, dienst, bereit, frist):
    if not docker.laeuft_passend(dienst):
        docker.entferne(dienst.name, e.wurzel)  # ein eigener, angehaltener oder veralteter Rest
        docker.starte(dienst)
    _warte(dienst.name, lambda: bereit(e), lambda: not docker.laeuft(dienst.name),
           lambda: docker.protokoll(dienst.name), frist)


def start(e, melde=lambda text: None):
    """Startet, was fehlt, und kehrt erst zurück, wenn alles antwortet. Ein zweiter Aufruf ändert nichts."""
    with _sperre(e):
        uc_jars = artefakte.ordner(e.cache, "uc")
        eigene = {"unitycatalog": unity_catalog.beschreibung(e, uc_jars), "postgres": postgres.beschreibung(e)}
        spark_pid = prozess.laufend(e.spark_pidfile)
        java = _pruefe(e, eigene, spark_pid is not None)

        if artefakte.fehlen("uc", e.cache) or artefakte.fehlen("spark", e.cache):
            melde("Lade Java-Pakete (einmalig, rund 200 MB) ...")
        artefakte.beschaffe(artefakte.liste("uc"), uc_jars)
        spark_jars = artefakte.beschaffe(artefakte.liste("spark"), artefakte.ordner(e.cache, "spark"))
        for image in (versionen.UNITY_CATALOG_IMAGE, versionen.POSTGRES_IMAGE):
            docker.stelle_image_bereit(image, e.cache / "docker-ohne-anmeldung")

        e.bilder.mkdir(parents=True, exist_ok=True)
        unity_catalog.bereite_vor(e)
        postgres.bereite_vor(e)
        docker.stelle_netz_bereit(e.netz, e.umgebung)

        melde("Unity Catalog ...")
        _starte_container(e, eigene["unitycatalog"], unity_catalog.antwortet, 90)
        unity_catalog.lege_katalog_an(e)
        melde("PostgreSQL ...")
        _starte_container(e, eigene["postgres"], postgres.antwortet, 90)

        melde("Spark Connect ...")
        if spark_pid is None:
            server = spark.starte(e, spark_jars, java)
            try:
                _warte("Spark", lambda: _port_offen(e.spark_port), lambda: server.poll() is not None,
                       lambda: spark.protokoll(e), 120)
                spark.abfrage(e)
            except BaseException:
                prozess.beende(e.spark_pidfile)
                raise
        else:
            _warte("Spark", lambda: _port_offen(e.spark_port), lambda: prozess.laufend(e.spark_pidfile) is None,
                   lambda: spark.protokoll(e), 120)
            spark.abfrage(e)

        zeilen = (f"export {name}={shlex.quote(wert)}\n" for name, wert in e.verbindung().items())
        (e.laufzeit / "verbindung.env").write_text("".join(zeilen))


def stop(e):
    """Beendet nur, was aus diesem Datenordner gestartet wurde. Daten bleiben."""
    if not e.laufzeit.exists():
        return []
    beendet = []
    with _sperre(e):
        if prozess.beende(e.spark_pidfile):
            beendet.append("spark")
        for name in ("postgres", "unitycatalog"):
            try:
                if docker.entferne(e.container(name), e.wurzel):
                    beendet.append(name)
            except docker.FremderContainer:
                continue
        docker.entferne_netz(e.netz)
        (e.laufzeit / "verbindung.env").unlink(missing_ok=True)
    return beendet


def status(e):
    zustaende = []
    for name, port, antwortet in (
        ("unitycatalog", e.uc_port, unity_catalog.antwortet),
        ("postgres", e.pg_port, postgres.antwortet),
    ):
        info = docker.untersuche(e.container(name))
        hinweis, laeuft = "", False
        if info:
            try:
                docker.pruefe_eigentum(e.container(name), info, e.wurzel)
                laeuft = info["State"]["Running"] and antwortet(e)
                if not laeuft:
                    hinweis = "antwortet nicht" if info["State"]["Running"] else "Container angehalten"
            except docker.FremderContainer as fehler:
                hinweis = str(fehler)
        zustaende.append(Zustand(name, laeuft, port, hinweis))
    pid = prozess.laufend(e.spark_pidfile)
    offen = pid is not None and _port_offen(e.spark_port)
    zustaende.append(Zustand("spark", offen, e.spark_port, "" if offen or pid is None else "antwortet nicht"))
    return zustaende
