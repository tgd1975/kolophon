"""Zeitpunkte sind überall in UTC; in JSON ISO 8601 mit Z."""
from datetime import UTC, datetime


def jetzt() -> datetime:
    return datetime.now(UTC)


def lesen(text: str) -> datetime:
    """Wirft ValueError, wenn es den Tag nicht gibt."""
    return datetime.fromisoformat(text.removesuffix("Z")).replace(tzinfo=UTC)


def schreiben(wert: datetime) -> str:
    return wert.astimezone(UTC).isoformat().replace("+00:00", "Z")
