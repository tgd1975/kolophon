"""Bricht ein Schreiben ab, holt der nächste Lauf alles nach und endet im selben Stand."""
import json
from collections import Counter

import nachgestellt
import pytest

from hilfen import NUR_MITGESCHRIEBEN, Speicher, Welt


class Abbrechend(Speicher):
    """Der `bei`-te Schreibzugriff scheitert, einmal."""

    def __init__(self, bei: int = 0):
        super().__init__()
        self.bei, self.zaehler, self.abgebrochen = bei, 0, None

    def _zaehle(self, tabelle):
        self.zaehler += 1
        if self.zaehler == self.bei:
            self.abgebrochen = tabelle
            raise RuntimeError("Abbruch")

    def einfuegen(self, schema, tabelle, zeilen):
        self._zaehle(tabelle)
        super().einfuegen(schema, tabelle, zeilen)

    def aendern(self, schema, tabelle, zeilen):
        self._zaehle(tabelle)
        super().aendern(schema, tabelle, zeilen)

    def loeschen(self, schema, tabelle, zeilen):
        self._zaehle(tabelle)
        super().loeschen(schema, tabelle, zeilen)


def _welt(ordner, kasten, speicher):
    w = Welt(ordner, kasten, speicher=speicher)
    w.lege_ab()
    w.ereignis("isbn_gescannt",
               {"isbn": nachgestellt.isbn_zu("Nirgends"),
                "standort": {"raum": None, "kasten": "K09", "boden": None}},
               kennung="00000000-0000-4000-8000-0000000000aa")
    return w


def _ohne_stand(welt) -> dict:
    """`stand.json` nennt einen Zufallswert je Sammlung; die Tabellen und Bilder nicht."""
    abzug = welt.abzug()
    abzug["dateien"].pop("stand.json")
    return abzug


def _fragen(welt):
    return Counter((a.aufgabe, a.bild, a.text) for a in welt.modell.aufrufe)


def test_abbruch_bei_jedem_schreiben_endet_im_selben_stand(tmp_path, kleiner_kasten):
    ganz = _welt(tmp_path / "ganz", kleiner_kasten, Abbrechend())
    ganz.lauf()
    soll, schreibzugriffe = _ohne_stand(ganz), ganz.speicher.zaehler
    assert schreibzugriffe > 10

    for bei in range(1, schreibzugriffe + 1):
        welt = _welt(tmp_path / str(bei), kleiner_kasten, Abbrechend(bei))
        try:
            welt.lauf()
        except RuntimeError:
            assert welt.stand()["stand"] is None, "der Stand kommt zuletzt"
            weiter = False
        else:
            weiter = True
        wo = welt.speicher.abgebrochen
        assert weiter == (wo in NUR_MITGESCHRIEBEN), f"Abbruch bei {wo}"
        welt.lauf()
        ist = _ohne_stand(welt)
        if wo == "laeufe":
            # Der nächste Lauf ändert nichts und weiß nicht, wann der erste begann: Erfunden wird keiner
            assert "laeufe" not in ist["tabellen"]
            ist["tabellen"]["laeufe"] = soll["tabellen"]["laeufe"]
        assert ist == soll, f"Abbruch beim {bei}. Schreiben ({wo})"
        # Nichts wird zweimal bezahlt oder abgefragt, außer das Festhalten selbst ist gescheitert
        if wo != "ki_antworten":
            assert _fragen(welt) == _fragen(ganz), f"Abbruch bei {wo}"
        if wo != "katalogantworten":
            assert Counter(welt.kataloge.abrufe) == Counter(ganz.kataloge.abrufe), f"Abbruch bei {wo}"


def test_katalogantworten_bleiben_wenn_die_wahl_abbricht(welt):
    welt.lege_ab()
    echtes = welt.modell.frage

    def bricht_bei_der_wahl(anfrage):
        if anfrage.aufgabe == "ausgabe_waehlen":
            raise RuntimeError("Abbruch")
        return echtes(anfrage)

    welt.modell.frage = bricht_bei_der_wahl
    with pytest.raises(RuntimeError):
        welt.lauf()
    assert welt.zeilen("katalogantworten")
    abgefragt = len(welt.kataloge.abrufe)
    welt.modell.frage = echtes
    welt.lauf()
    assert len(welt.kataloge.abrufe) == len(set(welt.kataloge.abrufe)) >= abgefragt


def test_stand_nennt_nur_was_mit_allen_bildern_da_ist(welt):
    """Der Server zeigt Einträge bis zu den Nummern im Stand: Ihre Bilder müssen dann liegen."""
    welt.lege_ab()
    ordner = welt.ablage.ordner(welt.sammlung)
    geprueft, schreiben = [], welt.ablage.stand_schreiben

    def pruefend(sammlung, stand):
        for tabelle, feld in (("aenderungen", "letzte_aenderung"),
                              ("rueckmeldungen", "letzte_rueckmeldung")):
            for z in welt.zeilen(tabelle):
                if z["nummer"] > stand[feld] or z["daten"] is None:
                    continue
                if sha := json.loads(z["daten"]).get("ruecken_bild"):
                    geprueft.append(sha)
                    for groesse in ("klein", "gross"):
                        assert (ordner / "bilder" / groesse / f"{sha}.jpg").is_file()
        schreiben(sammlung, stand)

    welt.ablage.stand_schreiben = pruefend
    welt.lauf()
    assert geprueft
