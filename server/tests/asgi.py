"""Die App ohne Client aufrufen, um zu sehen, wann sie den Körper liest."""
from pruefer import KOPF


async def put(app, pfad, receive, *, schluessel, summe) -> int | None:
    """Der Status der Antwort, None ohne Antwort."""
    koepfe = [(KOPF, schluessel), ("X-Kolophon-SHA256", summe)]
    scope = {
        "type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "PUT",
        "scheme": "http", "path": pfad, "raw_path": pfad.encode(), "query_string": b"",
        "root_path": "", "client": ("127.0.0.1", 1), "server": ("127.0.0.1", 80),
        "headers": [(k.lower().encode(), v.encode()) for k, v in koepfe],
    }
    status = None

    async def send(nachricht):
        nonlocal status
        if nachricht["type"] == "http.response.start":
            status = nachricht["status"]

    await app(scope, receive, send)
    return status
