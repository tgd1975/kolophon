"""Die Kriterien und ihr Ergebnis. Ein Kriterium gilt nur, wenn es zu Ende geprüft ist."""

KRITERIEN = {
    "isbn": "Künstlicher Kasten vom Upload über den Barcode bis zur ISBN-Liste",
    "zweiter_lauf": "Ein zweiter Lauf ändert nichts, auch nicht die bestätigte Korrektur",
    "netz": "Netzausfall und Neustart verlieren kein Foto",
    "uploads": "Hängende Uploads sperren die anderen nicht auf Dauer",
    "vorgemerkt": "Ein vorgemerktes Buch steht in keiner Verkaufsliste, keinem Paket, keinem Vorschlag",
    "export": "Export und Import in eine leere Umgebung sind vollständig",
    "befehl": "Der Server startet die Pipeline mit dem Befehl aus config/server.toml",
    "ohne_spark": "Ohne Spark antwortet der Server binnen Sekunden mit 503",
    "zweite": "Die zweite Sammlung bleibt unberührt und taucht nirgends auf",
}


class Pruefung:
    def __init__(self, melde):
        self._melde = melde
        self._geprueft: dict[str, list[tuple[bool, str]]] = {k: [] for k in KRITERIEN}
        self._fertig: set[str] = set()

    def ist(self, kriterium: str, bedingung, was: str) -> bool:
        self._geprueft[kriterium].append((bool(bedingung), was))
        if not bedingung:
            self._melde(f"  NICHT: {was}")
        return bool(bedingung)

    def fertig(self, *kriterien: str) -> None:
        self._fertig.update(kriterien)

    def bestanden(self, kriterium: str) -> bool:
        geprueft = self._geprueft[kriterium]
        return kriterium in self._fertig and bool(geprueft) and all(ok for ok, _ in geprueft)

    def bericht(self) -> str:
        zeilen = []
        for kriterium, name in KRITERIEN.items():
            geprueft = self._geprueft[kriterium]
            if self.bestanden(kriterium):
                zeilen.append(f"bestanden        {name} ({len(geprueft)} Prüfungen)")
                continue
            zeilen.append(f"nicht bestanden  {name}")
            zeilen += [f"                   - {was}" for ok, was in geprueft if not ok]
            if kriterium not in self._fertig:
                zeilen.append("                   - nicht zu Ende geprüft")
        return "\n".join(zeilen)

    def alles(self) -> bool:
        return all(map(self.bestanden, KRITERIEN))


def unterschiede(vorher: dict, nachher: dict) -> list[str]:
    """Nur die Namen, die abweichen."""
    return sorted(str(n) for n in vorher.keys() | nachher.keys() if vorher.get(n) != nachher.get(n))


def je_exemplar(eintraege: list[dict]) -> dict[str, dict]:
    """Ein dict verschluckte das zweite Mal, und ein doppeltes Buch fiele nicht auf."""
    ergebnis = {e["exemplar"]: e for e in eintraege}
    if len(ergebnis) != len(eintraege):
        raise RuntimeError(f"Ein Exemplar kommt doppelt vor: {len(eintraege)} Einträge, "
                           f"{len(ergebnis)} Exemplare.")
    return ergebnis
