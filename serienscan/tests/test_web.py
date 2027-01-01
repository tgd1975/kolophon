"""Die Seite: nur vom eigenen Rechner, und der ganze Weg von der Kamera bis zum Ereignis."""
import shutil
import subprocess
import time
from pathlib import Path

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

import bilder
import nachgestellt
from nachgestellt import ANDERE, BILD, ISBN, ausgabe, exemplar, kennung
from kolophon_serienscan.betrieb import Kamerabetrieb
from kolophon_serienscan.kamera import KeineKamera
from kolophon_serienscan.server import Server
from kolophon_serienscan.sitzung import Sitzung
from kolophon_serienscan.warteschlange import Warteschlange
from kolophon_serienscan.web import create_app
from kunstkamera import Kunstkamera

SEITE = Path(__file__).resolve().parents[1] / "src" / "kolophon_serienscan" / "seite"
ADRESSE = "http://127.0.0.1:8765"
ZUFALL = "zufall-nur-fuer-den-test"
LEER = bilder.kamerabild()


class Aufbau:
    def __init__(self, ordner, konfig, kamera=None):
        a = ausgabe(1, ISBN, "<img src=x onerror=alert(1)>")
        self.fern = nachgestellt.Server(
            [exemplar(1, ausgabe=a, titel="<b>Böse</b>"), exemplar(2, position=2)], [a])
        self.schlange = Warteschlange(ordner)
        self.schlange.merke("schaerfe", 60)  # schon eingestellt
        self.sitzung = Sitzung(
            Server("http://127.0.0.1:8000", nachgestellt.SCHLUESSEL, self.fern.sende), self.schlange)
        self.sitzung.verbinde()
        self.kamera = kamera or Kunstkamera([LEER])
        self.betrieb = Kamerabetrieb(
            konfig, lambda: self.kamera, self.schlange, self.sitzung.lies, ocr=lambda bild: [])
        self.app = create_app(self.sitzung, self.betrieb, konfig, port=8765, zufall=ZUFALL)

    def seite(self, angemeldet=True):
        seite = TestClient(self.app, base_url=ADRESSE, follow_redirects=False)
        if angemeldet:
            seite.get(f"/start?zufall={ZUFALL}")
        seite.headers["Origin"] = ADRESSE
        return seite


@pytest.fixture
def aufbau(tmp_path, konfig):
    aufbau = Aufbau(tmp_path / "daten", konfig)
    yield aufbau
    aufbau.betrieb.aus()


def warte(bedingung, sekunden=8.0):
    ende = time.monotonic() + sekunden
    while time.monotonic() < ende:
        if ergebnis := bedingung():
            return ergebnis
        time.sleep(0.02)
    raise AssertionError("nicht eingetreten")


def test_ohne_den_zufallswert_dieses_starts_gibt_es_nichts(aufbau):
    seite = aufbau.seite(angemeldet=False)
    for pfad in ("/", "/seite.js", "/api/stand", f"/bild/{BILD}", "/kamera", "/start?zufall=falsch"):
        assert seite.get(pfad).status_code == 403, pfad
    assert seite.post("/api/fertig").status_code == 403
    antwort = seite.get(f"/start?zufall={ZUFALL}")
    assert (antwort.status_code, antwort.headers["location"]) == (303, "/")
    keks = antwort.headers["set-cookie"].lower()
    assert "httponly" in keks and "samesite=strict" in keks
    assert seite.get("/").status_code == 200


@pytest.mark.parametrize("kopf", [
    {"Host": "boese.invalid"}, {"Host": "127.0.0.1:9999"}, {"Origin": "https://boese.invalid"},
    {"Origin": "http://127.0.0.1:9999"}, {"Origin": "null"}])
def test_fremde_seiten_und_namen_werden_abgewiesen(aufbau, kopf):
    seite = aufbau.seite()
    assert seite.get("/api/stand", headers=kopf).status_code == 403
    assert seite.post("/api/fertig", headers=kopf).status_code == 403


def test_eine_aenderung_ohne_herkunft_wird_abgewiesen(aufbau):
    seite = aufbau.seite()
    del seite.headers["Origin"]
    assert seite.post("/api/start", json={"kasten": "K01", "raum": None}).status_code == 403
    assert seite.get("/api/stand").status_code == 200


def test_kopfzeilen(aufbau):
    k = aufbau.seite().get("/").headers
    assert "default-src 'none'" in k["content-security-policy"]
    assert "frame-ancestors 'none'" in k["content-security-policy"]
    assert (k["x-content-type-options"], k["referrer-policy"], k["cache-control"]) == (
        "nosniff", "no-referrer", "no-store")


