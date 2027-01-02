"""Der Regalplan am Rechner: was gilt, welche Kennungen frei sind, aus einem Entwurf eine Beschreibung.

Ohne Netz und Dateien. Die Regeln stehen in contracts/ („Regalplan“); was gilt, rechnet `core`.

Ein **Entwurf** ist `daten` von `regal_beschrieben` mit Lücken: `regal`, `kasten`, `buchstabe` und ein
Fach dürfen `None` sein, dann vergibt das Programm sie. `faecher` ist eine Liste von Böden von oben nach
unten. So füllt ihn die Seite aus, und so muss ihn auch ein Vorschlag aus Fotos nur vorschlagen (#70).
"""
import re
import uuid
from collections.abc import Iterable, Mapping, Sequence
from datetime import datetime
from string import ascii_uppercase

from kolophon_core.ereignisse import AppEreignis
from kolophon_core.regalplan import OBENAUF, regalplan, stimmig
from kolophon_core.serienscan import regalfolge

_EIGENE_KENNUNG = re.compile(r"R(\d+)-[A-Z]+")
_NUMMER_IM_BODEN = re.compile(r"B(\d+)")


class EntwurfFehler(ValueError):
    """Die Meldung ist für den Menschen."""


def _ereignis(kennung: str, zeitpunkt: str, daten: Mapping, art: str = "regal_beschrieben") -> AppEreignis:
    return AppEreignis(kennung=kennung, geraet="", zeitpunkt=datetime.fromisoformat(zeitpunkt),
                       art=art, daten=daten)


def geltend(server_regale: Iterable[Mapping], eigene: Iterable[Mapping]) -> list[dict]:
    """Die Regale des Servers, darüber die eigenen Eingaben, die dort noch nicht stehen."""
    ereignisse = [_ereignis("", r["zeitpunkt"], {k: v for k, v in r.items() if k != "zeitpunkt"})
                  for r in server_regale]
    ereignisse += [_ereignis(e["kennung"], e["zeitpunkt"], e["daten"], e["art"]) for e in eigene]
    return [{**r.daten, "kaesten": list(r.kaesten)} for r in regalplan(ereignisse)]


def vergeben(server_vergeben: Iterable[Mapping], standorte: Iterable[Mapping],
             eigene: Iterable[Mapping]) -> dict[str, set[str]]:
    """Jede Kastenkennung, die je vergeben war, mit allen ihren Böden: laut Server, an Büchern und in
    den eigenen Eingaben, auch den abgelehnten."""
    je: dict[str, set[str]] = {}
    for eintrag in server_vergeben:
        je.setdefault(eintrag["kasten"], set()).update(eintrag["boeden"])
    for ort in standorte:
        boeden = je.setdefault(ort["kasten"], set())
        if ort.get("boden"):
            boeden.add(ort["boden"])
    for e in eigene:
        for kasten in e["daten"].get("kaesten", ()):
            je.setdefault(kasten["kasten"], set()).update(f["boden"] for f in kasten["faecher"])
    return je


def in_folge(boeden: Iterable[str]) -> list[str]:
    """Von oben nach unten: obenauf zuerst, dann B1, B2, … B10."""
    return sorted(set(boeden), key=lambda b: (b != OBENAUF, regalfolge({"boden": b}, "")))


def bekannte_boeden(kasten: str, regale: Sequence[Mapping], je: Mapping[str, set[str]]) -> list[str]:
    """Die Fächer eines Kastens, den es schon gibt: wie der Plan sie nennt, sonst alle, die vorkamen."""
    for r in regale:
        for k in r["kaesten"]:
            if k["kasten"] == kasten:
                return [f["boden"] for f in k["faecher"]]
    return in_folge(je.get(kasten, ()))


def _buchstaben():
    yield from ascii_uppercase
    yield from (a + b for a in ascii_uppercase for b in ascii_uppercase)


def _nummer(regal: Mapping | None, je: Mapping[str, set[str]]) -> int:
    """Die Nummer des Regals in seinen Kennungen; ein neues zählt nach der höchsten vergebenen."""
    for k in (regal or {}).get("kaesten", ()):
        treffer = _EIGENE_KENNUNG.fullmatch(k["kasten"])
        if treffer and k["kasten"] == f"R{treffer[1]}-{k['buchstabe']}":
            return int(treffer[1])
    return max((int(t[1]) for kasten in je if (t := _EIGENE_KENNUNG.fullmatch(kasten))), default=0) + 1


def _boeden(faecher: Sequence[str | None], kasten: str, frueher: list[str], je: Mapping) -> list[str]:
    """Lücken füllen. Nennt der Entwurf selbst kein Fach, kommen zuerst die Fächer dran, die ein
    hergeholter Kasten mitbringt (`frueher`). Sonst ist jede Lücke ein neues Fach und bekommt die nächste
    Nummer, die noch nie vorkam."""
    genannt = [b for b in faecher if b and b != OBENAUF]
    mitgebracht = [] if genannt else [b for b in frueher if b != OBENAUF]
    hoechste = max((int(t[1]) for b in (*je.get(kasten, ()), *genannt, *frueher)
                    if (t := _NUMMER_IM_BODEN.fullmatch(b))), default=0)
    boeden = []
    for boden in faecher:
        if not boden:
            if mitgebracht:
                boden = mitgebracht.pop(0)
            else:
                hoechste += 1
                boden = f"B{hoechste}"
        boeden.append(boden)
    return boeden


