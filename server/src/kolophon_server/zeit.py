"""Zeitpunkte wie im Vertrag: ISO 8601 in UTC mit Z."""
from datetime import UTC, datetime, timedelta

# contracts/: Weiter in der Zukunft lehnt der Server ab
VORLAUF = timedelta(minutes=5)


def lies(text: str) -> datetime:
    """Wirft ValueError, wenn es den Tag nicht gibt."""
    return datetime.fromisoformat(text).astimezone(UTC)


def schreibe(zeitpunkt: datetime) -> str:
    return zeitpunkt.astimezone(UTC).isoformat().replace("+00:00", "Z")


def in_der_zukunft(zeitpunkt: datetime, jetzt: datetime) -> bool:
    return zeitpunkt > jetzt + VORLAUF
