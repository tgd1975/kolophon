import dataclasses

import pytest
from conftest import git

from kolophon_betrieb import programm
from kolophon_betrieb.fehler import Abgelehnt


def test_fester_commit_von_origin_main(inst, quelle, uv):
    git(quelle.haupt, "switch", "-q", "-c", "anderer-zweig")
    (quelle.haupt / "marke.txt").write_text("im Arbeitsordner geändert\n")
    neu = quelle.neu("zweiter Stand", {"marke.txt": "zwei\n"})

    assert programm.neuester(inst.repo) == neu
    ordner = programm.baue(inst, neu, uv)
    assert (ordner / "marke.txt").read_text() == "zwei\n"
    assert git(ordner, "rev-parse", "HEAD") == neu  # die Sicherung nennt ihn
    git(quelle.haupt, "switch", "-q", "-f", "main")
    assert (ordner / "marke.txt").read_text() == "zwei\n"


def test_je_baustein_eine_fertige_umgebung(inst, quelle, uv):
    ordner = programm.baue(inst, quelle.commit, uv)
    for baustein in ("lokal", "server", "pipeline", "sicherung", "betrieb"):
        aufruf = next(a for a in uv.aufrufe if str(ordner / baustein) in a)
        assert aufruf[1] == "sync" and "--frozen" in aufruf and "--no-dev" in aufruf
    server = next(a for a in uv.aufrufe if str(ordner / "server") in a)
    assert server[server.index("--extra") + 1] == "spark"


def test_zweiter_aufruf_baut_nichts(inst, quelle, uv):
    programm.baue(inst, quelle.commit, uv)
    anzahl = len(uv.aufrufe)
    programm.baue(inst, quelle.commit, uv)
    assert len(uv.aufrufe) == anzahl


def test_halb_gebaut_wird_neu_gebaut(inst, quelle, uv):
    uv.scheitert = True
    with pytest.raises(Abgelehnt, match="kein Netz"):
        programm.baue(inst, quelle.commit, uv)
    uv.scheitert = False
    uv.aufrufe.clear()
    programm.baue(inst, quelle.commit, uv)
    assert len(uv.aufrufe) == 5


def test_stand_ohne_betrieb_wird_abgelehnt(inst, quelle, uv):
    git(quelle.ursprung, "rm", "-q", "-r", "betrieb")
    alt = quelle.neu("ohne Betrieb", {"marke.txt": "ohne\n"})
    programm.neuester(inst.repo)
    with pytest.raises(Abgelehnt, match="betrieb/"):
        programm.baue(inst, alt, uv)


def test_ursprung_nicht_erreichbar(inst, quelle):
    git(quelle.haupt, "remote", "set-url", "origin", str(quelle.haupt / "fehlt"))
    with pytest.raises(Abgelehnt, match="origin"):
        programm.neuester(inst.repo)


def test_aufraeumen_behaelt_aktuell_und_voriger(inst, quelle, uv):
    staende = [quelle.commit]
    for n in ("b", "c"):
        staende.append(quelle.neu(n, {"marke.txt": n}))
    programm.neuester(inst.repo)
    for s in staende:
        programm.baue(inst, s, uv)
    programm.raeume_auf(dataclasses.replace(inst, aktuell=staende[2], voriger=staende[1]))
    assert sorted(p.name for p in inst.staende.iterdir()) == sorted(staende[1:])


def test_beschreibung_eines_stands(inst, quelle, uv):
    programm.baue(inst, quelle.commit, uv)
    text = programm.beschreibung(inst, quelle.commit)
    assert text.startswith(quelle.commit[:7]) and "erster Stand" in text


def test_weder_ein_tag_main_noch_ein_zweiter_chat_lenken_den_stand_um(inst, quelle, monkeypatch):
    git(quelle.ursprung, "tag", "main", quelle.commit)  # neben dem Zweig mehrdeutig
    neu = quelle.neu("zweiter Stand", {"marke.txt": "zwei\n"})
    git(quelle.ursprung, "branch", "anderer", quelle.commit)
    echt = programm._git

    def dazwischen(ordner, *argumente):
        aus = echt(ordner, *argumente)
        if argumente[0] == "fetch":  # ein anderer Chat im selben Ordner: FETCH_HEAD zeigt woandershin
            git(quelle.haupt, "fetch", "-q", "origin", "anderer")
        return aus

    monkeypatch.setattr(programm, "_git", dazwischen)
    assert programm.neuester(inst.repo) == neu


def test_hart_abgebrochener_bau_gilt_nicht_als_fertig(inst, quelle, uv):
    """Etwa SIGKILL oder Stromausfall: Es wird nichts aufgeräumt."""
    ordner = inst.programm(quelle.commit)
    (ordner / "server" / ".venv").mkdir(parents=True)
    (ordner / "rest").write_text("halb")
    programm.baue(inst, quelle.commit, uv)
    assert not (ordner / "rest").exists() and (ordner / "marke.txt").exists() and len(uv.aufrufe) == 5


def test_fertig_erst_nach_dem_letzten_schritt(inst, quelle, uv):
    """Sonst gälte ein hart abgebrochener Bau als fertig."""
    marke = inst.programm(quelle.commit) / ".fertig"

    def waehrend(befehl):
        assert not marke.exists()
        return uv(befehl)

    programm.baue(inst, quelle.commit, waehrend)
    assert marke.exists()


def test_daten_in_einer_kopie_werden_nie_geloescht(inst, quelle, uv):
    datei = inst.programm(quelle.commit) / "data" / "bestand"
    datei.parent.mkdir(parents=True)
    datei.write_text("bleibt")
    programm.baue(inst, quelle.commit, uv)  # baut den halben Rest neu
    assert datei.read_text() == "bleibt"
    gemeldet = []
    programm.raeume_auf(inst, gemeldet.append)  # weder aktuell noch voriger
    assert datei.read_text() == "bleibt" and str(datei.parent) in gemeldet[0]
    assert not (inst.programm(quelle.commit) / "marke.txt").exists()


@pytest.mark.parametrize("mit_daten", [True, False])
def test_ein_verweis_unter_den_staenden_wird_nie_verfolgt(inst, tmp_path, mit_daten):
    fremd = tmp_path / "fremd"
    (fremd / ("data" if mit_daten else "src")).mkdir(parents=True)
    (fremd / "arbeit.txt").write_text("bleibt")
    inst.staende.mkdir(parents=True)
    (inst.staende / "verweis").symlink_to(fremd)
    programm.raeume_auf(inst)
    assert (fremd / "arbeit.txt").read_text() == "bleibt"
    assert not (inst.staende / "verweis").is_symlink()


def test_halb_geloeschte_kopie_gilt_nicht_als_fertig(inst, quelle, uv, monkeypatch):
    ordner = programm.baue(inst, quelle.commit, uv)

    def abbruch(*_):
        raise KeyboardInterrupt

    with monkeypatch.context() as m:
        m.setattr(programm.shutil, "rmtree", abbruch)
        with pytest.raises(KeyboardInterrupt):
            programm.loesche_stand(ordner)
    (ordner / "marke.txt").unlink()
    assert (programm.baue(inst, quelle.commit, uv) / "marke.txt").exists()
