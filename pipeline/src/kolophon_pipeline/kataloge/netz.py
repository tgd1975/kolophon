"""Der einzige Zugriff der Kataloge auf das Netz; Tests setzen ihren eigenen ein."""
import http.client
import urllib.error
import urllib.request
from urllib.parse import urlsplit

_HOECHSTENS_BYTES = 5_000_000


class KatalogNichtErreichbar(Exception):
    pass


class _NurDerselbeRechner(urllib.request.HTTPRedirectHandler):
    """Weiterleitungen nur mit https und auf demselben Rechner; sonst bleibt der Status stehen."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        alt, neu = urlsplit(req.full_url), urlsplit(newurl)
        if neu.scheme != "https" or neu.netloc != alt.netloc:
            return None
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def abrufer(kennung: str, zeitlimit: float):
    """`abruf(url)` liefert Status und Text."""
    oeffner = urllib.request.build_opener(_NurDerselbeRechner)

    def abruf(url: str) -> tuple[int, str]:
        if not url.startswith("https://"):
            raise ValueError("nur https")
        sendung = urllib.request.Request(url, headers={"User-Agent": kennung})
        try:
            with oeffner.open(sendung, timeout=zeitlimit) as antwort:
                return antwort.status, antwort.read(_HOECHSTENS_BYTES).decode("utf-8", "replace")
        except urllib.error.HTTPError as fehler:
            return fehler.code, ""
        except (OSError, http.client.HTTPException) as fehler:
            raise KatalogNichtErreichbar(type(fehler).__name__) from None

    return abruf
