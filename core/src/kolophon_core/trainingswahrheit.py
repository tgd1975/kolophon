"""Welche Antwort für ein Beispiel richtig ist und worauf das beruht (docs/konzept.md, „Lernen aus den
Zwillingen“). Was nur die KI behauptet, gilt nie.
"""
import hashlib
import json
import unicodedata
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass

from .bandvergleich import anderer_band
from .suchfassungen import derselbe_titel, titelform

# Keine Kataloge: am Buch gelesen oder von Hand eingegeben
_KEIN_KATALOG = ("lesung", "hand")


@dataclass(frozen=True)
class Wahrheit:
    titel: str
    autoren: tuple[str, ...] | None  # None: Den Autor hat niemand bestätigt
    herkunft: str  # mensch, scan, freigabe oder katalog
    ausgabe: Mapping | None  # die Ausgabe, wenn auch sie feststeht
    woertlich: bool = False  # Der Titel ist berichtigt: Was fast gleich lautet, hat jemand gerade verworfen

    @property
    def werk(self) -> str:
        """Gleich für alle Exemplare, Ausgaben und Bände eines Werks, soweit der Titel gleich lautet.

        Ohne Autor, weil er nicht immer feststeht: Lieber zwei fremde Bücher gleichen Titels auf einer
        Seite als dasselbe auf beiden.
        """
        return titelform(self.titel)


def _alter(korrektur: Mapping) -> tuple:
    return korrektur["zeitpunkt"], korrektur["ereignis"]


def _juengste(korrekturen: Iterable[Mapping], feld: str) -> Mapping | None:
    """None auch, wenn die jüngste das Feld geleert hat."""
    zeile = max((z for z in korrekturen if z["feld"] == feld), key=_alter, default=None)
    return zeile if zeile and zeile["wert"] is not None else None


def _worte(text: str | None) -> list[str]:
    """Kleingeschrieben und ohne Satzzeichen, aber mit Artikel, Umlauten und Akzenten: Hier geht es darum,
    ob etwas richtig gelesen ist, nicht ob es dasselbe meint.
    """
    form = unicodedata.normalize("NFKC", text or "").casefold()
    return "".join(z if z.isalnum() or unicodedata.category(z).startswith("M") else " " for z in form).split()


def _belegt(gelesen: str | None, text: str | None) -> bool:
    """Steht alles Gelesene auch im Text? Getrennt oder zusammengeschrieben ist gleich."""
    teil, ganz = _worte(gelesen), _worte(text)
    # Nur an Wortgrenzen: Ein abgeschnittenes Wort ist nicht gelesen
    return set(teil) <= set(ganz) or "".join(teil) in {"".join(ganz[:i]) for i in range(1, len(ganz) + 1)}


def _autor_belegt(namen: Iterable[str], autoren: Iterable[str]) -> bool:
    """Jeder gelesene Name, auch mit abgekürztem Vornamen."""
    def nennt(name: list[str], autor: list[str]) -> bool:
        return all(w in autor or len(w) == 1 and any(a.startswith(w) for a in autor) for w in name)

    return all(any(nennt(_worte(name), _worte(a)) for a in autoren) for n in namen for name in n.split(";"))


def _namen(lesung: Mapping) -> list[str]:
    return list(lesung.get("autoren") or filter(None, [lesung.get("autor")]))


def _vergleich(lesung: Mapping, titel: str, autoren: tuple[str, ...] | None, woertlich: bool) -> bool | None:
    """True: Jedes gelesene Wort in Titel und Autor ist belegt. False: ein anderes Buch oder ein verworfener
    Titel. None: wohl dieses Werk, aber etwas daran ist anders oder zu viel.
    """
    gelesen, namen = lesung.get("titel"), _namen(lesung)
    if (not derselbe_titel(gelesen, "; ".join(namen) if autoren else None, titel, autoren or ())
            or anderer_band(gelesen, {"titel": titel})):
        return False
    gleich = "".join(_worte(gelesen)) == "".join(_worte(titel))
    if woertlich and not gleich:
        # Ein fehlender Untertitel kann auch einfach nicht dastehen, alles andere hat jemand berichtigt
        return None if _belegt(gelesen, titel) else False
    # Ein fehlender Untertitel ist kein Fehler: Er steht oft nicht da
    return _belegt(gelesen, titel) and (autoren is None or _autor_belegt(namen, autoren)) or None


def _bestaetigt_sich(lesung: Mapping, titel: str, autoren: tuple[str, ...]) -> bool:
    """Lesung und Katalog nennen dasselbe, nur darf einer von beiden mehr Untertitel haben."""
    urteil = _vergleich(lesung, titel, autoren, False)
    return urteil or urteil is None and bool(autoren) and _autor_belegt(_namen(lesung), autoren) and _belegt(
        titel, lesung["titel"])