def beschreibung(entwurf: Mapping, regale: Sequence[Mapping], je: Mapping[str, set[str]],
                 neues_regal: str | None = None) -> tuple[dict, list[str]]:
    """`daten` für `regal_beschrieben` und je Kasten, der aus einem anderen Regal käme, ein Satz.

    `regale`: die geltenden, `je`: die vergebenen Kennungen (`vergeben`).
    """
    texte = {feld: (entwurf.get(feld) or "").strip() for feld in ("wohnung", "zimmer", "name")}
    if not all(texte.values()):
        raise EntwurfFehler("Wohnung, Zimmer und Name gehören dazu.")
    if any(len(t) > 500 for t in texte.values()):
        raise EntwurfFehler("Wohnung, Zimmer und Name haben höchstens 500 Zeichen.")
    kaesten = entwurf.get("kaesten") or []
    if not 1 <= len(kaesten) <= 50:
        raise EntwurfFehler("Ein Regal hat 1 bis 50 Kästen.")
    if not all(1 <= len(k["faecher"]) <= 30 for k in kaesten):
        raise EntwurfFehler("Ein Kasten hat 1 bis 30 Fächer.")

    regal = entwurf.get("regal") or neues_regal or str(uuid.uuid4())
    bisher = next((r for r in regale if r["regal"] == regal), None)
    hier = {k["kasten"]: k["buchstabe"] for k in (bisher or {}).get("kaesten", ())}
    nummer = _nummer(bisher, je)
    genutzt = {hier.get(k["kasten"]) or k.get("buchstabe") for k in kaesten} - {None}
    fertig, umgestellt = [], []
    for k in kaesten:
        kasten, buchstabe = k.get("kasten"), hier.get(k.get("kasten")) or k.get("buchstabe")
        if buchstabe is None:
            buchstabe = next(b for b in _buchstaben()
                             if b not in genutzt and (kasten or f"R{nummer}-{b}" not in je))
            genutzt.add(buchstabe)
        kasten = kasten or f"R{nummer}-{buchstabe}"
        # Nur, was aus einem anderen Regal oder aus dem Bestand kommt, bringt Fächer mit
        frueher = [] if kasten in hier or not k.get("kasten") else bekannte_boeden(kasten, regale, je)
        boeden = _boeden(k["faecher"], kasten, frueher, je)
        fertig.append({
            "kasten": kasten, "buchstabe": buchstabe, "spalte": k["spalte"], "ebene": k["ebene"],
            "aufsatz": bool(k.get("aufsatz")), "faecher": [{"boden": b} for b in boeden]})
        umgestellt += [
            f"{kasten} steht schon im Regal „{r['name']}“ ({r['zimmer']}, {r['wohnung']})."
            for r in regale if r["regal"] != regal and any(a["kasten"] == kasten for a in r["kaesten"])]

    daten = {"regal": regal, **texte, "kaesten": fertig}
    if len({k["kasten"] for k in fertig}) < len(fertig):
        raise EntwurfFehler("Ein Kasten steht zweimal im Regal.")
    if len({(k["spalte"], k["ebene"]) for k in fertig}) < len(fertig):
        raise EntwurfFehler("Zwei Kästen stehen am selben Platz.")
    if not stimmig(daten):
        raise EntwurfFehler("Der Regalplan widerspricht sich.")
    return daten, umgestellt


def belegt_satz(wo: str, buecher: int, wartend: int) -> str | None:
    """Warum etwas im Plan bleiben muss; None: Es ist leer."""
    if buecher:
        return f"{wo} {'steht 1 Buch' if buecher == 1 else f'stehen {buecher} Bücher'}."
    if wartend:
        return f"{wo} {'wartet 1 Scan' if wartend == 1 else f'warten {wartend} Scans'}."
    return None


def _am_fach(boden: str) -> str:
    if boden == OBENAUF:
        return "Obenauf"
    treffer = _NUMMER_IM_BODEN.fullmatch(boden)
    return f"In Fach {treffer[1]}" if treffer else f"In {boden}"


def pruefe_belegt(daten: Mapping, regale: Sequence[Mapping], je: Mapping[str, set[str]],
                  belegung: Mapping[tuple, Sequence[int]]) -> None:
    """Was Bücher oder wartende Scans trägt, verliert `daten` nicht aus dem Plan.

    `belegung`: je (Kasten, Boden) die Zahl der Bücher und der wartenden Scans.
    """
    bisher = next((r["kaesten"] for r in regale if r["regal"] == daten["regal"]), ())
    buchstaben = {k["kasten"]: k["buchstabe"] for k in bisher}
    neu = {k["kasten"]: {f["boden"] for f in k["faecher"]} for k in daten["kaesten"]}
    for kasten, buchstabe in buchstaben.items():
        if kasten not in neu and (satz := kasten_belegt(kasten, f"In Kasten {buchstabe}", belegung)):
            raise EntwurfFehler(satz)
    for kasten, boeden in neu.items():
        for boden in bekannte_boeden(kasten, regale, je):
            if boden not in boeden and (satz := belegt_satz(_am_fach(boden), *belegung.get((kasten, boden), (0, 0)))):
                raise EntwurfFehler(f"Kasten {buchstaben.get(kasten, kasten)}: {satz}")


def kasten_belegt(kasten: str, wo: str, belegung: Mapping[tuple, Sequence[int]]) -> str | None:
    """`belegt_satz` für den ganzen Kasten."""
    zahlen = [n for (code, _), n in belegung.items() if code == kasten]
    return belegt_satz(wo, sum(n[0] for n in zahlen), sum(n[1] for n in zahlen))


class Umstellen(Exception):
    """Ein Kasten steht noch in einem anderen Regal: Das entscheidet ein Mensch."""
