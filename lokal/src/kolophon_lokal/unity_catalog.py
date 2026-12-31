"""Unity Catalog als Container. Der Server kennt hier keine Anmeldung und lauscht im Container auf allem,
deshalb nur im eigenen Netz und am Rechner nur an 127.0.0.1."""
import json
import urllib.error
import urllib.request

from . import artefakte, docker, versionen

HIBERNATE = """hibernate.connection.driver_class=org.h2.Driver
hibernate.connection.url=jdbc:h2:file:./etc/db/h2db;DB_CLOSE_DELAY=-1
hibernate.hbm2ddl.auto=update
"""


def bereite_vor(e):
    conf = e.uc_ordner / "etc" / "conf"
    for ordner in (conf, e.uc_ordner / "etc" / "db", e.tabellen):
        ordner.mkdir(parents=True, exist_ok=True)
    e.uc_ordner.chmod(0o700)  # der Server legt hier eigene Schlüssel ab
    (conf / "server.properties").write_text(
        "server.env=dev\nserver.authorization=disable\nserver.managed-table.enabled=true\n"
        f"storage-root.tables={e.tabellen.as_uri()}\n"
    )
    (conf / "hibernate.properties").write_text(HIBERNATE)


def beschreibung(e, jars):
    klassenpfad = ":".join(f"/jars/{a.name}" for a in artefakte.liste("uc"))
    return docker.Dienst(
        name=e.container("unitycatalog"), image=versionen.UNITY_CATALOG_IMAGE, netz=e.netz, wurzel=e.wurzel,
        umgebung=e.umgebung, port=e.uc_port, port_im_container=e.uc_port,
        einbindungen=(f"{jars}:/jars:ro", f"{e.uc_ordner}:{e.uc_ordner}", f"{e.tabellen}:{e.tabellen}"),
        variablen=(f"HOME={e.uc_ordner}", "TZ=UTC"),
        optionen=("--workdir", str(e.uc_ordner)),
        argumente=("java", "-Xmx512m", "-Duser.timezone=UTC", "-cp", klassenpfad,
                   "io.unitycatalog.server.UnityCatalogServer", "--port", str(e.uc_port)),
    )


def _anfrage(e, pfad, daten=None):
    anfrage = urllib.request.Request(
        f"{e.uc_url}/api/2.1/unity-catalog/{pfad}",
        data=None if daten is None else json.dumps(daten).encode(),
        headers={"Content-Type": "application/json"},
    )
    # Ohne Proxy: Die Anfrage darf den Rechner nicht verlassen.
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(anfrage, timeout=10) as antwort:
        return json.load(antwort)


def antwortet(e):
    try:
        _anfrage(e, "catalogs")
    except (OSError, ValueError):
        return False
    return True


def lege_katalog_an(e):
    try:
        _anfrage(e, f"catalogs/{e.katalog}")
    except urllib.error.HTTPError as fehler:
        if fehler.code != 404:
            raise
        _anfrage(e, "catalogs", {"name": e.katalog, "storage_root": e.tabellen.as_uri()})
