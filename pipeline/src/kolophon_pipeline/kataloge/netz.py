"""Der einzige Zugriff der Kataloge auf das Netz; Tests setzen ihren eigenen ein."""
import urllib.error
import urllib.request

_HOECHSTENS_BYTES = 5_000_000


class KatalogNichtErreichbar(Exception):
    pass


def abrufer(kennung: str, zeitlimit: float):
    """`abruf(url)` liefert Status und Text."""

    def abruf(url: str) -> tuple[int, str]:
        if not url.startswith("https://"):
            raise ValueError("nur https")
        sendung = urllib.request.Request(url, headers={"User-Agent": kennung})
        try:
            with urllib.request.urlopen(sendung, timeout=zeitlimit) as antwort:
                return antwort.status, antwort.read(_HOECHSTENS_BYTES).decode("utf-8", "replace")
        except urllib.error.HTTPError as fehler:
            return fehler.code, ""
        except OSError as fehler:
            raise KatalogNichtErreichbar(type(fehler).__name__) from None

    return abruf
