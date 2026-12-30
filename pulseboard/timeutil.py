"""UTC time helpers using a fixed 'YYYY-MM-DDTHH:MM:SSZ' string format."""

from datetime import UTC, datetime

_FORMAT = "%Y-%m-%dT%H:%M:%SZ"


def utc_now() -> datetime:
    """Current time as a timezone-aware UTC datetime."""
    return datetime.now(UTC)


def to_str(dt: datetime) -> str:
    """Format a datetime as 'YYYY-MM-DDTHH:MM:SSZ' (UTC)."""
    if dt.tzinfo is not None:
        dt = dt.astimezone(UTC)
    return dt.strftime(_FORMAT)


def parse(value: str) -> datetime:
    """Parse 'YYYY-MM-DDTHH:MM:SSZ' into an aware UTC datetime."""
    return datetime.strptime(value, _FORMAT).replace(tzinfo=UTC)
