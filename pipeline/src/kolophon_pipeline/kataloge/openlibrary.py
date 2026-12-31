"""Open Library, Suche mit der jeweils passendsten Ausgabe je Werk."""
import json
from urllib.parse import urlencode

from .basis import Suche, satz, suchtext

_FELDER = ("key,title,author_name,editions,editions.key,editions.title,editions.publisher,"
           "editions.publish_date,editions.isbn,editions.language")


class OpenLibrary:
    name = "openlibrary"

    def url(self, suche: Suche, treffer: int) -> str:
        if suche.isbn:
            werte = {"isbn": suche.isbn}
        else:
            werte = {"title": suchtext(suche.titel)}
            if suche.autor:
                werte["author"] = suchtext(suche.autor)
        werte |= {"limit": treffer, "fields": _FELDER}
        return f"https://openlibrary.org/search.json?{urlencode(werte)}"

    def lies(self, antwort: str) -> list[dict]:
        try:
            saetze = []
            for werk in json.loads(antwort)["docs"]:
                for ausgabe in werk.get("editions", {}).get("docs", [])[:1]:
                    verlage, sprachen = ausgabe.get("publisher") or [], ausgabe.get("language") or []
                    daten = ausgabe.get("publish_date") or []
                    saetze.append(satz(
                        "openlibrary", ausgabe.get("key", "").removeprefix("/books/"),
                        autoren=werk.get("author_name"),
                        titel=ausgabe.get("title") or werk.get("title"),
                        verlag=verlage[0] if verlage else None,
                        erscheinungsjahr=daten[0] if daten else None,
                        isbns=ausgabe.get("isbn"),
                        sprache=sprachen[0] if sprachen else None,
                    ))
            return saetze
        except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
            raise ValueError("keine Antwort von Open Library") from None
