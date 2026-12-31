class Abgelehnt(Exception):
    """Der Aufruf geht so nicht; die Meldungen sagen, was zu tun ist."""

    def __init__(self, *meldungen: str):
        super().__init__("\n".join(meldungen))
