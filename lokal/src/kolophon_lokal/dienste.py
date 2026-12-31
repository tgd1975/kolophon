"""Start, Stopp und Zustand der Dienste einer Umgebung."""
import contextlib
import fcntl
import shutil
import socket
import time
from dataclasses import dataclass

from . import artefakte, docker, geheim, postgres, prozess, spark, unity_catalog, versionen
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


def _nur_fuer_den_aufrufer(*ordner):
    for o in ordner:
        o.mkdir(parents=True, exist_ok=True)
        o.chmod(0o700)


def _pruefe(e, eigene, spark_laeuft):
    """Sammelt alles, was fehlt, damit nicht jeder Mangel erst beim nächsten Versuch auffällt."""
    java = v.finde_java()
    meldungen = [v.pruefe_docker(shutil.which("docker"))]
    if spark_laeuft:
        # Unser Server hört nur an 127.0.0.1. Wer auf [::1] sitzt, bekäme das Token der Clients.
        meldungen.append(v.pruefe_port(e.spark_port, _einstellung(e, "SPARK_PORT"), adressen=("::1",)))
    else:
        meldungen += [
            v.pruefe_java(java), v.pruefe_platz(e.cache), v.pruefe_platz(e.wurzel), v.pruefe_speicher(),
            v.pruefe_port(e.spark_port, _einstellung(e, "SPARK_PORT")),
        ]
    if not meldungen[0]:
        try:
            docker.pruefe_netz(e.netz, e.wurzel, e.umgebung)
        except docker.FremdesNetz as fehler:
            meldungen.append(str(fehler))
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
        docker.entferne(dienst.name, e.wurzel, e.umgebung)  # ein eigener, angehaltener oder veralteter Rest
        docker.starte(dienst)
    _warte(dienst.name, lambda: bereit(e), lambda: not docker.laeuft(dienst.name),
           lambda: docker.protokoll(dienst.name), frist)


def _bereit_spark(e, server):
    """Wartet, bis eine Abfrage über Spark Connect durchläuft. `server` ist None, wenn Spark schon lief."""
    if server is None:
        beendet = lambda: prozess.laufend(e.spark_pidfile) is None
        rat = "'kolophon-lokal stop' und danach 'start' ausführen."
    else:
        beendet = lambda: server.poll() is not None
        rat = "'kolophon-lokal stop' räumt auf."
    try:
        _warte("Spark", lambda: _port_offen(e.spark_port), beendet, lambda: spark.protokoll(e), 120)
        spark.abfrage(e)
    except BaseException as fehler:
        if server is not None:
            prozess.beende(e.spark_pidfile)
        if isinstance(fehler, StartFehler) or not isinstance(fehler, Exception):
            raise
        raise StartFehler(f"Spark antwortet nicht richtig: {fehler}\n{rat} Protokoll: {e.logs / 'spark.log'}") from fehler


def start(e, melde=lambda text: None):
    """Startet, was fehlt, und kehrt erst zurück, wenn alles antwortet. Ein zweiter Aufruf ändert nichts."""
    if meldungen := [m for m in map(v.pruefe_ausgeschlossen, (e.datenordner, e.konfig, e.cache)) if m]:
        raise StartFehler("Start nicht möglich:\n" + "\n".join(f"- {m}" for m in meldungen))
    with _sperre(e):
        _nur_fuer_den_aufrufer(e.datenordner, e.logs)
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
        docker.stelle_netz_bereit(e.netz, e.wurzel, e.umgebung)

        melde("Unity Catalog ...")
        _starte_container(e, eigene["unitycatalog"], unity_catalog.antwortet, 90)
        unity_catalog.lege_katalog_an(e)
        melde("PostgreSQL ...")
        _starte_container(e, eigene["postgres"], postgres.antwortet, 90)

        melde("Spark Connect ...")
        geheim.stelle_bereit(e.spark_tokendatei)
        _bereit_spark(e, spark.starte(e, spark_jars, java) if spark_pid is None else None)

        (e.laufzeit / "verbindung.env").write_text(e.env_zeilen())


def stop(e):
    """Beendet nur, was aus diesem Datenordner gestartet wurde. Daten bleiben."""
    if not e.laufzeit.exists():
        return []
    beendet = []
    with _sperre(e):
        if prozess.beende(e.spark_pidfile):
            beendet.append("spark")
        try:
            for name in ("postgres", "unitycatalog"):
                try:
                    if docker.entferne(e.container(name), e.wurzel, e.umgebung):
                        beendet.append(name)
                except docker.FremderContainer:
                    continue
            docker.entferne_netz(e.netz, e.wurzel, e.umgebung)
        except docker.DockerFehler as fehler:
            erledigt = "Spark ist beendet, die Container sind es nicht" if beendet == ["spark"] else "Nicht alles beendet"
            raise docker.DockerFehler(f"{erledigt}: {fehler}") from fehler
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
                docker.pruefe_eigentum(e.container(name), info, e.wurzel, e.umgebung)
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