def test_vom_strichcode_vor_der_kamera_bis_zum_ereignis(aufbau, tmp_path):
    seite = aufbau.seite()
    stand = seite.get("/api/stand").json()
    assert stand["phase"] == "wahl" and stand["kaesten"][0]["kasten"] == "K01"
    assert not aufbau.betrieb.laeuft

    assert not stand["kamera"]["laeuft"]
    assert seite.post("/api/start", json={"kasten": "K01", "raum": None}).status_code == 200
    assert seite.get("/api/stand").json()["kamera"]["laeuft"]
    assert seite.get("/favicon.ico").status_code == 204
    aufbau.kamera.zeige(bilder.mittig(bilder.strichcode(ISBN)))
    meldung = warte(lambda: seite.get("/api/stand").json()["meldungen"])[-1]
    assert (meldung["ton"], meldung["isbn"], meldung["bild"]) == ("ok", ISBN, BILD)
    aufbau.kamera.zeige(LEER)
    time.sleep(1.0)
    aufbau.kamera.zeige(bilder.mittig(bilder.strichcode(ANDERE)))
    warte(lambda: seite.get("/api/stand").json()["zweifel"])

    assert seite.post("/api/fertig").status_code == 200
    assert not aufbau.betrieb.laeuft and aufbau.kamera.zu  # die Kamera ist wieder frei
    stand = seite.get("/api/stand").json()
    assert [b["exemplar"] for b in stand["ohne_scan"]] == [kennung(2)]
    antwort = seite.post("/api/klaeren", json={
        "kennung": stand["zweifel"][0]["kennung"], "wahl": "exemplar", "exemplar": kennung(2)})
    assert antwort.status_code == 200
    aufbau.sitzung.sende()
    assert sorted(e["daten"]["isbn"] for e in aufbau.fern.ereignisse.values()) == [ISBN, ANDERE]

    # Gespeichert sind nur Angaben, nie ein Bild
    dateien = [p for p in (tmp_path / "daten").rglob("*") if p.is_file()]
    assert dateien and {p.suffix for p in dateien} <= {".json", ""}
    assert all(p.stat().st_size < 10_000 for p in dateien)


def test_falsche_wahl_ist_ein_fehler_mit_meldung(aufbau):
    seite = aufbau.seite()
    antwort = seite.post("/api/start", json={"kasten": "K99", "raum": None})
    assert (antwort.status_code, antwort.json()["meldung"]) == (409, "Diesen Kasten gibt es nicht.")
    assert not aufbau.betrieb.laeuft


def test_ohne_kamera_steht_die_ursache_da(tmp_path, konfig):
    aufbau = Aufbau(tmp_path, konfig)

    def keine():
        raise KeineKamera("Keine angesteckte Webcam gefunden, nur die eingebaute.")

    aufbau.betrieb = Kamerabetrieb(konfig, keine, aufbau.schlange, aufbau.sitzung.lies, ocr=lambda b: [])
    app = create_app(aufbau.sitzung, aufbau.betrieb, konfig, port=8765, zufall=ZUFALL)
    seite = TestClient(app, base_url=ADRESSE)
    seite.get(f"/start?zufall={ZUFALL}")
    seite.post("/api/start", json={"kasten": "K01", "raum": None}, headers={"Origin": ADRESSE})
    assert "Webcam" in seite.get("/api/stand").json()["kamera"]["fehler"]


def test_das_kamerabild_kommt_verkleinert_und_wird_nicht_gespiegelt(aufbau):
    halb = bilder.kamerabild((bilder.strichcode(), 0, 0))
    aufbau.kamera.zeige(halb)
    aufbau.betrieb.an()
    jpeg = warte(aufbau.betrieb.jpeg)
    bild = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)
    assert bild.shape == (720, 1280, 3)
    assert bild[5:200, 5:300].mean() > bild[5:200, -300:].mean()  # der Strichcode steht noch links
    strom = aufbau.betrieb.strom()
    assert next(strom).startswith(b"--bild\r\nContent-Type: image/jpeg")
    aufbau.betrieb.aus()
    assert list(strom) == []


def test_spiegeln_wird_gemerkt_und_die_fenster_stehen_dabei(aufbau):
    seite = aufbau.seite()
    stand = seite.get("/api/stand").json()
    assert stand["spiegeln"] == 0
    assert stand["fenster"] == {"kern": [720 / 1920, 400 / 1080], "rahmen": [1440 / 1920, 810 / 1080]}
    seite.post("/api/spiegeln")
    assert seite.get("/api/stand").json()["spiegeln"] == 1
    assert aufbau.schlange.gemerkt("spiegeln") == 1


