"""Der einzige Weg zu den Regeln aus core/. Hier steht keine eigene Regel."""


def isbn_gueltig(isbn: str) -> bool:
    from kolophon_core.isbn import isbn13

    return isbn13(isbn) == isbn


def ablehnungsgrund(ereignis: dict, *, gruende: list[dict], angenommene: list[dict],
                    bilder: list[str], verarbeitet) -> str | None:
    """None heißt annehmen. `gruende` sind Zeilen aus `besondere` zum Exemplar,
    `angenommene` alle angenommenen Ereignisse, `bilder` die aus `verkauf.bilder`."""
    from kolophon_core.ereignisse import AppEreignis
    from kolophon_core.sperre import Grund, pruefe_ereignis

    from . import zeit

    def app_ereignis(e):
        return AppEreignis(kennung=e["kennung"], geraet=e["geraet"],
                           zeitpunkt=zeit.lies(e["zeitpunkt"]), art=e["art"], daten=e["daten"])

    return pruefe_ereignis(
        app_ereignis(ereignis),
        [Grund(art=g["art_des_werts"], zeitpunkt=zeit.lies(g["zeitpunkt"]), quelle=g["quelle"],
               ausloeser=g["ausloeser"]) for g in gruende],
        [app_ereignis(e) for e in angenommene],
        bilder=bilder, verarbeitet=verarbeitet)