def wahrheit(exemplar: Mapping, ausgabe: Mapping | None, korrekturen: Iterable[Mapping],
             lesungen: Iterable[Mapping], freigaben: Collection[str] = ()) -> Wahrheit | None:
    """`ausgabe`: die Zeile, die für das Exemplar gilt; `lesungen`: brauchbare Antworten zu seinen Bildern;
    `freigaben`: die Ereignisse, mit denen jemand einen ganzen Boden auf einmal bestätigt hat.
    """
    if not ausgabe or not titelform(ausgabe["titel"]):
        return None
    korrekturen = list(korrekturen)
    titel, autoren = ausgabe["titel"], tuple(ausgabe["autoren"])
    # Eine Freigabe der eigenen, berichtigten Ausgabe wiederholt nur, was schon berichtigt war
    eigene = json.dumps(ausgabe["ausgabe"]) if ausgabe["quelle"] == "hand" else None
    bestaetigungen = [z for z in korrekturen if z["feld"] == "ausgabe" and z["wert"] != eigene]
    bestaetigt = _juengste(bestaetigungen, "ausgabe")
    # Wer einzeln bestätigt und dann den Boden freigibt, hat die Ausgabe angesehen
    einzeln = bestaetigt is not None and any(
        z["wert"] == bestaetigt["wert"] and z["ereignis"] not in freigaben for z in bestaetigungen)
    # Eine Bestätigung setzt alle Angaben, nur Jüngeres gilt darüber (contracts/README.md, „Jüngste gewinnt“)
    darueber = lambda z: z is not None and (bestaetigt is None or _alter(z) > _alter(bestaetigt))
    if darueber(_juengste(korrekturen, "titel")):
        # Ohne Bestätigung füllt die Pipeline den Autor der berichtigten Ausgabe aus der Lesung auf
        bekannt = einzeln or darueber(_juengste(korrekturen, "autoren"))
        return Wahrheit(titel, autoren if bekannt else None, "mensch", None, woertlich=True)
    if einzeln:
        fest = ausgabe if json.loads(bestaetigt["wert"]) == ausgabe["ausgabe"] else None
        return Wahrheit(titel, autoren, "mensch", fest)
    vom_katalog = ausgabe["quelle"] not in _KEIN_KATALOG
    isbn = exemplar["isbn_gescannt"]
    if isbn and isbn == ausgabe["isbn"] and vom_katalog:
        return Wahrheit(titel, autoren, "scan", ausgabe)
    # Ein Tipp für den ganzen Boden: Welche Ausgabe es ist, hat dabei vielleicht niemand angesehen
    if _juengste(korrekturen, "ausgabe"):
        return Wahrheit(titel, autoren, "freigabe", None)
    # Gesucht wurde mit der Lesung. Nennt ein Katalog aber denselben Titel samt Autor, gibt es dieses Werk,
    # und die Lesung ist nicht erfunden. Welche Ausgabe es ist, bleibt offen: Die wählte die KI
    if exemplar["erkennung"] == "sicher" and vom_katalog and any(
            _namen(x) and _bestaetigt_sich(x, titel, autoren) for x in lesungen):
        return Wahrheit(titel, autoren, "katalog", None)
    return None


def stimmt(lesung: Mapping, w: Wahrheit) -> bool | None:
    """Ist richtig gelesen, was in Titel und Autor steht? None: nicht zu sagen."""
    return _vergleich(lesung, w.titel, w.autoren, w.woertlich)


def _gleich(eintrag, wert, zeichen: int) -> bool:
    """`zeichen`: So lang steht die Angabe höchstens in der Auswahl."""
    if isinstance(eintrag, list):
        return len(eintrag) <= len(wert or ()) and all(_gleich(e, w, zeichen) for e, w in zip(eintrag, wert or ()))
    return eintrag == (wert[:zeichen] if isinstance(wert, str) else wert)


def _selbes_werk(titel: str | None, w: Wahrheit, zeichen: int) -> bool:
    kurz, ganz = titelform(titel), titelform(w.titel)
    return ganz.startswith(kurz) if len(titel or "") >= zeichen else kurz == ganz


def platz(text: str, w: Wahrheit, zeichen: Mapping[str, int]) -> tuple[bool, int | None]:
    """Ob feststeht, welcher Platz der Auswahl richtig ist, und welcher; None: keine davon.

    `zeichen`: `aufgaben.ausgabe_waehlen.zeichen_hoechstens` aus config/ki.toml.
    """
    try:
        frage = json.loads(text)
        buch, liste = frage["buch"], frage["ausgaben"]
    except (ValueError, KeyError, TypeError):
        return False, None
    # Nach einem Lesefehler fragte die Pipeline nach einem anderen Buch: Dazu sagt die Bestätigung nichts
    if w.ausgabe is None or not stimmt(buch, w):
        return False, None
    laenge = lambda feld: zeichen.get(feld, zeichen["sonst"])
    isbn = w.ausgabe["isbn"]
    if isbn and len(mit := [i for i, z in enumerate(liste) if z.get("isbn") == isbn]) == 1:
        return True, mit[0]
    felder = ("titel", "autoren", "verlag", "auflage", "erscheinungsjahr", "isbn")
    genau = [i for i, z in enumerate(liste) if all(_gleich(z.get(f), w.ausgabe[f], laenge(f)) for f in felder)]
    if len(genau) == 1:
        return True, genau[0]
    # Steht dasselbe Werk in der Liste, ist nicht sicher, ob eine andere Zeile dieselbe Ausgabe meint
    if genau or any(_selbes_werk(z.get("titel"), w, laenge("titel")) for z in liste):
        return False, None
    return True, None


def im_pruefteil(schluessel: str, anteil: float) -> bool:
    """Fest und ohne Liste: Derselbe Schlüssel kommt immer auf dieselbe Seite."""
    zahl = int.from_bytes(hashlib.sha256(f"pruefteil:{schluessel}".encode()).digest()[:8])
    return zahl < anteil * 2**64