def test_rueckenbilder_kommen_ueber_das_programm(aufbau):
    seite = aufbau.seite()
    antwort = seite.get(f"/bild/{BILD}")
    assert (antwort.status_code, antwort.headers["content-type"]) == (200, "image/jpeg")
    for falsch in ("cd" * 32, "..%2Finfo", "x" * 64):
        assert seite.get(f"/bild/{falsch}").status_code == 404
    assert nachgestellt.SCHLUESSEL not in seite.get("/api/stand").text


def test_texte_werden_nie_als_html_eingesetzt():
    skript = (SEITE / "seite.js").read_text(encoding="utf-8")
    for verboten in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval("):
        assert verboten not in skript
    html = (SEITE / "index.html").read_text(encoding="utf-8")
    assert "<script>" not in html and "onclick" not in html
    assert "prefers-color-scheme: dark" in (SEITE / "seite.css").read_text(encoding="utf-8")


@pytest.mark.skipif(not shutil.which("node"), reason="node fehlt")
def test_das_skript_ist_gueltiges_javascript():
    subprocess.run(["node", "--check", str(SEITE / "seite.js")], check=True)


def test_kekse_anderer_programme_am_rechner_stoeren_nicht(aufbau):
    """Kekse gelten je Rechner, nicht je Port: Auch krumme fremde kommen mit."""
    wert = aufbau.seite().cookies["serienscan_8765"]
    seite = aufbau.seite(angemeldet=False)
    kopf = {"Cookie": f'fremd={{"a": 1}}; kaputt[0]=x y; serienscan_8765={wert}'}
    assert seite.get("/api/stand", headers=kopf).status_code == 200


def test_der_startwert_gilt_nur_einmal(aufbau):
    """Er steht in der Befehlszeile des Browsers: Wer ihn dort liest, kommt damit nicht hinein."""
    erster = aufbau.seite()
    wert = erster.cookies["serienscan_8765"]
    assert wert != ZUFALL and len(wert) >= 32
    assert erster.get(f"/start?zufall={ZUFALL}").status_code == 303  # neu laden im selben Browser
    assert erster.get("/api/stand").status_code == 200

    zweiter = aufbau.seite(angemeldet=False)
    assert zweiter.get(f"/start?zufall={ZUFALL}").status_code == 403
    alt = zweiter.get("/api/stand", headers={"Cookie": f"serienscan_8765={ZUFALL}"})
    assert alt.status_code == 403  # der Startwert ist kein Keks


@pytest.mark.parametrize("herkunft,status", [
    ("same-origin", 200), ("none", 200), ("cross-site", 403), ("same-site", 403)])
def test_abrufe_anderer_seiten_werden_abgewiesen(aufbau, herkunft, status):
    """Auch ohne `Origin`, etwa als Bild eingebunden: Der Browser nennt die Beziehung selbst."""
    seite = aufbau.seite()
    del seite.headers["Origin"]
    antwort = seite.get("/api/stand", headers={"Sec-Fetch-Site": herkunft})
    assert antwort.status_code == status
    assert antwort.headers["cross-origin-resource-policy"] == "same-origin"


def test_nicht_mehr_merken_ueber_die_seite(aufbau):
    seite = aufbau.seite()
    seite.post("/api/start", json={"kasten": "K01", "raum": None})
    aufbau.sitzung.lies(ANDERE)
    aufbau.betrieb.aus()
    stand = seite.get("/api/stand").json()
    seite.post("/api/klaeren", json={"kennung": stand["zweifel"][0]["kennung"], "wahl": "neu"})
    aufbau.sitzung.sende()
    aufbau.fern.stand = "2027-01-01T11:00:00Z"
    aufbau.sitzung.verbinde()
    seite.post("/api/fertig")
    (wartet,) = seite.get("/api/stand").json()["wartet_am_server"]
    assert seite.post("/api/vergessen", json={"kennung": "falsch"}).status_code == 409
    assert seite.post("/api/vergessen", json={"kennung": wartet["kennung"]}).status_code == 200
    assert seite.get("/api/stand").json()["wartet_am_server"] == []


def test_stirbt_die_kamera_sagt_die_seite_was_zu_tun_ist(aufbau):
    seite = aufbau.seite()
    seite.post("/api/start", json={"kasten": "K01", "raum": None})
    aufbau.kamera.release()
    fehler = warte(lambda: seite.get("/api/stand").json()["kamera"]["fehler"])
    assert "„Fertig“ antippen, dann „Weiter scannen“" in fehler
