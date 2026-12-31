"""Fehler in der Form des Vertrags. Die Texte sind fest und nennen nie Werte."""
from fastapi.responses import JSONResponse

_FEHLER = {
    "anfrage_ungueltig": (422, "Die Anfrage passt nicht zum Vertrag."),
    "nicht_angemeldet": (401, "Der Geräteschlüssel gilt nicht."),
    "geraet_falsch": (403, "Dieser Schlüssel gehört zu einem anderen Gerät."),
    "nicht_gefunden": (404, "Das gibt es nicht."),
    "nicht_verfuegbar": (404, "Diese Sammlung hat keinen Verkauf."),
    "konflikt": (409, "Das widerspricht dem schon Gespeicherten."),
    "unvollstaendig": (409, "Ein Bild fehlt noch."),
    "zu_gross": (413, "Das ist zu groß."),
    "typ_nicht_unterstuetzt": (415, "Nur JPEG, PNG oder WebP."),
    "pruefsumme_falsch": (422, "Die Prüfsumme passt nicht zur Datei."),
    "ortsdaten_enthalten": (422, "Das Bild enthält Ortsdaten."),
    "zeit_falsch": (422, "Der Zeitpunkt liegt in der Zukunft. Bitte die Uhr des Geräts prüfen."),
    "intern": (500, "Ein Fehler ist aufgetreten."),
    "nicht_bereit": (503, "Bitte später noch einmal."),
}


def meldung(code: str) -> str:
    return _FEHLER[code][1]


class Fehler(Exception):
    def __init__(self, code: str, *, status: int | None = None, **details):
        super().__init__(code)
        self.code = code
        self.status = status or _FEHLER[code][0]
        self.details = details or None

    def antwort(self) -> JSONResponse:
        koerper = {"code": self.code, "meldung": meldung(self.code), "details": self.details}
        return JSONResponse({"fehler": koerper}, status_code=self.status)
